# Changelog

## v0.2.0b1 (2026-12-19)

### TL;DR

Gas and water meters counted a day at a time, so Utility Bill Assistant can count gas and water itself and price them
exactly as Utility Tariff Assistant did. Nothing changes in how plans are priced.

### Added

- `counters`: `GasCounter` and `WaterCounter`, a meter counted per local day from a sensor's readings, meter readings
  entered by hand or bills entered (a bill's reads are definitive), its finished bills, totals (today, this bill,
  lifetime) and the price of the next MJ or kL, on a plan (`GasPricing.from_resolver`, `WaterPricing`). Pure: the
  integration stores them, sets their bill periods and passes today's date. Moved from Utility Tariff Assistant's gas
  and water runtimes, relicensed MIT by their author.
- `gas.blocks_on`, `water.home_settings`, `water.on_water_bill`, `water.BILL_INCLUDES`.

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
