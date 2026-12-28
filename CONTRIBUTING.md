# Contributing

Bug reports, example data and pull requests are welcome.

## Set up

```
git clone <your fork>
cd OpenMFG
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # macOS and Linux
python -m pip install -e ".[dev]"
```

## Before opening a pull request

```
ruff check .
ruff format .
pytest
```

## Guidelines

- Put units in names: `diameter_mm`, `cutting_speed_m_min`.
- State the assumptions and limits of an equation in its docstring.
- Test each calculation against a value worked out by hand or taken from a cited source.
- Raise `ValueError` for impossible inputs instead of returning a misleading number.
- Only submit data you have the right to share. Label synthetic data as synthetic.
- Keep each pull request to one change, and link the issue it addresses.
