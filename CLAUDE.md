# CLAUDE.md

Guidance for Claude Code when working in this repository. This file holds the rules and traps;
the README explains the package to users.

**Start of a session: read `CLAUDE-TODO.md`.** It holds planned and waiting work. Update it as items move (dated
status lines); remove an item once it's released.

## Project

Utility Tariff Engine (`Roving-Ronin/Utility-Tariff-Engine`, PyPI `utility-tariff-engine`, import
`utility_tariff_engine`) is the pricing maths shared by the two Home Assistant integrations (maintainer 2026-12-19,
"Option 1"):
- **Utility Tariff Assistant** (UTA, `Roving-Ronin/Utility-Tariff-Assistant`, GPL-3.0) provides the tariffs: the plan
  library and browser, price sensors with forecasts, the plan in use.
- **Utility Bill Assistant** (UBA, `Roving-Ronin/Utility-Bill-Assistant`, MIT) tracks what's used and paid: counting,
  bills, plan comparison, savings.
- Both install this package through their `manifest.json` `requirements`, so a plan is priced the same in each.

Licence: **MIT** (the LICENSE). The code moved here from UTA's `custom_components/utility_tariff_assistant/engine/`;
every commit to those files was made for the maintainer, who relicensed them MIT (2026-12-19). `counters.py` is
UTA's gas and water runtimes' counting, moved the same way (Option 1 stage 3, maintainer 2026-12-19), for Utility Bill
Assistant to count gas and water itself. Never bring in code
from elsewhere without checking its licence; never copy UTA's non-engine code (GPL-3.0).

**What stays in UTA** (library tooling, not pricing): `importers/` (Energy Made Easy and energy-manager converters),
`library_paths`, `postcodes`, `plan_ids`, `plan_names`. Nothing here may import them.

