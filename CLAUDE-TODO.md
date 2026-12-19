# CLAUDE-TODO

Planned and waiting work. Dated status lines; remove an item once it's released.

## Option 1, stage 2: UTA uses the package
- 2026-12-19: next, once v0.1.0b1 is on PyPI (stage 1 released: package, tests, workflows, PyPI trusted publisher).
- UTA's `manifest.json` `requirements` adds `utility-tariff-engine==<version>`; its `engine/` keeps only the
  library modules (importers, library_paths, postcodes, plan_ids, plan_names) and imports the rest from here. UTA's
  scripts and CI install the package too. No behaviour change; UTA's library-plan schema test reads `SCHEMA_PATH`.

## Later stages (UTA's and UBA's CLAUDE-TODO hold the detail)
- Stage 3: UBA counts gas and water itself. Stage 4: UBA compares plans (with and without solar and battery).
  Stage 5: UTA drops what has moved. Anything they need from the maths lands here first, released, then pinned.

## Open
- `holidays` cap below 0.110 (python-dateutil 4): lift with Home Assistant.
