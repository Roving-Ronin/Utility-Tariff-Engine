"""One plan priced on a home's usage, to compare plans: what each would have cost for this bill and the last.

`PlanMeter` keeps one plan's meters (a `Ledger` per stream: grid import, export, each metered controlled load; a
`DemandMeter` per demand charge, fed by grid import) and is fed the same usage every plan gets, interval by interval.
`bill` adds it up as a retailer would: supply for the days, usage, controlled loads (their energy and own daily fee),
demand, less feed-in.

The arithmetic was Utility Tariff Assistant's `TariffRuntime.bill_estimate` (relicensed MIT by its author,
2026-12-20). Pure: the caller stores `to_dict()` and passes `today`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date, datetime, timedelta
from typing import Any

from .billing import BillingCycle
from .demand import DemandMeter
from .meter import Ledger
from .model import DemandCharge
from .resolver import Resolver

IMPORT, EXPORT = "import", "export"


def demand_charges(resolver: Resolver) -> list[DemandCharge]:
    """Demand charges across the plan's versions, by id; the latest version's wins (its name and rate)."""
    seen: dict[str, DemandCharge] = {}
    for plan in resolver.versions:
        for charge in plan.demand:
            seen[charge.id] = charge
    return list(seen.values())


def plan_loads(resolver: Resolver) -> list[tuple[str, str | None]]:
    """The controlled loads every plan version has, `(id, name)` in the latest version's order (a meter needs its
    stream all along)."""
    versions = resolver.versions
    if not versions:
        return []
    common = set.intersection(*({load.key for load in v.controlled_load} for v in versions))
    return [(load.key, load.name) for load in versions[-1].controlled_load if load.key in common]


class PlanMeter:
    """One plan's meters, fed interval kWh by stream (`import`, `export`, a controlled load's id)."""

    def __init__(self, resolver: Resolver, billing: BillingCycle | int, streams: Iterable[str]) -> None:
        self.resolver = resolver
        self.ledgers: dict[str, Ledger] = {s: Ledger(resolver, s, billing) for s in streams}
        self.demand: dict[str, DemandMeter] = (
            {c.id: DemandMeter(resolver, c.id, billing) for c in demand_charges(resolver)}
            if IMPORT in self.ledgers else {}
        )
        self.readings: dict[str, float] = dict.fromkeys(self.ledgers, 0.0)  # running kWh fed, per stream

    def add(self, start: datetime, end: datetime, kwh: Mapping[str, float]) -> None:
        """Usage between `start` and `end`, by stream; time with no interval counts nothing (a gap: a restart, a
        sensor away)."""
        for stream, ledger in self.ledgers.items():
            used = max(float(kwh.get(stream, 0.0)), 0.0)
            meters: list[Ledger | DemandMeter] = [ledger, *(self.demand.values() if stream == IMPORT else ())]
            for meter in meters:
                if meter.last_time is None or meter.last_time < start:
                    meter.add_reading(self.readings[stream], start)
            self.readings[stream] += used
            for meter in meters:
                meter.add_reading(self.readings[stream], end)

    def roll(self, moment: datetime) -> None:
        """Move the buckets on (a new day or bill period) with nothing counted."""
        for ledger in self.ledgers.values():
            ledger.roll(moment)

    def load_supply(self, load_id: str, day: date) -> float:
        """A controlled load's own daily fee on `day` ($; 0 without one)."""
        try:
            return self.resolver.plan_for(day).stream(load_id).supply_charge or 0.0
        except KeyError:
            return 0.0

    def bill(self, today: date, which: str = "total") -> dict[str, Any] | None:
        """What the plan comes to for this bill so far (`total`, to `today`) or the last bill (`last_bill`): supply for
        the days, usage, controlled loads (energy and own fee), demand, less feed-in. `complete`: every meter counted
        from the bill's first day. None before anything is counted, or before a last bill was."""
        if not self.ledgers:
            return None
        meter = self.ledgers.get(IMPORT) or next(iter(self.ledgers.values()))
        current = meter.buckets.get("cycle")
        if current is None:
            return None
        if which == "total":
            start, last = current.start, today

            def pick(ledger: Ledger):  # noqa: ANN202
                return ledger.buckets.get("cycle")
        else:
            previous = meter.previous.get("cycle")
            if previous is None:
                return None
            start, last = previous.start, current.start - timedelta(days=1)

            def pick(ledger: Ledger):  # noqa: ANN202
                return ledger.previous.get("cycle")
        cost = {IMPORT: 0.0, EXPORT: 0.0, "controlled_load": 0.0}
        for stream, ledger in self.ledgers.items():
            bucket = pick(ledger)
            if bucket is None or bucket.start != start:
                continue
            cost[stream if stream in (IMPORT, EXPORT) else "controlled_load"] += bucket.total_cost
        loads = [s for s in self.ledgers if s not in (IMPORT, EXPORT)]
        supply = load_supply = 0.0
        day = start
        while day <= last:
            supply += self.resolver.plan_for(day).supply_charge
            load_supply += sum(self.load_supply(load, day) for load in loads)
            day += timedelta(days=1)
        demand = sum(m.charge_between(start, last) for m in self.demand.values())
        total = supply + cost[IMPORT] + cost["controlled_load"] + load_supply + demand - cost[EXPORT]
        starts = [ledger.since for ledger in self.ledgers.values()]
        since = None if None in starts else max(starts, default=None)
        return {
            "total": round(total, 2),
            "supply": round(supply, 2),
            "usage": round(cost[IMPORT], 2),
            "control_loads": round(cost["controlled_load"] + load_supply, 2),
            "demand": round(demand, 2),
            "feed_in": round(cost[EXPORT], 2),
            "start": start.isoformat(),
            "end": last.isoformat(),
            "days": (last - start).days + 1,
            "complete": since is not None and since <= start,
        }

    # ----- storage -----

    def to_dict(self) -> dict[str, Any]:
        return {
            "ledgers": {s: ledger.to_dict() for s, ledger in self.ledgers.items()},
            "demand": {c: meter.to_dict() for c, meter in self.demand.items()},
            "readings": dict(self.readings),
        }

    def restore(self, data: Mapping[str, Any]) -> None:
        """What `to_dict` saved; meters it doesn't hold (a stream or charge new to the plan) start empty."""
        for stream, saved in (data.get("ledgers") or {}).items():
            if stream in self.ledgers:
                self.ledgers[stream].restore(saved)
        for charge, saved in (data.get("demand") or {}).items():
            if charge in self.demand:
                self.demand[charge].restore(saved)
        for stream, value in (data.get("readings") or {}).items():
            if stream in self.readings:
                self.readings[stream] = float(value)
