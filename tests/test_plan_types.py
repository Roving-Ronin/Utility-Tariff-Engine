import pytest

from utility_tariff_engine.plan_types import (
    CONTROLLED_LOAD,
    DEMAND,
    EV_PLAN,
    SINGLE_RATE,
    TIME_OF_USE,
    is_ev_plan,
    plan_types,
    types_match,
)


def plan(name="Plan", periods=1, **extra):
    return {"plan": name, "import": {"periods": [{"id": f"p{i}"} for i in range(periods)]}, **extra}


@pytest.mark.parametrize("name", [
    "The EV Plan - OCT2026 (Controlled Load)", "EVMax VIC Jemena Residential TOU", "EASYEV Residential (Flexible Rate)",
    "NSW ENGIE - EV Flex Charge Elec", "EV Add On", "Night Saver Electric Vehicle",
])
def test_names_sold_for_evs(name):
    assert is_ev_plan(name)


@pytest.mark.parametrize("name", ["SolarMax VIC Jemena Residential TOU", "LEVEL Saver", "Everyday Saver", "Revive", ""])
def test_names_that_are_not(name):
    assert not is_ev_plan(name)


def test_plan_types_in_order():
    assert plan_types(plan("The EV Plan", 3, demand=[{}], controlled_load=[{}])) == [
        TIME_OF_USE, DEMAND, CONTROLLED_LOAD, EV_PLAN]
    assert plan_types(plan("Basic")) == [SINGLE_RATE]
    assert plan_types({**plan("EV Gas"), "fuel": "gas"}) == []


def test_ev_plan_filters_only_when_ticked():
    ev, other = [TIME_OF_USE, EV_PLAN], [TIME_OF_USE]
    assert types_match(ev, [TIME_OF_USE]) and types_match(other, [TIME_OF_USE])
    assert types_match(ev, [EV_PLAN]) and not types_match(other, [EV_PLAN])
    assert not types_match([TIME_OF_USE, CONTROLLED_LOAD, EV_PLAN], [EV_PLAN])  # Controlled Load still exactly as ticked
    assert types_match([TIME_OF_USE, CONTROLLED_LOAD, EV_PLAN], [EV_PLAN, CONTROLLED_LOAD])
