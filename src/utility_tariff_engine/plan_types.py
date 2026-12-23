"""Plan types: Single Rate, Time of Use, Demand, Controlled Load, EV Plan. One list for the plan browser's Plan type filter, the
library index and Home Assistant's library step that filters by them. Pure."""

from __future__ import annotations

import re
from typing import Any

# In this order wherever they're listed; a plan can be several (Time of Use with Demand and Controlled Load)
SINGLE_RATE, TIME_OF_USE, DEMAND, CONTROLLED_LOAD = "Single Rate", "Time of Use", "Demand", "Controlled Load"
EV_PLAN = "EV Plan"
PLAN_TYPES = (SINGLE_RATE, TIME_OF_USE, DEMAND, CONTROLLED_LOAD, EV_PLAN)
# Single Rate and Time of Use describe the import prices, so asking for both means either
PRICE_SHAPES = (SINGLE_RATE, TIME_OF_USE)
# Ticked = only plans that are; unticked = either (a plan being for EVs doesn't make it wrong for anyone else)
ONLY_WHEN_TICKED = (EV_PLAN,)
# Energy Made Easy has no field for it (maintainer 2026-12-23): a plan sold for EVs says so in its name, "EV" as its
# own capitals ("The EV Plan", "EVMax", "EASYEV", "EV Flex Charge") or "electric vehicle"; not inside a longer
# capitalised word ("LEVEL")
_EV_CAPITALS = re.compile(r"(?<![A-Z])EV|EV(?![A-Z])")
_EV_WORDS = re.compile(r"electric vehicle", re.IGNORECASE)


def is_ev_plan(name: str) -> bool:
    """Whether a plan's name says it's sold for electric vehicles."""
    return bool(_EV_CAPITALS.search(name or "") or _EV_WORDS.search(name or ""))


def plan_types(plan: dict[str, Any]) -> list[str]:
    """What kind of plan. Electricity only: gas and water have none."""
    if plan.get("fuel", "electricity") != "electricity":
        return []
    periods = (plan.get("import") or {}).get("periods") or []
    types = [TIME_OF_USE if len(periods) > 1 else SINGLE_RATE]
    if plan.get("demand"):
        types.append(DEMAND)
    if plan.get("controlled_load"):
        types.append(CONTROLLED_LOAD)
    if is_ev_plan(plan.get("plan") or ""):
        types.append(EV_PLAN)
    return types


def types_match(has: list[str], wanted: list[str]) -> bool:
    """Whether a plan of types `has` is what the library's Plan type step asked for (maintainer 2026-12-18): one of
    the price shapes ticked (Single Rate, Time of Use; none ticked = either), and Demand and Controlled Load exactly as
    ticked (unticked = only plans without them), and EV Plan only when ticked (unticked = either). Nothing ticked: every
    plan. Stricter than the plan browser's filter, where an unticked Demand or Controlled Load still lists plans with
    them."""
    if not wanted:
        return True
    shapes = [t for t in wanted if t in PRICE_SHAPES]
    return (not shapes or any(t in has for t in shapes)) and all(
        (t in has) == (t in wanted) for t in PLAN_TYPES if t not in PRICE_SHAPES + ONLY_WHEN_TICKED) and all(
        t in has for t in ONLY_WHEN_TICKED if t in wanted)
