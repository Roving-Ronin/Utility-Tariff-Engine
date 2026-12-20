"""Utility Tariff Engine: Australian electricity, gas and water tariffs priced from usage.

Pure Python, no Home Assistant imports: plans in the `ha_tariff_plan` format (loaded and validated), the period and
rate at any moment (tiers, holidays, plan versions), price forecasts, bill periods, per-period ledgers, demand charges,
gas blocks and water steps. Utility Tariff Assistant and Utility Bill Assistant both price with it, so a plan costs the
same in each.
"""

from importlib.resources import files

from . import compare, counters, gas, water
from .billing import BillingCycle
from .demand import DemandMeter
from .loads import SLOTS as LOAD_SLOTS, default_slots, load_slots
from .forecast import build_forecast, build_intervals
from .meter import BUCKETS, Bucket, Ledger, bucket_start
from .model import FORMAT, VERSION, DemandCharge, Period, Plan, Stream, Tier, Window, load_plan
from .resolver import RateResult, Resolver
from .validate import ValidationResult, validate_plan

__version__ = "0.0.0"  # set from the release tag when a release is built
#: The plan format's JSON Schema (editors, CI; `validate_plan` adds the cross-field rules)
SCHEMA_PATH = files(__package__) / "schema" / "tariff-plan.schema.json"

__all__ = [
    "SCHEMA_PATH",
    "__version__",
    "compare",
    "counters",
    "gas",
    "water",
    "BillingCycle",
    "LOAD_SLOTS",
    "default_slots",
    "load_slots",
    "FORMAT",
    "VERSION",
    "Plan",
    "Period",
    "Stream",
    "Tier",
    "Window",
    "DemandCharge",
    "DemandMeter",
    "load_plan",
    "RateResult",
    "Resolver",
    "build_forecast",
    "build_intervals",
    "BUCKETS",
    "Bucket",
    "Ledger",
    "bucket_start",
    "ValidationResult",
    "validate_plan",
]
