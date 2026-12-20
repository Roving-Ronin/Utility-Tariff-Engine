"""counters: gas and water meters counted a day at a time, readings by hand, bills entered, and their prices."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from conftest import FIXTURES, read_json

from utility_tariff_engine import Resolver, gas, load_plan, water
from utility_tariff_engine.billing import BillingCycle
from utility_tariff_engine.counters import (
    GasCounter,
    GasPricing,
    WaterCounter,
    WaterPricing,
    check_bill,
    kl_of,
)

TODAY = date(2026, 12, 19)


@pytest.fixture
def gas_plan():
    return GasPricing.from_resolver(Resolver(load_plan(read_json(FIXTURES / "gas_blocks.json"))))


@pytest.fixture
def water_plan():
    plan = read_json(FIXTURES / "water_goulburn.json")
    return WaterPricing(plan, water.home_settings(plan, meter_mm=20, sewered=True), "Goulburn Residential")


def reads_cycle(*starts: date) -> BillingCycle:
    return BillingCycle(mode="reads", starts=tuple(starts))


# ----- gas: counting -----


def test_gas_counts_the_rise_per_day_and_carries_on_after_a_reset():
    counter = GasCounter()
    counter.count(100.0, "m³", TODAY - timedelta(days=1), TODAY)  # the baseline
    counter.count(101.5, "m³", TODAY - timedelta(days=1), TODAY)
    counter.count(103.0, "m³", TODAY, TODAY)
    counter.count(2.0, "m³", TODAY, TODAY)  # a new meter: nothing counted, carries on from 2
    counter.count(2.5, "m³", TODAY, TODAY)
    assert counter.days == {TODAY - timedelta(days=1): 1.5, TODAY: 2.0}
    assert counter.lifetime["m3"] == pytest.approx(3.5)
    assert counter.lifetime["mj"] == pytest.approx(3.5 * gas.TYPICAL_HEATING_VALUE)


def test_gas_another_unit_starts_again():
    counter = GasCounter()
    counter.count(100.0, "m³", TODAY, TODAY)
    counter.count(50.0, "MJ", TODAY, TODAY)
    counter.count(60.0, "MJ", TODAY, TODAY)
    assert counter.unit == "MJ"
    assert counter.days[TODAY] == pytest.approx(10.0)
    assert counter.to_mj(10.0, TODAY) == pytest.approx(10.0)  # an energy meter: no heat value


def test_gas_factors_come_from_the_bill_then_the_last_bill_then_settings():
    counter = GasCounter(heating_value=38.0, correction=0.99)
    assert counter.factors(TODAY) == (38.0, 0.99)
    counter.unit = "m³"
    counter.enter_bill(date(2026, 9, 1), date(2026, 10, 31), 38.66, 0.9708, TODAY)
    assert counter.factors(date(2026, 10, 1)) == (38.66, 0.9708)
    assert counter.factors(date(2026, 11, 15)) == (38.66, 0.9708)  # the last bill stands in
    assert counter.factors(date(2026, 8, 1)) == (38.0, 0.99)  # before any bill: the settings'


def test_gas_a_heating_value_zone_wins_after_bills_with_the_last_bill_s_correction():
    counter = GasCounter()
    counter.unit = "m³"
    counter.enter_bill(date(2026, 9, 1), date(2026, 10, 31), 38.66, 0.9708, TODAY)
    counter.add_zone_values({"2026-12-10": 38.9}, TODAY)
    assert counter.factors(date(2026, 12, 15)) == (38.9, 0.9708)
    assert counter.factors(date(2026, 12, 25)) == (38.66, 0.9708)  # the zone's value is too old by then
    counter.add_zone_values({"2026-01-01": 37.0}, TODAY)  # past ZONE_KEEP_DAYS: dropped
    assert "2026-01-01" not in counter.zone_values


# ----- gas: readings by hand and bills -----


def test_gas_hand_readings_spread_evenly_and_go_in_order():
    counter = GasCounter()
    first = counter.record_reading(1000.0, date(2026, 12, 1), TODAY)
    assert first["first_reading"] and not counter.days
    result = counter.record_reading(1010.0, date(2026, 12, 11), TODAY)
    assert result["used_m3"] == 10.0
    assert set(counter.days) == {date(2026, 12, 1) + timedelta(days=n) for n in range(1, 11)}
    assert sum(counter.days.values()) == pytest.approx(10.0)
    assert counter.lifetime["m3"] == pytest.approx(10.0)
    with pytest.raises(ValueError, match="in order"):
        counter.record_reading(1020.0, date(2026, 12, 5), TODAY)
    with pytest.raises(ValueError, match="below the last one"):
        counter.record_reading(1005.0, date(2026, 12, 12), TODAY)
    with pytest.raises(ValueError, match="future"):
        counter.record_reading(1020.0, TODAY + timedelta(days=1), TODAY)
    with pytest.raises(ValueError, match="sensor is set"):
        counter.record_reading(1020.0, TODAY, TODAY, metered=True)
    fixed = counter.record_reading(5.0, TODAY, TODAY, correct_only=True)
    assert fixed["corrected"] and counter.last_reading == 5.0
    assert sum(counter.days.values()) == pytest.approx(10.0)  # a correction counts nothing


def test_gas_a_bill_s_reads_are_definitive():
    counter = GasCounter()
    counter.record_reading(1000.0, date(2026, 10, 1), TODAY)
    counter.record_reading(1040.0, date(2026, 12, 10), TODAY)
    # A bill entered afterwards, Oct 1 to Nov 30 reading 1000 -> 1030: its days hold 30 m³, and the days after its
    # end to the last reading hold the 10 m³ the meter read since
    counter.enter_bill(date(2026, 10, 1), date(2026, 11, 30), 38.66, 0.9708, TODAY, start_read=1000.0, end_read=1030.0)
    in_bill = sum(v for d, v in counter.days.items() if date(2026, 10, 1) <= d <= date(2026, 11, 30))
    after = sum(v for d, v in counter.days.items() if date(2026, 12, 1) <= d <= date(2026, 12, 10))
    assert in_bill == pytest.approx(30.0)
    assert after == pytest.approx(10.0)
    assert counter.last_reading == 1040.0  # the later hand reading stays the last
    # A hand reading after never changes the bill's days
    counter.record_reading(1050.0, date(2026, 12, 15), TODAY)
    assert sum(v for d, v in counter.days.items() if d <= date(2026, 11, 30)) == pytest.approx(30.0)


def test_gas_a_bill_without_a_meter_sets_the_unit_and_last_reading():
    counter = GasCounter()
    bill = counter.enter_bill(date(2026, 9, 1), date(2026, 10, 31), 38.66, 0.9708, TODAY, 100.0, 278.0)
    assert counter.unit == "m³" and bill["billed"] == 178.0
    assert counter.last_reading == 278.0 and counter.read_date == date(2026, 10, 31)
    mj = sum(counter.mj_by_day(date(2026, 9, 1), date(2026, 10, 31)).values())
    assert mj == pytest.approx(6680.54, abs=0.01)  # his CovaU bill: 178 m³ x 0.9708 x 38.66
    with pytest.raises(ValueError, match="heat value must be 30-45"):
        counter.enter_bill(date(2026, 9, 1), date(2026, 10, 31), 386.6, 1.0, TODAY)  # 38.66 mistyped
    with pytest.raises(ValueError, match="correction factor must be 0.8-1.2"):
        counter.enter_bill(date(2026, 9, 1), date(2026, 10, 31), 38.66, 9.708, TODAY)
    with pytest.raises(ValueError, match="below the start read"):
        counter.enter_bill(date(2026, 9, 1), date(2026, 10, 31), 38.0, 1.0, TODAY, 10.0, 5.0)


def test_gas_backfill_fills_days_but_keeps_billed_days_and_lifetime(gas_plan):
    counter = GasCounter(cycle=reads_cycle(date(2026, 11, 1), date(2026, 12, 1)))
    counter.count(100.0, "m³", date(2026, 12, 18), TODAY)
    counter.count(101.0, "m³", date(2026, 12, 18), TODAY)
    counter.enter_bill(date(2026, 11, 1), date(2026, 11, 10), 38.66, 0.97, TODAY, start_read=50.0, end_read=60.0)
    counter.close_finished(gas_plan, TODAY)
    assert "2026-11-01" in counter.closed
    lifetime = dict(counter.lifetime)
    stats = {date(2026, 11, 1) + timedelta(days=n): 2.0 for n in range(49)}
    filled = counter.backfill(stats, date(2026, 11, 1), TODAY, "m³")
    assert filled == 39  # November 11 on: the bill's 10 days keep its reads
    assert sum(counter.days[d] for d in gas.days_between(date(2026, 11, 1), date(2026, 11, 10))) == pytest.approx(10.0)
    assert counter.days[date(2026, 12, 18)] == 2.0  # the statistics, in place of the live count
    assert counter.lifetime == lifetime  # counted live, never jumps
    assert "2026-11-01" not in counter.closed  # priced again from the new days
    # Another unit than the days are counted in: refused
    assert counter.backfill({TODAY: 5.0}, TODAY, TODAY, "MJ") == 0


def test_a_gas_bill_s_mj_stands_in_for_reads_it_doesn_t_print(gas_plan):
    counter = GasCounter(cycle=reads_cycle(date(2026, 11, 1), date(2026, 12, 1)))
    # 3,866 MJ at 38.66 MJ/m³ and 0.97: 103.1 m³ over the bill's 30 days, no meter, no reads
    bill = counter.enter_bill(date(2026, 11, 1), date(2026, 11, 30), 38.66, 0.97, TODAY, billed_mj=3866.0)
    assert bill["billed"] == pytest.approx(3866.0 / (38.66 * 0.97))
    used = sum(counter.days[d] for d in gas.days_between(date(2026, 11, 1), date(2026, 11, 30)))
    assert used == pytest.approx(3866.0 / (38.66 * 0.97))
    assert sum(counter.mj_by_day(date(2026, 11, 1), date(2026, 11, 30)).values()) == pytest.approx(3866.0)
    assert counter.last_reading is None  # no meter reading taken from it
    # Its days are the bill's: a later backfill leaves them alone
    assert counter.backfill({date(2026, 11, 5): 99.0}, date(2026, 11, 1), TODAY, "m³") == 0


def test_gas_bills_kept_are_the_latest_six():
    counter = GasCounter()
    for month in range(1, 9):
        counter.enter_bill(date(2026, month, 1), date(2026, month, 20), 38.0, 1.0, TODAY)
    assert [b["start"] for b in counter.bills] == [f"2026-{m:02d}-01" for m in range(3, 9)]


# ----- gas: prices -----


def test_gas_prices_a_bill_on_its_days(gas_plan):
    counter = GasCounter(cycle=reads_cycle(date(2026, 12, 1)))
    counter.unit = "m³"
    for n in range(19):
        counter.days[date(2026, 12, 1) + timedelta(days=n)] = 2.0
    bill = counter.price_bill(gas_plan, TODAY)
    mj = counter.mj_by_day(date(2026, 12, 1), TODAY)
    parts = gas.bill_parts(mj, date(2026, 12, 1), TODAY, gas_plan.blocks_on)
    assert bill["usage"] == round(gas.price_bill(parts), 2)
    assert bill["supply"] == round(19 * 1.617, 2)
    assert bill["days"] == 19 and bill["complete"]
    assert counter.price_bill(gas_plan, TODAY, "last_bill") is None  # nothing counted then
    rate, attrs = counter.price_now(gas_plan, TODAY)
    assert rate == gas.marginal_rate(parts[-1])
    assert attrs["bill_start"] == "2026-12-01"


def test_gas_totals_and_finished_bills(gas_plan):
    counter = GasCounter(cycle=reads_cycle(date(2026, 11, 1), date(2026, 12, 1)))
    counter.unit = "m³"
    for n in range(49):
        counter.days[date(2026, 11, 1) + timedelta(days=n)] = 1.0
    counter.close_finished(gas_plan, TODAY)
    november = counter.bill_to(gas_plan, date(2026, 11, 1), date(2026, 11, 30))
    assert counter.closed["2026-11-01"]["cost"] == round(november["usage"], 4)
    totals = counter.totals(gas_plan, TODAY)
    december = counter.bill_to(gas_plan, date(2026, 12, 1), TODAY)
    assert totals["bill"]["total"] == pytest.approx(december["usage"] + december["supply"])
    assert totals["import_cost"]["lifetime"] == pytest.approx(round(november["usage"], 4) + december["usage"])
    assert totals["supply_charge"]["today"] == pytest.approx(1.617)
    assert counter.usage("m3", TODAY) == {"today": 1.0, "total": 19.0}
    # A hand reading reaching back into November reopens it
    counter.last_reading, counter.read_date = 100.0, date(2026, 11, 20)
    counter.record_reading(110.0, date(2026, 11, 25), TODAY)
    assert "2026-11-01" not in counter.closed


def test_gas_meter_reading_and_calibration():
    counter = GasCounter()
    assert counter.meter_now(None, metered=False) is None
    counter.record_reading(1234.0, TODAY, TODAY)
    assert counter.meter_now(None, metered=False) == 1234.0
    result = counter.calibrate(1240.0, TODAY, sensor_m3=1200.0)
    assert result["offset"] == 40.0 and counter.meter_now(1210.0, metered=True) == 1250.0
    for n in range(7):
        counter.calibrate(1240.0 + n, TODAY, 1200.0)
    assert len(counter.calibrations) == 5


def test_gas_storage_round_trip():
    counter = GasCounter()
    counter.record_reading(10.0, date(2026, 12, 1), TODAY)
    counter.record_reading(20.0, date(2026, 12, 5), TODAY)
    counter.enter_bill(date(2026, 11, 1), date(2026, 11, 30), 38.6, 0.97, TODAY)
    counter.add_zone_values({"2026-12-10": 38.9}, TODAY)
    again = GasCounter()
    again.load(counter.to_dict())
    assert again.to_dict() == counter.to_dict()
    other = GasCounter()
    other.load(counter.to_dict(), same_meter=False, same_zone=False)
    assert other.bills == counter.bills and not other.days and not other.zone_values


# ----- water -----


def test_water_counts_kl_from_any_volume_unit():
    counter = WaterCounter(since=TODAY)
    counter.count(1000.0, "L", TODAY, TODAY)
    counter.count(1250.0, "L", TODAY, TODAY)
    assert counter.days[TODAY] == pytest.approx(0.25)
    assert counter.lifetime_kl == pytest.approx(0.25)


def test_water_prices_usage_steps_and_fixed_charges(water_plan):
    counter = WaterCounter(since=date(2026, 10, 1), cycle=reads_cycle(date(2026, 10, 1)))
    for n in range(80):
        counter.days[date(2026, 10, 1) + timedelta(days=n)] = 1.0  # above the 0.8 kL a day step
    parts = counter.parts(water_plan, date(2026, 10, 1), TODAY)
    usage = water.usage_cost(water_plan.plan, 80.0, 80, True, 20, 0.0)
    assert parts["kl"] == 80.0 and parts["water"] == pytest.approx(usage.water)
    assert parts["fixed"]["water_access"] == pytest.approx(221.0 / 365 * 80, rel=1e-3)
    assert parts["kinds"] == {"water_access": "water", "sewerage": "sewerage"}
    usage_only = counter.amounts(parts, "usage")
    everything = counter.amounts(parts, "sewerage")
    assert usage_only["bill"] == pytest.approx(usage.water + usage.sewerage)
    assert everything["bill"] == pytest.approx(usage_only["bill"] + sum(parts["fixed"].values()))
    rate, attrs = counter.price_now(water_plan, TODAY)
    assert rate == pytest.approx(4.89)  # past the first step this bill
    assert attrs["kl_this_bill"] == 80.0


def test_water_bill_entered_and_readings_after_it(water_plan):
    counter = WaterCounter(since=TODAY, cycle=reads_cycle())
    counter.record_reading(500.0, date(2026, 9, 1), TODAY)
    counter.record_reading(560.0, date(2026, 12, 10), TODAY)
    bill = counter.enter_bill(date(2026, 9, 1), date(2026, 11, 30), 45.0, TODAY, reads=(500.0, 545.0))
    assert bill["kl"] == 45.0
    assert counter.kl_between(date(2026, 9, 1), date(2026, 11, 30)) == pytest.approx(45.0)
    assert counter.kl_between(date(2026, 12, 1), date(2026, 12, 10)) == pytest.approx(15.0)
    assert counter.since == date(2026, 9, 1)
    assert counter.last_reading == 560.0
    with pytest.raises(ValueError, match="after today"):
        counter.enter_bill(date(2026, 12, 1), TODAY + timedelta(days=1), 1.0, TODAY)


def test_water_totals_close_finished_bills_and_quarterly_fixed(water_plan):
    plan = WaterPricing(water_plan.plan, water.home_settings(water_plan.plan, 20, True, fixed_billing="quarterly"))
    counter = WaterCounter(since=date(2026, 7, 1), cycle=reads_cycle(date(2026, 7, 1), date(2026, 10, 1)))
    counter.close_finished(plan, TODAY)
    assert counter.closed["2026-07-01"]["end"] == "2026-09-30"
    totals = counter.totals(plan, TODAY, "sewerage")
    # Billed quarterly in advance: October's quarter charged on 1 October (water access + sewerage)
    assert totals["fixed_charges"]["total"] == pytest.approx((221.0 + 864.0) / 4)
    by_day = counter.fixed_by_day(plan, TODAY)
    assert by_day[date(2026, 10, 1)]["water"] == pytest.approx(221.0 / 4)
    assert set(by_day) == {date(2026, 7, 1), date(2026, 10, 1)}


def test_water_backfill_fills_days_in_kl_and_moves_since_back(water_plan):
    counter = WaterCounter(since=TODAY, cycle=reads_cycle(date(2026, 11, 1), date(2026, 12, 1)))
    counter.enter_bill(date(2026, 11, 1), date(2026, 11, 10), 5.0, TODAY)
    lifetime = counter.lifetime_kl
    stats = {date(2026, 11, 1) + timedelta(days=n): 300.0 for n in range(49)}  # litres
    assert counter.backfill(stats, date(2026, 11, 1), TODAY, "L") == 39
    assert counter.kl_between(date(2026, 11, 1), date(2026, 11, 10)) == pytest.approx(5.0)  # the bill's
    assert counter.days[date(2026, 12, 1)] == pytest.approx(0.3)
    assert counter.since == date(2026, 11, 1)
    assert counter.lifetime_kl == lifetime
    assert counter.backfill({TODAY: 1.0}, TODAY, TODAY, "furlongs") == 0


def test_water_storage_round_trip_and_meter_change():
    counter = WaterCounter(since=date(2026, 7, 1))
    counter.record_reading(1.0, date(2026, 12, 1), TODAY)
    counter.record_reading(3.0, date(2026, 12, 3), TODAY)
    again = WaterCounter(since=TODAY)
    again.load(counter.to_dict())
    assert again.to_dict() == counter.to_dict()
    other = WaterCounter(since=TODAY)
    other.load(counter.to_dict(), same_meter=False)
    assert other.since == date(2026, 7, 1) and not other.days


def test_bill_checks():
    check_bill(date(2026, 1, 1), date(2026, 3, 31), TODAY)
    with pytest.raises(ValueError, match="before it starts"):
        check_bill(date(2026, 3, 1), date(2026, 1, 1), TODAY)
    with pytest.raises(ValueError, match="400 days"):
        check_bill(date(2024, 1, 1), date(2026, 1, 1), TODAY)
    assert kl_of(12.0, None, None) == 12.0
    assert kl_of(None, 100.0, 130.0) == 30.0
    with pytest.raises(ValueError, match="kL used"):
        kl_of(None, None, None)
