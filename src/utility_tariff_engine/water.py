"""Water plans' charges (format 3): fixed charges per day, by meter size and sewer connection, and a bill's usage split
into water and sewerage. Pure, on the plan's dict (the parts `load_plan` doesn't model).

A water plan has the water access charge (`supply_charge`, the default meter size's), other fixed charges (`charges`:
sewerage, drainage, other; each billed on the water bill or the rates notice; some set by property value, so the
figure is the user's), usage (`import`), and for homes on sewer either a usage price that replaces it
(`sewered_import`: Melbourne's combined water and sewer steps) or a sewerage usage charge on the water used times a
discharge factor (`sewerage_usage`: Unitywater, TasWater). Charges that rise with the meter size are in `meter_sizes`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from .gas import Block, Part, Step, marginal_rate, price_part, step_reached

KINDS = ("water", "sewerage", "drainage", "other")
BILLED_ON = ("water_bill", "rates_notice")
DEFAULT_METER_MM = 20
WATER_ACCESS = "water_access"  # the id `supply_charge` is reported under
QUARTER_DAYS = 365 / 4


def per_day(charge: Mapping[str, Any], rate: float | None = None) -> float:
    """A fixed charge as a daily figure: per quarter over its `days` (Sydney Water: the 92-day quarter) or a quarter's
    share of the year, per year over 365."""
    value = charge["rate"] if rate is None else rate
    unit = charge.get("unit", "per_day")
    if unit == "per_day":
        return value
    if unit == "per_quarter":
        return value / charge.get("days", QUARTER_DAYS)
    if unit == "per_year":
        return value / 365
    raise ValueError(f"unknown charge unit {unit!r}")


def meter_sizes(plan: Mapping[str, Any]) -> list[int]:
    """The meter sizes the plan prices (mm), smallest first; none = one price for every house."""
    return [size["mm"] for size in (plan.get("meter_sizes") or {}).get("sizes", ())]


def _size(plan: Mapping[str, Any], meter_mm: int | None) -> Mapping[str, Any]:
    sizes = (plan.get("meter_sizes") or {}).get("sizes") or ()
    if not sizes or meter_mm is None:
        return {}
    for size in sizes:
        if size["mm"] == meter_mm:
            return size
    raise ValueError(f"the plan has no {meter_mm}mm meter price")


@dataclass(frozen=True)
class Fixed:
    """One fixed charge as it applies to this home."""

    id: str
    name: str
    kind: str
    billed_on: str
    per_day: float
    property_value: bool = False
    estimated: bool = False  # the price list's figure for this meter size isn't known: the default size's
    unit: str = "per_day"  # as published: per_day, per_quarter or per_year


def fixed_charges(
    plan: Mapping[str, Any],
    meter_mm: int | None = None,
    sewered: bool = True,
    figures: Mapping[str, float] | None = None,
    skip: Iterable[str] = (),
) -> list[Fixed]:
    """The home's fixed charges per day: the water access charge, then the plan's `charges`, at the meter size's
    prices; sewerage only when on sewer; `figures` = the user's own amounts (property value charges, in the charge's
    unit); `skip` = optional charges that don't apply (a drainage area the home isn't in)."""
    size = _size(plan, meter_mm)
    figures = figures or {}
    skip = set(skip)
    supply = plan["supply_charge"]
    out = [Fixed(WATER_ACCESS, "Water access", "water", supply.get("billed_on", "water_bill"),
                 per_day(supply, size.get("supply_charge")), estimated=bool(size) and "supply_charge" not in size,
                 unit=supply.get("unit", "per_day"))]
    for charge in plan.get("charges") or ():
        if charge["id"] in skip or (charge["kind"] == "sewerage" and not sewered):
            continue
        rate = figures.get(charge["id"], (size.get("charges") or {}).get(charge["id"]))
        out.append(Fixed(charge["id"], charge["name"], charge["kind"], charge.get("billed_on", "water_bill"),
                         per_day(charge, rate), bool(charge.get("property_value")), unit=charge.get("unit", "per_day")))
    return out


def _blocks(stream: Mapping[str, Any], tiers: list[Mapping[str, Any]] | None = None) -> tuple[list[Block], str]:
    period = stream["periods"][0]
    steps = tiers if tiers is not None else period.get("tiers")
    if steps:
        return [Block(t.get("up_to_kl"), t["rate"]) for t in steps], period.get("tier_reset", "day")
    return [Block(None, period["rate"])], period.get("tier_reset", "day")


def usage_blocks(plan: Mapping[str, Any], meter_mm: int | None = None) -> tuple[list[Block], str]:
    """The water usage steps for a meter size (its own when the price list gives them per size) and how often they
    reset (day, quarter or year). One block: a single rate."""
    return _blocks(plan["import"], _size(plan, meter_mm).get("tiers"))


def usage_step(plan: Mapping[str, Any], kl: float, days: float, meter_mm: int | None = None,
               already: float = 0.0) -> Step:
    """The water step the stretch so far has reached (the one the next kL's water price is in): `usage_rate`'s step."""
    blocks, reset = usage_blocks(plan, meter_mm)
    return step_reached(Part(kl, days, blocks, reset, already=already))


@dataclass(frozen=True)
class Usage:
    """A stretch's usage cost, split into water and sewerage (the sewerage share of a combined price included)."""

    water: float
    sewerage: float

    @property
    def total(self) -> float:
        return self.water + self.sewerage


def usage_cost(
    plan: Mapping[str, Any],
    kl: float,
    days: float,
    sewered: bool = True,
    meter_mm: int | None = None,
    already: float = 0.0,
) -> Usage:
    """Usage over `days` (a bill, or the bill so far): the water at the plan's steps (the meter size's when it has
    its own), and for a home on sewer the combined price's extra (`sewered_import`) or the sewerage usage charge on
    the water used x the discharge factor (`sewerage_usage`). `already`: what the bill year used before (yearly
    steps)."""
    size = _size(plan, meter_mm)
    blocks, reset = _blocks(plan["import"], size.get("tiers"))
    water = price_part(Part(kl, days, blocks, reset, already=already)).cost
    sewerage = 0.0
    if sewered and plan.get("sewered_import"):
        sblocks, sreset = _blocks(plan["sewered_import"])
        sewerage = price_part(Part(kl, days, sblocks, sreset, already=already)).cost - water
    elif sewered and plan.get("sewerage_usage"):
        spec = plan["sewerage_usage"]
        steps = spec.get("tiers") or [{"rate": spec["rate"]}]
        sblocks = [Block(t.get("up_to_kl"), t["rate"]) for t in steps]
        discharged = kl * spec.get("discharge_factor", 1.0)
        sewerage = price_part(Part(discharged, days, sblocks, spec.get("tier_reset", "day"))).cost
    return Usage(water, sewerage)


def usage_rate(
    plan: Mapping[str, Any],
    kl: float,
    days: float,
    sewered: bool = True,
    meter_mm: int | None = None,
    already: float = 0.0,
) -> Usage:
    """The price of the next kL after `kl` over `days` (the step reached), split as `usage_cost`: the water price, and
    for a home on sewer the combined price's extra or the sewerage usage charge on that kL's discharge."""
    blocks, reset = usage_blocks(plan, meter_mm)
    water = marginal_rate(Part(kl, days, blocks, reset, already=already))
    sewerage = 0.0
    if sewered and plan.get("sewered_import"):
        sblocks, sreset = _blocks(plan["sewered_import"])
        sewerage = marginal_rate(Part(kl, days, sblocks, sreset, already=already)) - water
    elif sewered and plan.get("sewerage_usage"):
        spec = plan["sewerage_usage"]
        steps = spec.get("tiers") or [{"rate": spec["rate"]}]
        sblocks = [Block(t.get("up_to_kl"), t["rate"]) for t in steps]
        factor = spec.get("discharge_factor", 1.0)
        sewerage = marginal_rate(Part(kl * factor, days, sblocks, spec.get("tier_reset", "day"))) * factor
    return Usage(water, sewerage)


# ----- fixed charges over a stretch, as the notice bills them ---------------------------------------------------

FIXED_BILLING = ("daily", "quarterly")  # by the day; or a quarter of a yearly charge each calendar quarter, in advance


def quarter_starts(first: date, last: date) -> list[date]:
    """1 January, 1 April, 1 July and 1 October from `first` to `last`, both included."""
    out, year = [], first.year
    while date(year, 1, 1) <= last:
        out += [d for d in (date(year, m, 1) for m in (1, 4, 7, 10)) if first <= d <= last]
        year += 1
    return out


def fixed_between(charge: Fixed, first: date, last: date, billing: str = "daily") -> float:
    """What a fixed charge comes to from `first` to `last` (both included). `daily`: its daily figure x the days.
    `quarterly` (councils that bill a quarter of the yearly charge each calendar quarter, in advance: Goulburn): a
    yearly charge's quarter on each quarter's first day; per-day and per-quarter charges stay by the day."""
    if last < first:
        return 0.0
    if billing == "quarterly" and charge.unit == "per_year":
        return charge.per_day * 365 / 4 * len(quarter_starts(first, last))
    return charge.per_day * ((last - first).days + 1)


def financial_year_start(day: date) -> date:
    """1 July on or before `day`: the bill year for yearly steps (Water Corporation's)."""
    return date(day.year if day.month >= 7 else day.year - 1, 7, 1)


def days_in(first: date, last: date) -> int:
    return max((last - first).days + 1, 0)


def day_before(day: date) -> date:
    return day - timedelta(days=1)


#: What a home's Water bill total includes, by fixed charge kind: usage only, + water access, + sewerage (the
#: default), or every charge on the water notice
BILL_INCLUDES = {
    "usage": (),
    "access": ("water",),
    "sewerage": ("water", "sewerage"),
    "all": ("water", "sewerage", "drainage", "other"),
}
DEFAULT_BILL_INCLUDES = "sewerage"


def home_settings(
    plan: Mapping[str, Any],
    meter_mm: Any = None,
    sewered: bool | None = True,
    skip: Iterable[str] = (),
    figures: Mapping[str, Any] | None = None,
    fixed_billing: str | None = None,
) -> dict[str, Any]:
    """A home's water settings for a plan, kept to what it prices: a meter size it has (else its default), sewer,
    optional charges skipped and property-value figures it has, how fixed charges are billed."""
    sizes = meter_sizes(plan)
    try:
        meter = int(meter_mm) if meter_mm not in (None, "") else None
    except (TypeError, ValueError):
        meter = None
    if sizes and meter not in sizes:
        meter = (plan.get("meter_sizes") or {}).get("default", DEFAULT_METER_MM)
        meter = meter if meter in sizes else sizes[0]
    ids = {c["id"] for c in plan.get("charges") or ()}
    kept = {k: float(v) for k, v in (figures or {}).items() if k in ids and isinstance(v, (int, float)) and v >= 0}
    return {
        "meter_mm": meter if sizes else None,
        "sewered": sewered is not False,
        "skip": [c for c in skip or () if c in ids],
        "figures": kept,
        "fixed_billing": fixed_billing if fixed_billing in FIXED_BILLING else "daily",
    }


def on_water_bill(plan: Mapping[str, Any], settings: Mapping[str, Any]) -> list[Fixed]:
    """The home's fixed charges on the water notice (charges on a rates notice aren't the water bill's)."""
    return [f for f in fixed_charges(plan, settings["meter_mm"], settings["sewered"], settings["figures"],
                                     settings["skip"]) if f.billed_on == "water_bill"]
