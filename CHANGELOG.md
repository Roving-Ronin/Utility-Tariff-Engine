# Changelog

## v0.1.0b1 (2026-12-19)

### TL;DR

The first release: Utility Tariff Assistant's pricing engine as its own MIT package, so Utility Tariff Assistant and
Utility Bill Assistant price plans the same way. Nothing changes in how a plan is priced.

### Added

- The engine from Utility Tariff Assistant v2.0.0b6, moved here and relicensed MIT by its author: plans
  (`load_plan`, `validate_plan`), rates at a moment (`Resolver`), price forecasts, bill periods (`BillingCycle`),
  costs over time (`Ledger`), demand charges (`DemandMeter`), controlled loads, plan types, gas and water.
- `SCHEMA_PATH`: the plan format's JSON Schema, shipped in the package.
- Tests on Python 3.13 and 3.14; releases to PyPI from a PR titled with the version.
