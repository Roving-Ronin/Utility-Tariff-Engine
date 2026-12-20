"""Gas and water meters counted a day at a time, and priced over their bill periods. Pure.

A gas meter is counted in its own unit (m³ for a household meter), so a bill's heat value and correction factor
can be applied to its days later: entering a bill reprices it from the same counts. A water meter is counted in kL.
Either can have no meter sensor: then meter readings entered by hand, or bills entered with their reads, are the
usage, spread evenly over their days. A bill's reads are definitive: a hand reading never changes the days an
entered bill (with reads) covers.

These hold the state and the maths only. The integration keeps them in its store (`to_dict` / `from_dict`), feeds
them a meter sensor's readings (`count`), sets their bill periods (`cycle`) and passes in today's date, so they never
read a clock or a file.

Moved from Utility Tariff Assistant's gas and water runtimes (2026-12-19), relicensed MIT by their author.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from . import gas, water
from .billing import BillingCycle
from .meter import HISTORY_DAYS

ZONE_STALE_DAYS = 10  # a heating value zone's figure older than this isn't used (published weekly, a day in arrears)
ZONE_KEEP_DAYS = 120
KEEP_GAS_BILLS = 6  # entered gas bills kept (each covers its own days' heat value and correction)
WATER_KEEP_DAYS = 400  # a financial year's use for yearly steps, and a bill or two before it
KEEP_WATER_BILLS = 40  # finished and entered water bills kept (ten years of quarters)
KEEP_CALIBRATIONS = 5

# What a water meter can report, as kL (Home Assistant's volume units; kL is m³)
VOLUME_TO_KL = {"L": 0.001, "mL": 0.000001, "kL": 1.0, "m³": 1.0, "gal": 0.00378541178, "ft³": 0.0283168466,
                "CCF": 2.83168466, "MCF": 28.3168466}


def _iso(day: date | None) -> str | None:
    return day.isoformat() if day else None


def _day(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def check_bill(start: date, end: date, today: date) -> None:
    """A bill's dates: in order, not after today, not longer than 400 days."""
    if end < start:
        raise ValueError("the bill ends before it starts")
    if end > today:
        raise ValueError("the bill ends after today")
    if (end - start).days > 400:
        raise ValueError("a bill longer than 400 days")


def kl_of(usage_kl: float | None, start_read: float | None, end_read: float | None) -> float:
    """A water bill's kL: as given, else from its two meter reads."""
    if usage_kl is not None:
        return usage_kl
    if start_read is not None and end_read is not None:
        if end_read < start_read:
            raise ValueError("the end read is below the start read (a new meter? give the kL used)")
        return end_read - start_read
    raise ValueError("give the kL used, or both meter reads")


def _close_periods(cycle: BillingCycle, since: date, today: date) -> list[tuple[date, date]]:
    """The bill periods from the one holding `since` up to (not including) today's: (first, last) days."""
    out = []
    start, current = cycle.start_for(since), cycle.start_for(today)
    while start < current:
        end = (cycle.next_start(start) or current) - timedelta(days=1)
        out.append((start, min(end, current - timedelta(days=1))))
        start = end + timedelta(days=1)
    return out


# ----- gas ------------------------------------------------------------------------------------------------------


@dataclass
class GasPricing:
    """A gas plan as the counter prices it: its blocks on a day and its daily supply charge."""

    blocks_on: Callable[[date], gas.DayBlocks]
    supply_rate: Callable[[date], float]

    @classmethod
    def from_resolver(cls, resolver: Any) -> GasPricing:  # noqa: ANN401  (a Resolver)
        return cls(gas.blocks_on(resolver), lambda day: float(resolver.plan_for(day).supply_charge or 0.0))