## Commands

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e . -r requirements_test.txt
python -m pytest -q
pip install ruff && ruff check .
pip install zizmor actionlint-py && zizmor . && actionlint
pip install build twine && python -m build && twine check --strict dist/*
```

CI on every push and PR: Tests (Ruff; pytest on Python 3.13 and 3.14; Package: no Home Assistant imports, build,
the schema in the wheel), Security (zizmor, actionlint, CodeQL for actions and python; also weekly).

## Module map

| File | Role |
|---|---|
| `model.py` | Plan dataclasses and `load_plan` |
| `validate.py` | Plan validation (errors block, warnings report); no third-party packages |
| `schema/tariff-plan.schema.json` | The plan format's JSON Schema (`SCHEMA_PATH`); `validate.py` adds the cross-field rules |
| `resolver.py` | **Moment → period and rate**, tiers (`used_kwh`), holidays, plan versions, `boundaries`, `next_change` |
| `forecast.py` | `build_forecast` (`{time, value}`) and `build_intervals` (Amber's `{start_time, end_time, per_kwh}`) |
| `demand.py` | `DemandMeter`: peak per month / bill / rolling 12 months, charge = peak x rate x days |
| `meter.py` | `Ledger`: per-period kWh and cost, day/month/cycle buckets, boundary and tier split |
| `loads.py` | Controlled loads → the household's two controlled-load meters |
| `billing.py` | `BillingCycle`: when bill periods start |
| `plan_types.py` | Plan types (Single Rate, Time of Use, Demand, Controlled Load, EV Plan: by the plan's name, maintainer 2026-12-23) and `types_match` (EV Plan filters only when ticked) |
| `gas.py` | Gas: m³ → MJ, blocks priced over a bill (water's steps too), `step_reached` (the step a bill has reached; `marginal_rate` is its rate), `scale_to_reads` |
| `water.py` | Water: fixed charges by meter size and sewer, usage split into water and sewerage; `usage_blocks` / `usage_step` (the steps for a meter size, the step reached); `home_settings`, `on_water_bill`, `BILL_INCLUDES` |
| `compare.py` | `PlanMeter`: one plan's meters (a `Ledger` per stream, a `DemandMeter` per charge) fed interval kWh, and `bill(today, "total" / "last_bill")` as a retailer adds it up; `demand_charges`, `plan_loads`. UTA's bill-estimate arithmetic, relicensed MIT (2026-12-20), for Utility Bill Assistant's plan comparison |
| `counters.py` | `GasCounter` / `WaterCounter`: a meter counted per local day (a sensor's readings, readings by hand, bills entered; a bill's reads are definitive), finished bills, totals and prices on a plan (`GasPricing`, `WaterPricing`). Hold state only: the integration stores them (`to_dict` / `load`), sets `cycle` and passes `today` |

## Rules

- **Never import Home Assistant** (the Tests workflow checks). Pure Python; the only dependency is `holidays`.
- **The integrations read the live plan library.** The plan format's rules (UTA's CLAUDE.md, "Released clients read
  the live library") hold here: a new top-level field is only a warning in `validate_plan`; anything that changes how
  prices are read bumps the plan format `version`.
- **A change here reaches users only through an integration release that pins it.** Breaking an API needs the UTA
  and UBA changes too (linked PRs) and a version that says so; until 1.0, a minor version may break, a patch never.
- All matching is in the plan's local wall-clock time; step through time in UTC (adding minutes to a zone-aware local
  time is wall-clock arithmetic and breaks across DST).
- Tier `used_kwh` is counted by the **window** period (the free window's kWh includes what overflowed to shoulder).
- `Resolver(...)` and holiday calendars read from disk (ZoneInfo, holidays): the integrations build them off the
  event loop. Don't add file reads elsewhere without saying so in the docstring.
- Ledgers are keyed by period `id`; never change how ids are derived.
- **Plan types** (`plan_types.py`, v0.6.0; maintainer 2026-12-23): Single Rate, Time of Use, Demand, Controlled Load,
  EV Plan, in title case. They're values in UTA's plan library index, which released integrations read: renaming one
  is a breaking change for the integrations (release it with their pins, UTA and UBA together). **EV Plan is found by
  the plan's name only** (`is_ev_plan`): Energy Made Easy has no field for it (checked 2026-12-23: no eligibility type,
  pricing model or controlled-load type names electric vehicles). "EV" as its own capitals, not inside a longer
  capitalised word (`(?<![A-Z])EV|EV(?![A-Z])`: "The EV Plan", "EVMax", "EASYEV", "EV Flex Charge", "EV Add On"; not
  "LEVEL"), or "electric vehicle" in any case; the `plan` field only (notes and descriptions caught non-EV plans).
  `types_match` filters on it only when ticked (unticked = EV Plans list with the rest), unlike Demand and Controlled
  Load (exactly as ticked). A new naming a retailer uses goes in with a test in `tests/test_plan_types.py`.
- `holidays` has **no upper limit** in `pyproject.toml` (2026-12-20: Home Assistant 2026.12.3 ships 0.111, 2026.11 had
  0.107; an integration's requirement is met by the one Home Assistant has, and a cap below it made hassfest fail and
  pip install a second copy). The test requirements keep `<0.110` while CI's tests need a Home Assistant whose botocore
  wants python-dateutil below 3 (0.110+ needs 4); Dependabot ignores it there.
- Time-dependent tests use `Australia/Sydney`.

## Releases and changelog
- **A PR titled `vX.Y.Z: …` releases `vX.Y.Z` when it's merged** (Release): the GitHub release with its CHANGELOG
  section as the notes, then the sdist and wheel built with that version and published to PyPI by trusted
  publishing (environment `pypi`; PyPI's publisher names `release.yaml`, so the whole release stays in that one
  workflow). Never put a version at the start of a PR that isn't a release. `[skip release]` in a PR's title, or on a
  line of its own in the description, stops it. **Don't write the marker in a release PR's description** at all (say
  "the skip marker" instead). To release after a skip: Actions → Release → Run workflow.
- `__version__` in `__init__.py` stays `0.0.0`: the release writes the tag's version into the build only. A PyPI
  version can never be uploaded twice: a failed publish after the release is made needs the next version.
- `CHANGELOG.md`: every release opens with a `### TL;DR`, rewritten as a whole when entries are added. Head a
  release's section `## vX.Y.Z (YYYY-MM-DD)` with the date it's prepared.

## Workflow security
- Never put `${{ ... }}` expressions inside `run:` scripts: pass them through `env:` and use `"$VAR"`.
  Issue titles, bodies and comments are attacker-controlled; read them only in `github-script` or via `env:`.
- `permissions: {}` (or `contents: read`) at workflow level; grant each job only what it needs.
- `actions/checkout` with `persist-credentials: false`, unless the job pushes with git.
- Actions are pinned by tag (`.github/zizmor.yml`), kept current by Dependabot.

## Repo conventions
- Issue templates use GitHub's default labels (`bug`, `enhancement`, `question`); the issue validator's `TEMPLATES`
  must list every template's headings, or its issues get closed.
- Changes that only touch `CLAUDE-TODO.md` go straight to main, no PR.
- Never commit or push without the maintainer's explicit approval.
