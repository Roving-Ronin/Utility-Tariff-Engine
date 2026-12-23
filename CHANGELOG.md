# Changelog

## v0.6.0 (2026-12-23)

### TL;DR

A fifth plan type, **EV Plan**: plans whose name says they're sold for electric vehicles (Energy Made Easy has no field
for it), and the types are now in title case: Single Rate, Time of Use, Demand, Controlled Load, EV Plan. Prices don't
change.

### Added

- `plan_types.EV_PLAN` and `is_ev_plan(name)`: "EV" as its own capitals ("The EV Plan", "EVMax", "EASYEV", "EV Flex
  Charge") or "electric vehicle" in the plan's name; not "EV" inside a longer capitalised word. `plan_types` lists it
  last.
- `types_match` filters on EV Plan only when it's ticked: unticked, EV Plans and others both list (unlike Demand and
  Controlled Load, which match exactly as ticked).

### Changed

- The plan type names are title case (maintainer 2026-12-23): `"Single Rate"`, `"Time of Use"`, `"Controlled Load"`
  (were `"Single rate"`, `"Time of use"`, `"Controlled load"`). They're values in the plan library's index, so an
  integration must use the same version to read it.

## v0.5.0 (2026-12-20)

### TL;DR

The step (block) a bill has reached, not just its price: `gas.step_reached` and `water.usage_step`, for the Current
Step sensors in Utility Tariff Assistant. Prices don't change.

### Added

- `gas.Step` and `gas.step_reached(part)`: the step a stretch so far has reached (its number from 1, rate, what's
  counted towards the limits, where it ends so far and what's left, how many steps there are). `marginal_rate` is now
  its rate, so the price and the step can't disagree.
- `water.usage_blocks(plan, meter_mm)`: the water usage steps for a meter size and how often they reset, and
  `water.usage_step(plan, kl, days, meter_mm, already)`: the water step reached (`usage_rate`'s).

## v0.4.1 (2026-12-20)

### TL;DR

`holidays` is no longer capped below 0.110: Home Assistant 2026.12.3 ships 0.111, and the cap would have had pip install
an older copy beside it (hassfest refuses an integration requiring it). Nothing else changes.

### Fixed

- The `holidays` requirement is `>=0.60`, with no upper limit: an integration uses the copy Home Assistant has.

## v0.4.0b1 (2026-12-20)

### TL;DR

Plans can be priced side by side on the same usage (`compare.PlanMeter`), for Utility Bill Assistant's plan
comparison, and a gas bill can give the MJ it prints instead of meter reads.

### Added

- `compare.PlanMeter`: one plan's meters (grid import, export, each metered controlled load, each demand charge) fed
  interval kWh by stream; `bill(today, "total" | "last_bill")` adds up supply for the days, usage, controlled loads
  (energy and their own daily fee), demand, less feed-in, with `complete` when every meter counted from the bill's first
  day; `to_dict` / `restore`. `compare.demand_charges` and `compare.plan_loads`. Utility Tariff Assistant's
  bill-estimate arithmetic, relicensed MIT by its author.
- `GasCounter.enter_bill(..., billed_mj=)`: a bill's MJ in place of reads it doesn't print (m³ = MJ / (heat value x
  correction)); its days are the bill's, like a bill with reads, and no meter reading is taken from it.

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