@dataclass
class GasCounter:
    """A gas meter counted per local day in its own unit, its entered bills and readings, and its finished bills."""

    cycle: BillingCycle = field(default_factory=BillingCycle)
    heating_value: float | None = None  # the settings' figures, until a bill's are entered
    correction: float | None = None
    days: dict[date, float] = field(default_factory=dict)  # the meter's own unit (m³, or MJ for an energy meter)
    unit: str | None = None
    last_reading: float | None = None
    read_date: date | None = None  # the last reading entered by hand (no meter sensor)
    lifetime: dict[str, float] = field(default_factory=lambda: {"m3": 0.0, "mj": 0.0})  # counted since set up
    meter_offset: float = 0.0  # m³ added to a meter sensor's figure so the Meter Reading matches the dial
    calibrations: list[dict[str, Any]] = field(default_factory=list)
    closed: dict[str, dict[str, float]] = field(default_factory=dict)  # finished bills by start: cost and supply
    bills: list[dict[str, Any]] = field(default_factory=list)  # entered: start, end, reads, heat value, correction
    zone_values: dict[str, float] = field(default_factory=dict)  # a heating value zone's MJ/m³ by ISO date (AEMO)

    # ----- figures -----

    def factors(self, day: date) -> tuple[float, float]:
        """(heat value, correction factor) for a day: the entered bill covering it; else, with a heating value zone,
        its value for the day (or the latest within ZONE_STALE_DAYS) with the last bill's correction factor; else
        the latest bill before it (its figures stand in until this bill's are entered, which reprices its days);
        else the settings'; else typical values."""
        when = day.isoformat()
        for bill in self.bills:
            if bill["start"] <= when <= bill["end"]:
                return float(bill["heating_value"]), float(bill["correction"])
        earlier = [bill for bill in self.bills if bill["end"] < when]
        last = max(earlier, key=lambda bill: bill["end"]) if earlier else None
        correction = float(last["correction"]) if last else float(self.correction or gas.TYPICAL_CORRECTION)
        if (zone := self.zone_value(day)) is not None:
            return zone, correction
        if last:
            return float(last["heating_value"]), correction
        return float(self.heating_value or gas.TYPICAL_HEATING_VALUE), float(self.correction or gas.TYPICAL_CORRECTION)

    def zone_value(self, day: date) -> float | None:
        """The heating value zone's figure for a day, else its latest in the ZONE_STALE_DAYS before it."""
        if not self.zone_values:
            return None
        oldest = (day - timedelta(days=ZONE_STALE_DAYS)).isoformat()
        known = [d for d in self.zone_values if oldest <= d <= day.isoformat()]
        return self.zone_values[max(known)] if known else None

    def add_zone_values(self, values: Mapping[str, float], today: date) -> None:
        """A zone's daily values (merged with those kept, ZONE_KEEP_DAYS of them)."""
        merged = {**self.zone_values, **{str(d): float(v) for d, v in values.items()}}
        oldest = (today - timedelta(days=ZONE_KEEP_DAYS)).isoformat()
        self.zone_values = {d: v for d, v in sorted(merged.items()) if d >= oldest}

    def to_mj(self, amount: float, day: date) -> float:
        return gas.to_mj(amount, self.unit, *self.factors(day)) if self.unit else 0.0

    def mj_by_day(self, first: date, last: date) -> dict[date, float]:
        return {d: self.to_mj(v, d) for d, v in self.days.items() if first <= d <= last}

    def _factor(self) -> float:
        return gas.VOLUME_TO_M3.get(self.unit or "", 0.0)

    def _range_usage(self, first: date, last: date) -> tuple[float, float]:
        """(m³, MJ) counted on these days."""
        days = {d: v for d, v in self.days.items() if first <= d <= last}
        return sum(days.values()) * self._factor(), sum(self.to_mj(v, d) for d, v in days.items())

    def _add_lifetime(self, before: tuple[float, float], after: tuple[float, float]) -> None:
        """Hand-entered usage onto the running totals (only ever up: they're total_increasing sensors)."""
        self.lifetime["m3"] += max(0.0, after[0] - before[0])
        self.lifetime["mj"] += max(0.0, after[1] - before[1])

    # ----- prices and bills -----

    def bill_to(self, plan: GasPricing, first: date, last: date) -> dict[str, float]:
        """A stretch priced on a plan, unrounded: usage, supply, MJ."""
        parts = gas.bill_parts(self.mj_by_day(first, last), first, last, plan.blocks_on)
        return {"usage": gas.price_bill(parts), "supply": sum(plan.supply_rate(d) for d in gas.days_between(first, last)),
                "mj": sum(p.mj for p in parts)}

    def price_bill(self, plan: GasPricing, today: date, which: str = "total") -> dict[str, Any] | None:
        """A plan's bill for this bill period so far (`total`) or the last one (`last_bill`): usage, supply, days."""
        first = self.cycle.start_for(today)
        last = today
        if which == "last_bill":
            last = first - timedelta(days=1)
            first = self.cycle.start_for(last)
            if not any(first <= d <= last for d in self.days):
                return None  # nothing counted for it: no estimate, rather than its supply charge alone
        priced = self.bill_to(plan, first, last)
        counted_from = min(self.days) if self.days else None
        return {
            "total": round(priced["usage"] + priced["supply"], 2), "usage": round(priced["usage"], 2),
            "supply": round(priced["supply"], 2), "mj": round(priced["mj"], 1),
            "days": len(gas.days_between(first, last)), "from": first.isoformat(), "to": last.isoformat(),
            "complete": counted_from is not None and counted_from <= first,
        }

    def price_now(self, plan: GasPricing, today: date) -> tuple[float, dict[str, Any]]:
        """The price of the next MJ: the block this bill has reached (limits x the bill's days so far)."""
        first = self.cycle.start_for(today)
        parts = gas.bill_parts(self.mj_by_day(first, today), first, today, plan.blocks_on)
        rate = gas.marginal_rate(parts[-1]) if parts else 0.0
        return rate, {"bill_start": first.isoformat(), "mj_this_bill": round(sum(p.mj for p in parts), 1)}

    def totals(self, plan: GasPricing, today: date) -> dict[str, dict[str, float]]:
        """The plan's cost, supply and bill (usage + supply): today, this bill, all time (closed bills + this one)."""
        start = self.cycle.start_for(today)
        bill = self.bill_to(plan, start, today)
        before = (self.bill_to(plan, start, today - timedelta(days=1)) if today > start
                  else {"usage": 0.0, "supply": 0.0})
        closed_cost = sum(b["cost"] for k, b in self.closed.items() if k < start.isoformat())
        closed_supply = sum(b["supply"] for k, b in self.closed.items() if k < start.isoformat())
        return {
            "import_cost": {"today": bill["usage"] - before["usage"], "total": bill["usage"],
                            "lifetime": closed_cost + bill["usage"]},
            "supply_charge": {"today": bill["supply"] - before["supply"], "total": bill["supply"],
                              "lifetime": closed_supply + bill["supply"]},
            "bill": {"today": bill["usage"] + bill["supply"] - before["usage"] - before["supply"],
                     "total": bill["usage"] + bill["supply"],
                     "lifetime": closed_cost + closed_supply + bill["usage"] + bill["supply"]},
        }

    def usage(self, unit: str, today: date) -> dict[str, float] | None:
        """Gas used today and this bill, in MJ (`mj`, with each day's figures) or m³ (`m3`, a volume meter only)."""
        if not self.unit or (unit == "m3" and not gas.is_volume(self.unit)):
            return None
        start = self.cycle.start_for(today)
        if unit == "mj":
            days = self.mj_by_day(start, today)
        else:
            days = {d: v * self._factor() for d, v in self.days.items() if start <= d <= today}
        return {"today": days.get(today, 0.0), "total": sum(days.values())}

    def close_finished(self, plan: GasPricing, today: date) -> None:
        """Bills that ended since the last look: keep what they cost on the plan (for the lifetime totals)."""
        if not self.days:
            return
        for first, last in _close_periods(self.cycle, min(self.days), today):
            if first.isoformat() not in self.closed:
                priced = self.bill_to(plan, first, last)
                self.closed[first.isoformat()] = {"cost": round(priced["usage"], 4), "supply": round(priced["supply"], 4)}

    def _reopen(self, first: date, last: date, today: date) -> None:
        """Finished bills over these days go, so they're priced again from the new counts when next closed."""
        for key in list(self.closed):
            start = date.fromisoformat(key)
            end = (self.cycle.next_start(start) or today) - timedelta(days=1)
            if start <= last and end >= first:
                del self.closed[key]

    # ----- bills entered and readings by hand -----

    def _billed(self, first: date, last: date) -> list[dict[str, Any]]:
        """Entered bills with meter reads (or the MJ they print) over these days: their days are the bill's, never a hand
        reading's."""
        return [b for b in self.bills if ("end_read" in b or "billed_mj" in b)
                and b["start"] <= last.isoformat() and b["end"] >= first.isoformat()]

    def _spread(self, first: date, last: date, m3: float, today: date, replace: bool = False) -> None:
        """m³ evenly over these days, added (or in place of what they held, `replace`); days a bill with reads covers
        are left alone."""
        days = [d for d in gas.days_between(first, last) if not self._billed(d, d)]
        if not days:
            return
        before = self._range_usage(first, last)
        for d in days:
            share = max(m3, 0.0) / gas.VOLUME_TO_M3[self.unit or "m³"] / len(days)
            self.days[d] = share if replace else self.days.get(d, 0.0) + share
        self._add_lifetime(before, self._range_usage(first, last))
        self._reopen(first, last, today)

    def enter_bill(self, start: date, end: date, heating_value: float, correction: float, today: date,
                   start_read: float | None = None, end_read: float | None = None, metered: bool = False,
                   billed_mj: float | None = None) -> dict[str, Any]:
        """A bill's figures: its days take its heat value and correction factor (and, with both reads on a volume
        meter, are scaled to what the meter read; spread evenly without a meter). `billed_mj`, the MJ a bill prints,
        stands in for reads it doesn't print (m³ = MJ / (heat value x correction)): the days are scaled to it, but no
        meter reading is taken from it. Returns the bill as stored. The integration starts the next bill period the
        day after it ends."""
        check_bill(start, end, today)
        low, high = gas.HEATING_VALUE_RANGE
        if not low <= heating_value <= high:
            raise ValueError(f"the heat value must be {low:g}-{high:g} MJ/m³")
        low, high = gas.CORRECTION_RANGE
        if not low <= correction <= high:
            raise ValueError(f"the correction factor must be {low:g}-{high:g}")
        if start_read is not None and end_read is not None and end_read < start_read:
            raise ValueError("the end read is below the start read")
        bill: dict[str, Any] = {"start": start.isoformat(), "end": end.isoformat(), "heating_value": heating_value,
                                "correction": correction}
        if start_read is not None and end_read is not None and not metered and not self.unit:
            self.unit = "m³"  # no meter sensor: the bill's reads are the usage
        if start_read is not None and end_read is not None and gas.is_volume(self.unit):
            billed = end_read - start_read
            bill |= {"start_read": start_read, "end_read": end_read, "billed": billed}
            before = self._range_usage(start, end)
            self.days = gas.scale_to_reads(self.days, start, end, billed / gas.VOLUME_TO_M3[self.unit or "m³"])
            if not metered:
                self._add_lifetime(before, self._range_usage(start, end))
                if self.read_date is None or end >= self.read_date:
                    self.last_reading, self.read_date = end_read, end
                elif self.last_reading is not None:
                    # Hand readings after the bill: the days between its end and the last reading are what the meter
                    # read since the bill's end read
                    self.bills = [*self.bills, bill]  # its days are left alone while re-spreading
                    self._spread(end + timedelta(days=1), self.read_date, self.last_reading - end_read, today, replace=True)
                    self.bills.remove(bill)
        elif billed_mj is not None and billed_mj >= 0 and (gas.is_volume(self.unit) or not metered):
            # No reads, the MJ printed: the m³ it stands for, on the days (never a meter reading)
            if not self.unit:
                self.unit = "m³"
            billed = billed_mj / (heating_value * correction)
            bill |= {"billed_mj": billed_mj, "billed": billed}
            before = self._range_usage(start, end)
            self.days = gas.scale_to_reads(self.days, start, end, billed / gas.VOLUME_TO_M3[self.unit])
            if not metered:
                self._add_lifetime(before, self._range_usage(start, end))
        self.bills = sorted([b for b in self.bills if b["start"] != bill["start"]] + [bill],
                            key=lambda b: b["start"])[-KEEP_GAS_BILLS:]
        self.closed.pop(start.isoformat(), None)  # repriced from the bill's own figures when next closed
        return bill

    def record_reading(self, reading: float, day: date, today: date, metered: bool = False,
                       correct_only: bool = False) -> dict[str, Any]:
        """A meter reading (m³) entered by hand: the gas since the last reading is spread evenly over the days after
        it, up to this one. The first reading is the starting point. `correct_only` (a typo, a new meter) moves the
        reading and counts no gas, the only way down."""
        if metered:
            raise ValueError("a gas meter sensor is set: readings come from it")
        if reading < 0:
            raise ValueError("a reading can't be below 0")
        if day > today:
            raise ValueError("the reading's date is in the future")
        first_reading = self.last_reading is None or self.read_date is None
        self.unit = self.unit or "m³"
        if correct_only:
            self.last_reading, self.read_date = reading, day
            return {"date": day.isoformat(), "reading": reading, "used_m3": 0.0, "first_reading": first_reading,
                    "corrected": True}
        if self.read_date is not None and day < self.read_date:
            raise ValueError(f"the last reading was on {self.read_date.isoformat()}: enter readings in order")
        if self.last_reading is not None and self.read_date is not None and reading < self.last_reading:
            raise ValueError(f"the reading is below the last one ({self.last_reading}); to fix a reading, "
                             "use correct the reading only")
        used = 0.0
        if not first_reading:
            used = reading - self.last_reading
            self._spread(min(self.read_date + timedelta(days=1), day), day, used, today)
        self.last_reading, self.read_date = reading, day
        return {"date": day.isoformat(), "reading": reading, "used_m3": round(used, 3), "first_reading": first_reading}

    # ----- a meter sensor -----

    def count(self, value: float, unit: str, day: date, today: date) -> None:
        """A meter sensor's reading (its running total) on a local day: the rise since the last one."""
        if self.unit and unit != self.unit:  # the meter changed unit: start again from this reading
            self.last_reading = None
        self.unit = unit
        if self.last_reading is not None and value >= self.last_reading:
            delta = value - self.last_reading
            self.days[day] = self.days.get(day, 0.0) + delta
            self.lifetime["m3"] += delta * gas.VOLUME_TO_M3.get(unit, 0.0)
            self.lifetime["mj"] += self.to_mj(delta, day)
        self.last_reading = value  # a meter reset (lower value): counting carries on from it
        oldest = today - timedelta(days=HISTORY_DAYS)
        self.days = {d: v for d, v in self.days.items() if d >= oldest}

    def meter_now(self, sensor_m3: float | None, metered: bool) -> float | None:
        """What the meter should read now: a meter sensor's figure (m³) lined up with the dial, else the last
        reading."""
        if metered:
            return None if sensor_m3 is None else sensor_m3 + self.meter_offset
        return self.last_reading if self.read_date is not None else None

    def calibrate(self, reading: float, day: date, sensor_m3: float) -> dict[str, Any]:
        """The dial's figure with a meter sensor: lines the Meter Reading up (usage unchanged: the sensor counted it)."""
        before = self.meter_offset
        self.meter_offset = reading - sensor_m3
        self.calibrations = [*self.calibrations, {"date": day.isoformat(), "sensor": round(sensor_m3, 3),
                                                  "meter": reading, "drift": round(self.meter_offset - before, 3)}
                             ][-KEEP_CALIBRATIONS:]
        return {"date": day.isoformat(), "reading": reading, "offset": round(self.meter_offset, 3)}

    def replace_days(self, days: Mapping[date, float], first: date, unit: str | None) -> None:
        """Days from `first` on, from the recorder's statistics (a backfill), in the meter's unit."""
        self.days = {**{d: v for d, v in self.days.items() if d < first}, **days}
        self.unit = unit or self.unit

    def backfill(self, days: Mapping[date, float], first: date, today: date, unit: str) -> int:
        """Days from `first` on, from the recorder's statistics of the meter sensor (in `unit`), in place of what they
        held. Days an entered bill with reads covers keep the bill's figures (its reads are definitive), and finished
        bill periods over the days are priced again. The lifetime figures aren't touched: they count live (a
        total_increasing sensor), so a backfill never shows weeks of usage in one hour. A unit other than the one the
        days are already counted in is refused (they'd mix). Returns the days filled."""
        if self.unit and unit != self.unit:
            return 0
        oldest = max(first, today - timedelta(days=HISTORY_DAYS))
        filled = {d: max(v, 0.0) for d, v in days.items() if oldest <= d <= today and not self._billed(d, d)}
        self.days = {d: v for d, v in self.days.items() if d < oldest or self._billed(d, d)} | filled
        self.unit = unit
        self._reopen(oldest, today, today)
        return len(filled)

    # ----- storage -----

    def to_dict(self) -> dict[str, Any]:
        return {"days": {d.isoformat(): v for d, v in self.days.items()}, "unit": self.unit,
                "last_reading": self.last_reading, "read_date": _iso(self.read_date), "lifetime": self.lifetime,
                "meter_offset": self.meter_offset, "calibrations": self.calibrations, "closed": self.closed,
                "bills": self.bills, "zone_values": self.zone_values}

    def load(self, data: Mapping[str, Any], same_meter: bool = True, same_zone: bool = True) -> None:
        """Stored state back. Another meter starts its counting afresh (bills are kept); another zone its values."""
        self.bills = list(data.get("bills") or [])
        if same_zone:
            self.zone_values = {str(d): float(v) for d, v in (data.get("zone_values") or {}).items()}
        if not same_meter:
            return
        self.days = {date.fromisoformat(d): float(v) for d, v in (data.get("days") or {}).items()}
        self.unit, self.last_reading = data.get("unit"), data.get("last_reading")
        self.read_date = _day(data.get("read_date"))
        self.lifetime = {"m3": 0.0, "mj": 0.0, **(data.get("lifetime") or {})}
        self.meter_offset = float(data.get("meter_offset") or 0.0)
        self.calibrations = list(data.get("calibrations") or [])
        self.closed = dict(data.get("closed") or {})


