"""Plans priced on the same usage, as a comparison does (`compare.PlanMeter`)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from utility_tariff_engine import Resolver, load_plan
from utility_tariff_engine.compare import PlanMeter, demand_charges, plan_loads

from conftest import minimal_plan

SYD = ZoneInfo("Australia/Sydney")


def at(day: int, hour: int, minute: int = 0, month: int = 12) -> datetime:
    return datetime(2026, month, day, hour, minute, tzinfo=SYD)


def flat(rate: float, supply: float, **extra) -> Resolver:
    plan = minimal_plan()
    plan["supply_charge"] = {"rate": supply, "unit": "per_day"}
    plan["import"] = {"periods": [{"id": "anytime", "name": "Anytime", "rate": rate, "default": True}]}
    plan["export"] = {"periods": [{"id": "feed_in", "name": "Feed-in", "rate": 0.05, "default": True}]}
    plan.update(extra)
    return Resolver(load_plan(plan))


def test_a_bill_is_supply_plus_usage_less_feed_in() -> None:
    meter = PlanMeter(flat(0.30, 1.00), 1, ["import", "export"])
    # 1 to 3 December: 10 kWh bought and 4 exported each day, at noon
    for day in (1, 2, 3):
        meter.add(at(day, 12), at(day, 12, 30), {"import": 10.0, "export": 4.0})
    bill = meter.bill(date(2026, 12, 3))
    assert bill["start"] == "2026-12-01" and bill["days"] == 3
    assert bill["usage"] == pytest.approx(9.0) and bill["feed_in"] == pytest.approx(0.6)
    assert bill["supply"] == pytest.approx(3.0)
    assert bill["total"] == pytest.approx(3.0 + 9.0 - 0.6)
    assert bill["complete"] is True  # counted from the bill's first day
    assert meter.bill(date(2026, 12, 3), "last_bill") is None  # no last bill counted yet


def test_time_of_use_tiers_and_the_last_bill(solarmax: Resolver) -> None:
    """The same usage on a time-of-use plan: the free window's 50 kWh cap, then shoulder; a new bill period moves
    this bill into the last."""
    meter = PlanMeter(solarmax, 1, ["import", "export"])
    meter.add(at(30, 0, month=11), at(30, 0, 5, month=11), {"import": 0.0})  # counting from midnight
    meter.add(at(30, 12, month=11), at(30, 13, month=11), {"import": 60.0})  # 50 free, 10 at shoulder
    meter.add(at(30, 16, month=11), at(30, 17, month=11), {"import": 2.0, "export": 1.0})
    nov = meter.bill(date(2026, 11, 30))
    assert nov["usage"] == pytest.approx(10 * 0.27478 + 2 * 0.45331, abs=0.01)
    assert nov["complete"] is False  # the bill began on 1 November, counting on the 30th
    meter.add(at(1, 12), at(1, 13), {"import": 1.0})
    last = meter.bill(date(2026, 12, 1), "last_bill")
    assert last["start"] == "2026-11-01" and last["usage"] == nov["usage"]
    assert meter.bill(date(2026, 12, 1))["start"] == "2026-12-01"


def test_a_gap_counts_nothing_and_storage_round_trips() -> None:
    resolver = flat(0.30, 1.00)
    meter = PlanMeter(resolver, 1, ["import", "export"])
    meter.add(at(1, 10), at(1, 10, 5), {"import": 1.0})
    meter.add(at(1, 14), at(1, 14, 5), {"import": 1.0})  # nothing between 10:05 and 14:00
    assert meter.bill(date(2026, 12, 1))["usage"] == pytest.approx(0.60)
    again = PlanMeter(resolver, 1, ["import", "export", "cl1"])  # a stream new to the meter starts empty
    again.restore(meter.to_dict())
    again.add(at(1, 15), at(1, 15, 5), {"import": 1.0})
    assert again.bill(date(2026, 12, 1))["usage"] == pytest.approx(0.90)


def test_controlled_loads_and_demand() -> None:
    plan = minimal_plan()
    plan["supply_charge"] = {"rate": 1.0, "unit": "per_day"}
    plan["import"] = {"periods": [{"id": "anytime", "name": "Anytime", "rate": 0.30, "default": True}]}
    plan["controlled_load"] = [{"id": "cl1", "name": "Controlled Load 1", "supply_charge": {"rate": 0.10,
                                "unit": "per_day"}, "periods": [{"id": "cl", "name": "CL", "rate": 0.15,
                                                                 "default": True}]}]
    plan["demand"] = [{"id": "peak", "name": "Peak demand", "rate": 0.50, "unit": "per_kw_per_day",
                       "windows": [{"days": "all", "start": "00:00", "end": "24:00"}],
                       "measure": {"over": "bill", "interval_minutes": 30}}]
    resolver = Resolver(load_plan(plan))
    assert plan_loads(resolver) == [("cl1", "Controlled Load 1")]
    assert [c.id for c in demand_charges(resolver)] == ["peak"]
    meter = PlanMeter(resolver, 1, ["import", "cl1"])
    meter.add(at(1, 0), at(1, 0, 30), {"import": 1.0, "cl1": 4.0})  # 2 kW over the half hour
    meter.add(at(1, 0, 30), at(1, 1), {"import": 0.5})
    bill = meter.bill(date(2026, 12, 1))
    assert bill["control_loads"] == pytest.approx(4 * 0.15 + 0.10)  # its energy and its own daily fee
    assert bill["demand"] == pytest.approx(2.0 * 0.50)  # peak 2 kW x rate x 1 day
    assert bill["total"] == pytest.approx(1.0 + 1.5 * 0.30 + 0.70 + 1.0)


def test_intervals_are_counted_at_their_own_times() -> None:
    """Five-minute intervals across a day: each is priced by its own period (the same arithmetic as live counting)."""
    meter = PlanMeter(flat(0.30, 0.0), 1, ["import"])
    t = at(2, 0)
    while t < at(3, 0):
        meter.add(t, t + timedelta(minutes=5), {"import": 0.1})
        t += timedelta(minutes=5)
    assert meter.bill(date(2026, 12, 2))["usage"] == pytest.approx(288 * 0.1 * 0.30)
