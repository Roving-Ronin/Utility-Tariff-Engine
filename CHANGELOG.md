# Changelog

## v0.3.0b1 (2026-12-19)

### TL;DR

Gas and water meters can be filled in from Home Assistant's recorder, and a gas bill's heating value and correction
factor are checked against one set of limits for both integrations. Nothing changes in how plans are priced.

### Added

- `GasCounter.backfill` / `WaterCounter.backfill`: days from the recorder's statistics of the meter sensor, in place of
  what they held. Days an entered bill covers keep the bill's figures, finished bill periods over them are priced
  again, and the lifetime figures aren't touched (they count live). Water's first day moves back to them.
- `gas.HEATING_VALUE_RANGE` (30-45 MJ/m³) and `gas.CORRECTION_RANGE` (0.8-1.2): what a bill's figures may be.

### Changed

- `GasCounter.enter_bill` refuses a heating value or correction factor outside those ranges (it took anything above 0).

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
