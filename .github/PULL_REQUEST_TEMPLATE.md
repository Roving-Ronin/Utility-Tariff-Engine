<!--- Provide a general summary of your changes in the Title above. -->

## Description

<!--- Describe your changes in detail. -->
<!--- If the change is breaking (an API or the plan format), detail what breaks for Utility Tariff Assistant and Utility Bill Assistant. -->

## Area(s) affected

- [ ] The plan format (`model.py`, `validate.py`, the schema)
- [ ] Rates, periods, forecasts (`resolver.py`, `forecast.py`)
- [ ] Costs, bill periods, demand (`meter.py`, `billing.py`, `demand.py`)
- [ ] Gas / water (`gas.py`, `water.py`)
- [ ] Repo only (README, workflows, tests)

## Related issues

<!--- Link the issue here, e.g. fixes #123 -->

## How has this been tested

<!--- Which plans, moments and usage. -->

## Type of change

Please delete options that are not relevant.

- [ ] Bug fix (non-breaking change which fixes an issue)
- [ ] New feature (non-breaking change which adds functionality)
- [ ] Breaking change (the integrations need a change too)
- [ ] Documentation update

## Checklist

- [ ] I have performed a self-review of my code
- [ ] `python -m pytest -q` passes, and I have added tests for new behaviour
- [ ] `ruff check .` passes
- [ ] I have updated CHANGELOG.md and the README if behaviour changed
