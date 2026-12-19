"""Shared test helpers: a minimal valid plan and the CovaU SolarMax plan as checked against a bill (2026-11-21)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).resolve().parent / "fixtures"
SOLARMAX = FIXTURES / "solarmax.json"


def read_json(path: Path):
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


@pytest.fixture
def solarmax_data():
    return read_json(SOLARMAX)


@pytest.fixture
def solarmax(solarmax_data):
    from utility_tariff_engine import Resolver, load_plan

    return Resolver(load_plan(solarmax_data))


def minimal_plan(**overrides):
    """A valid one-period plan to build test cases from."""
    plan = {
        "format": "ha_tariff_plan",
        "version": 1,
        "country": "AU",
        "region": "NSW",
        "retailer": "Test",
        "plan": "Test Plan",
        "effective_from": "2026-07-01",
        "source": {"type": "manual", "checked": "2026-07-01"},
        "currency": "AUD",
        "timezone": "Australia/Sydney",
        "supply_charge": {"rate": 1.0, "unit": "per_day"},
        "import": {"periods": [{"id": "anytime", "name": "Anytime", "rate": 0.30, "default": True}]},
        "export": {"periods": [{"id": "fit", "name": "FiT", "rate": 0.05, "default": True}]},
    }
    plan.update(overrides)
    return plan