# ----- water ----------------------------------------------------------------------------------------------------


@dataclass
class WaterPricing:
    """A water plan (its dict) with the home's settings (`water.home_settings`), as the counter prices it."""

    plan: Mapping[str, Any]
    settings: Mapping[str, Any]
    name: str = ""

    def fixed(self) -> list[water.Fixed]:
        return water.on_water_bill(self.plan, self.settings)


@dataclass
class WaterCounter:
    """A water meter counted per local day in kL, its entered bills and readings, and its finished bills (with their
    parts, so a later choice of what the bill total includes can recount them)."""

    since: date
    cycle: BillingCycle = field(default_factory=lambda: BillingCycle(mode="reads"))
    days: dict[date, float] = field(default_factory=dict)  # kL a day
    unit: str | None = None
    last_reading: float | None = None
    read_date: date | None = None  # the last reading entered by hand (no meter sensor), in kL
    lifetime_kl: float = 0.0  # counted since set up
    meter_offset: float = 0.0  # kL added to a meter sensor's figure so the Meter Reading matches the dial
    calibrations: list[dict[str, Any]] = field(default_factory=list)
    closed: dict[str, dict[str, Any]] = field(default_factory=dict)  # finished bills by start: their parts
    bills: list[dict[str, Any]] = field(default_factory=list)  # entered: start, end, kL (and the meter reads)

    # ----- prices and bills -----

    def kl_between(self, first: date, last: date) -> float:
        return sum(v for d, v in self.days.items() if first <= d <= last)

    def _already(self, first: date) -> float:
        """kL used in the financial year before `first` (yearly steps)."""
        return self.kl_between(water.financial_year_start(first), first - timedelta(days=1))

    def parts(self, plan: WaterPricing, first: date, last: date) -> dict[str, Any]:
        """A stretch of a bill priced: kL, usage (water, sewerage) and each fixed charge, unrounded."""
        settings = plan.settings
        kl = self.kl_between(first, last)
        usage = water.usage_cost(plan.plan, kl, water.days_in(first, last), settings["sewered"], settings["meter_mm"],
                                 self._already(first))
        charges = plan.fixed()
        fixed = {f.id: water.fixed_between(f, max(first, self.since), last, settings["fixed_billing"]) for f in charges}
        return {"kl": kl, "water": usage.water, "sewerage": usage.sewerage, "fixed": fixed,
                "kinds": {f.id: f.kind for f in charges}}

    @staticmethod
    def kind_of(charge_id: str, parts: Mapping[str, Any], plan: WaterPricing | None = None) -> str:
        """A fixed charge's kind: as the bill stored it, else the plan's, else water access's or other."""
        if kind := (parts.get("kinds") or {}).get(charge_id):
            return kind
        known = {f.id: f.kind for f in water.fixed_charges(plan.plan)} if plan else {}
        return known.get(charge_id, "water" if charge_id == water.WATER_ACCESS else "other")

    def amounts(self, parts: Mapping[str, Any], includes: str, plan: WaterPricing | None = None) -> dict[str, float]:
        """A bill's parts as the totals: usage cost, fixed charges, and the Water bill (usage + the fixed charges of
        the kinds `includes` names, `water.BILL_INCLUDES`)."""
        kinds = water.BILL_INCLUDES.get(includes, water.BILL_INCLUDES[water.DEFAULT_BILL_INCLUDES])
        usage = parts["water"] + parts["sewerage"]
        fixed = sum(parts["fixed"].values())
        included = sum(v for k, v in parts["fixed"].items() if self.kind_of(k, parts, plan) in kinds)
        return {"usage_cost": usage, "fixed_charges": fixed, "bill": usage + included}

    def price_now(self, plan: WaterPricing, today: date) -> tuple[float, dict[str, Any]]:
        """The price of the next kL: this bill's usage so far against the steps."""
        first = self.cycle.start_for(today)
        kl = self.kl_between(first, today)
        rate = water.usage_rate(plan.plan, kl, water.days_in(first, today), plan.settings["sewered"],
                                plan.settings["meter_mm"], self._already(first))
        return rate.total, {"water": round(rate.water, 4), "sewerage": round(rate.sewerage, 4),
                            "bill_start": first.isoformat(), "kl_this_bill": round(kl, 3)}

    def totals(self, plan: WaterPricing, today: date, includes: str) -> dict[str, dict[str, float]]:
        """The plan's usage cost, fixed charges and Water bill: today, this bill, all time."""
        start = self.cycle.start_for(today)
        bill = self.amounts(self.parts(plan, start, today), includes, plan)
        before = (self.amounts(self.parts(plan, start, today - timedelta(days=1)), includes, plan) if today > start
                  else dict.fromkeys(bill, 0.0))
        closed = [self.amounts(p, includes, plan) for k, p in self.closed.items() if k < start.isoformat()]
        return {key: {"today": bill[key] - before[key], "total": bill[key],
                      "lifetime": sum(c[key] for c in closed) + bill[key]} for key in bill}

    def fixed_detail(self, plan: WaterPricing, today: date) -> dict[str, Any]:
        """Each fixed charge this bill so far and per day."""
        start = self.cycle.start_for(today)
        return {f.id: {"name": f.name, "per_day": round(f.per_day, 4),
                       "this_bill": round(water.fixed_between(f, max(start, self.since), today,
                                                              plan.settings["fixed_billing"]), 2)}
                for f in plan.fixed()}

    def fixed_by_day(self, plan: WaterPricing | None, last: date) -> dict[date, dict[str, float]]:
        """Each day's fixed charges by kind, from the first day counted to `last`: finished bills' stored amounts
        spread over their days (or, billed quarterly, over the quarters' first days in them), this bill's from the
        plan. For rewriting the Water bill's recorded statistics when its make-up changes."""
        out: dict[date, dict[str, float]] = {}

        def add(day: date, kind: str, amount: float) -> None:
            out.setdefault(day, {})
            out[day][kind] = out[day].get(kind, 0.0) + amount

        mode = plan.settings["fixed_billing"] if plan else "daily"
        for start, parts in self.closed.items():
            first, end = max(date.fromisoformat(start), self.since), date.fromisoformat(parts["end"])
            if end < first:
                continue
            days = [first + timedelta(days=n) for n in range((end - first).days + 1)]
            quarters = water.quarter_starts(first, end) if mode == "quarterly" else []
            for charge_id, amount in (parts.get("fixed") or {}).items():
                spread = quarters or days
                for day in spread:
                    add(day, self.kind_of(charge_id, parts, plan), amount / len(spread))
        if plan is not None:
            day = max(self.cycle.start_for(last), self.since)
            while day <= last:
                for f in plan.fixed():
                    if amount := water.fixed_between(f, day, day, plan.settings["fixed_billing"]):
                        add(day, f.kind, amount)
                day += timedelta(days=1)
        return out

    def close_finished(self, plan: WaterPricing, today: date) -> None:
        """Bills that ended since the last look: keep their parts on the plan (for the lifetime totals)."""
        for first, last in _close_periods(self.cycle, self.since, today):
            if first.isoformat() not in self.closed:
                parts = self.parts(plan, first, last)
                self.closed[first.isoformat()] = {
                    "end": last.isoformat(), "plan": plan.name, "kl": round(parts["kl"], 4),
                    "water": round(parts["water"], 4), "sewerage": round(parts["sewerage"], 4),
                    "fixed": {k: round(v, 4) for k, v in parts["fixed"].items()}, "kinds": parts["kinds"]}
        self.closed = dict(sorted(self.closed.items())[-KEEP_WATER_BILLS:])

    # ----- bills entered and readings by hand -----

    def _billed(self, day: date) -> bool:
        """A day an entered bill covers: its kL are the bill's, never a hand reading's."""
        return any(b["start"] <= day.isoformat() <= b["end"] for b in self.bills)

    def _spread(self, first: date, last: date, kl: float, replace: bool = False) -> None:
        """kL evenly over these days, added (or in place of what they held, `replace`); days an entered bill covers
        are left alone."""
        days = [d for d in (first + timedelta(days=n) for n in range(water.days_in(first, last))) if not self._billed(d)]
        if not days:
            return
        before = self.kl_between(first, last)
        for d in days:
            self.days[d] = max(kl, 0.0) / len(days) + (0.0 if replace else self.days.get(d, 0.0))
        self.lifetime_kl += max(0.0, self.kl_between(first, last) - before)
        self.since = min(self.since, first)
        # Finished bill periods over these days are priced again from the new counts
        self.closed = {k: v for k, v in self.closed.items() if v["end"] < first.isoformat() or k > last.isoformat()}

    def enter_bill(self, start: date, end: date, kl: float, today: date, reads: tuple[float, float] | None = None,
                   metered: bool = False) -> dict[str, Any]:
        """A water bill: its kL on its days (the counted days scaled to it, else spread evenly). Returns the bill as
        stored. The integration starts the next bill period the day after it ends (and the bill's own start)."""
        check_bill(start, end, today)
        before = self.kl_between(start, end)
        self.days = {d: v for d, v in gas.scale_to_reads(self.days, start, end, kl).items()
                     if d >= today - timedelta(days=WATER_KEEP_DAYS)}
        if not metered:
            # No meter: the bill is the usage (only ever up), and its end read becomes the last reading
            self.lifetime_kl += max(0.0, self.kl_between(start, end) - before)
            if reads and (self.read_date is None or end >= self.read_date):
                self.last_reading, self.read_date = reads[1], end
        self.since = min(self.since, start)  # fixed charges count from the first bill's days too
        bill: dict[str, Any] = {"start": start.isoformat(), "end": end.isoformat(), "kl": round(kl, 4)}
        if reads:
            bill |= {"start_read": reads[0], "end_read": reads[1]}
        self.bills = sorted([b for b in self.bills if b["start"] != bill["start"]] + [bill],
                            key=lambda b: b["start"])[-KEEP_WATER_BILLS:]
        if (not metered and reads and self.read_date is not None and self.last_reading is not None
                and end < self.read_date):
            # Hand readings after the bill: the days between its end and the last reading are what the meter read
            # since the bill's end read
            self._spread(end + timedelta(days=1), self.read_date, self.last_reading - reads[1], replace=True)
        # Finished bills overlapping it go (priced again over the new bill periods when next closed)
        self.closed = {k: v for k, v in self.closed.items() if v["end"] < bill["start"] or k > bill["end"]}
        return bill

    def record_reading(self, reading: float, day: date, today: date, metered: bool = False,
                       correct_only: bool = False) -> dict[str, Any]:
        """A meter reading (kL) entered by hand: the water since the last reading is spread evenly over the days after
        it, up to this one. The first reading is the starting point. `correct_only` moves the reading and counts no
        water, the only way down."""
        if metered:
            raise ValueError("a water meter sensor is set: readings come from it")
        if reading < 0:
            raise ValueError("a reading can't be below 0")
        if day > today:
            raise ValueError("the reading's date is in the future")
        first_reading = self.last_reading is None or self.read_date is None
        if correct_only:
            self.last_reading, self.read_date = reading, day
            return {"date": day.isoformat(), "reading": reading, "used_kl": 0.0, "first_reading": first_reading,
                    "corrected": True}
        if self.read_date is not None and day < self.read_date:
            raise ValueError(f"the last reading was on {self.read_date.isoformat()}: enter readings in order")
        if not first_reading and reading < self.last_reading:
            raise ValueError(f"the reading is below the last one ({self.last_reading}); to fix a reading, "
                             "use correct the reading only")
        used = 0.0
        if not first_reading:
            used = reading - self.last_reading
            self._spread(min(self.read_date + timedelta(days=1), day), day, used)
        self.last_reading, self.read_date = reading, day
        return {"date": day.isoformat(), "reading": reading, "used_kl": round(used, 3), "first_reading": first_reading}

    # ----- a meter sensor -----

    def count(self, value: float, unit: str, day: date, today: date) -> None:
        """A meter sensor's reading (its running total, in a unit of VOLUME_TO_KL) on a local day."""
        if self.unit and unit != self.unit:  # the meter changed unit: start again from this reading
            self.last_reading = None
        self.unit = unit
        if self.last_reading is not None and value >= self.last_reading:
            kl = (value - self.last_reading) * VOLUME_TO_KL[unit]
            self.days[day] = self.days.get(day, 0.0) + kl
            self.lifetime_kl += kl
        self.last_reading = value  # a meter reset (lower value): counting carries on from it
        oldest = today - timedelta(days=WATER_KEEP_DAYS)
        self.days = {d: v for d, v in self.days.items() if d >= oldest}

    def meter_now(self, sensor_kl: float | None, metered: bool) -> float | None:
        """What the meter should read now (kL): a meter sensor's figure lined up with the dial, else the last reading."""
        if metered:
            return None if sensor_kl is None else sensor_kl + self.meter_offset
        return self.last_reading if self.read_date is not None else None

    def calibrate(self, reading: float, day: date, sensor_kl: float) -> dict[str, Any]:
        """The dial's figure with a meter sensor: lines the Meter Reading up (usage unchanged)."""
        before = self.meter_offset
        self.meter_offset = reading - sensor_kl
        self.calibrations = [*self.calibrations, {"date": day.isoformat(), "sensor": round(sensor_kl, 3),
                                                  "meter": reading, "drift": round(self.meter_offset - before, 3)}
                             ][-KEEP_CALIBRATIONS:]
        return {"date": day.isoformat(), "reading": reading, "offset": round(self.meter_offset, 3)}

    def backfill(self, days: Mapping[date, float], first: date, today: date, unit: str) -> int:
        """Days from `first` on, from the recorder's statistics of the meter sensor (in `unit`, a unit of
        VOLUME_TO_KL), in place of what they held. Days an entered bill covers keep the bill's kL, finished bill
        periods over the days are priced again, and the first day counted (`since`: fixed charges count from it) moves
        back to them. The lifetime kL isn't touched (it counts live: a total_increasing sensor). Returns the days
        filled."""
        factor = VOLUME_TO_KL.get(unit)
        if factor is None:
            return 0
        oldest = max(first, today - timedelta(days=WATER_KEEP_DAYS))
        filled = {d: max(v, 0.0) * factor for d, v in days.items() if oldest <= d <= today and not self._billed(d)}
        self.days = {d: v for d, v in self.days.items() if d < oldest or self._billed(d)} | filled
        if filled:
            self.since = min(self.since, min(filled))
        self.closed = {k: v for k, v in self.closed.items() if v["end"] < oldest.isoformat()}
        return len(filled)

    # ----- storage -----

    def to_dict(self) -> dict[str, Any]:
        return {"days": {d.isoformat(): v for d, v in self.days.items()}, "unit": self.unit,
                "last_reading": self.last_reading, "read_date": _iso(self.read_date), "lifetime_kl": self.lifetime_kl,
                "since": self.since.isoformat(), "meter_offset": self.meter_offset, "calibrations": self.calibrations,
                "closed": self.closed, "bills": self.bills}

    def load(self, data: Mapping[str, Any], same_meter: bool = True) -> None:
        """Stored state back. Another meter starts its counting afresh (bills and finished bills are kept)."""
        if data.get("since"):
            self.since = date.fromisoformat(data["since"])
        self.closed = dict(data.get("closed") or {})
        self.bills = list(data.get("bills") or [])
        if not same_meter:
            return
        self.days = {date.fromisoformat(d): float(v) for d, v in (data.get("days") or {}).items()}
        self.unit, self.last_reading = data.get("unit"), data.get("last_reading")
        self.read_date = _day(data.get("read_date"))
        self.lifetime_kl = float(data.get("lifetime_kl") or 0.0)
        self.meter_offset = float(data.get("meter_offset") or 0.0)
        self.calibrations = list(data.get("calibrations") or [])
