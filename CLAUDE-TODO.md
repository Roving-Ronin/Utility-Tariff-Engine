# CLAUDE-TODO

Planned and waiting work. Dated status lines; remove an item once it's released.

## Option 1, stage 3: counters for UBA
- 2026-12-19: `counters.py` (v0.2.0b1): UTA's gas and water counting, pure, for UBA to count gas and water itself.

## Later stages (UTA's and UBA's CLAUDE-TODO hold the detail)
- Stage 3: UBA counts gas and water itself. Stage 4: UBA compares plans (with and without solar and battery).
  Stage 5: UTA drops what has moved. Anything they need from the maths lands here first, released, then pinned.

## Open
- Gas bill figure limits (maintainer 2026-12-19): heating value 30-45 MJ/m³, correction factor 0.8-1.2, as UTA's and
  UBA's forms and bill actions check them. Next engine release: `gas.HEATING_VALUE_RANGE` / `CORRECTION_RANGE` and a
  check in `GasCounter.enter_bill`, so both integrations use one definition (bump both pins together).
- `holidays` cap below 0.110 (python-dateutil 4): lift with Home Assistant.
