# Utility Tariff Engine

[![PyPI][pypi-badge]][pypi-url]
[![Python][python-badge]][pypi-url]
[![downloads][downloads-badge]][pypi-url]
[![release][release-badge]][release-url]
[![stars][repo-stars-badge]][repo-url]
[![license][license-badge]][license-url]

[![maintained][maintained-badge]][commits-url]
[![activity][activity-badge]][commits-url]
[![Tests][tests-badge]][tests-url]
[![Security][security-badge]][security-url]
[![Buy Me a Coffee][bmac-badge]][bmac-url]

___

> [!WARNING]
> **Under development.** The engine is moving out of [Utility Tariff Assistant][uta-url] into this package. Until the
> first stable release, anything here may change between versions.

The pricing engine behind [Utility Tariff Assistant][uta-url] and [Utility Bill Assistant][uba-url], the Home Assistant
integrations for Australian electricity, gas and water tariffs. Both install it from PyPI, so a plan is priced the same
way in each: Utility Tariff Assistant shows the prices, Utility Bill Assistant works out the bills and which plan is
cheaper.

You don't need to install it yourself: Home Assistant installs it with either integration.

## What it does

Pure Python, no Home Assistant imports:

- **Plans** in the `ha_tariff_plan` format (the [plan library][library-url]'s): loaded (`load_plan`) and checked
  (`validate_plan`, plus the JSON Schema at `SCHEMA_PATH` for editors and CI).
- **The rate at any moment** (`Resolver`): time-of-use periods on the plan's own clock, seasons, public holidays,
  plan versions, tiers and capped rates, controlled loads, and when the rate next changes.
- **Price forecasts** (`build_forecast`, `build_intervals`), in the shapes the Energy dashboard, EMHASS, HAEO and Nimbus
  read.
- **Bill periods** (`BillingCycle`): monthly on a day, every N days, or meter reads.
- **Usage priced over time** (`Ledger`): kWh and cost per period, day, month and bill, split at period boundaries and
  across tiers.
- **Demand charges** (`DemandMeter`): the peak per month, bill or rolling year, priced per day.
- **Gas and water** (`gas`, `water`): m³ to MJ, blocks and steps priced over a bill's days, fixed charges by meter
  size, sewerage.

```python
from datetime import datetime
from zoneinfo import ZoneInfo

from utility_tariff_engine import Resolver, load_plan, validate_plan

result = validate_plan(plan_dict)          # errors block, warnings report
resolver = Resolver(load_plan(plan_dict))  # builds holiday calendars: off the event loop in Home Assistant
rate = resolver.rate_at("import", datetime(2026, 12, 19, 17, 0, tzinfo=ZoneInfo("Australia/Sydney")), {})
print(rate.period.name, rate.rate)
```

## Licence

MIT (the [LICENSE](LICENSE)). The code moved here from Utility Tariff Assistant (GPL-3.0), relicensed by its author so
both integrations can use it. The plan library's data stays in Utility Tariff Assistant, under CC BY 4.0.

<!-- Badges -->
[bmac-badge]: https://img.shields.io/badge/Buy%20Me%20a%20Coffee-support-FFDD00?style=flat-square&logo=buymeacoffee&logoColor=black
[pypi-badge]: https://img.shields.io/pypi/v/utility-tariff-engine?style=flat-square&label=PyPI&color=blue
[python-badge]: https://img.shields.io/pypi/pyversions/utility-tariff-engine?style=flat-square&label=Python
[downloads-badge]: https://img.shields.io/pypi/dm/utility-tariff-engine?style=flat-square&label=Downloads
[release-badge]: https://img.shields.io/github/v/release/Roving-Ronin/Utility-Tariff-Engine?style=flat-square&color=blue&label=Release&include_prereleases
[maintained-badge]: https://img.shields.io/badge/Maintained-yes-brightgreen?style=flat-square
[activity-badge]: https://img.shields.io/github/commit-activity/y/Roving-Ronin/Utility-Tariff-Engine?style=flat-square&label=Commit%20Activity
[license-badge]: https://img.shields.io/github/license/Roving-Ronin/Utility-Tariff-Engine?style=flat-square&label=License
[repo-stars-badge]: https://img.shields.io/github/stars/Roving-Ronin/Utility-Tariff-Engine?style=flat-square&logo=github&label=Repo%20Stars
[tests-badge]: https://img.shields.io/github/actions/workflow/status/Roving-Ronin/Utility-Tariff-Engine/tests.yaml?branch=main&label=Tests&style=flat-square
[security-badge]: https://img.shields.io/github/actions/workflow/status/Roving-Ronin/Utility-Tariff-Engine/security.yaml?branch=main&label=Security&style=flat-square

<!-- References -->
[bmac-url]: https://www.buymeacoffee.com/rovingronin
[pypi-url]: https://pypi.org/project/utility-tariff-engine/
[repo-url]: https://github.com/Roving-Ronin/Utility-Tariff-Engine
[release-url]: https://github.com/Roving-Ronin/Utility-Tariff-Engine/releases
[commits-url]: https://github.com/Roving-Ronin/Utility-Tariff-Engine/commits/main
[tests-url]: https://github.com/Roving-Ronin/Utility-Tariff-Engine/actions/workflows/tests.yaml
[security-url]: https://github.com/Roving-Ronin/Utility-Tariff-Engine/actions/workflows/security.yaml
[license-url]: https://github.com/Roving-Ronin/Utility-Tariff-Engine/blob/main/LICENSE
[uta-url]: https://github.com/Roving-Ronin/Utility-Tariff-Assistant
[uba-url]: https://github.com/Roving-Ronin/Utility-Bill-Assistant
[library-url]: https://roving-ronin.github.io/Utility-Tariff-Assistant/
