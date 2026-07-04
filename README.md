# braveheart

A Python port of **BraveHeart** ([BIVectors/BRAVEHEART](https://github.com/BIVectors/BRAVEHEART),
GPL-3), a tool for electrocardiographic (ECG) and vectorcardiographic (VCG)
analysis — Global Electrical Heterogeneity (GEH), lead morphology, and VCG-loop
morphology from 12-lead ECGs.

The goal is a pip-installable `braveheart` package = headless analysis library +
CLI/batch runner + PySide6 GUI, with numerical parity to the MATLAB original
proven by golden regression tests.

> **Status:** early port. See [`PLAN.md`](PLAN.md) for the staged roadmap and
> current status of each stage, and [`CLAUDE.md`](CLAUDE.md) for orientation.

## Install

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync                 # create the venv and install runtime + dev deps
uv sync --extra gui     # also install the (optional) GUI dependencies
```

## Development

```bash
uv run pytest           # golden/regression suite (the per-stage gate)
uv run ruff check       # lint
uv run ruff format      # format
uv run mypy src         # type-check
uv run braveheart --help
```

## License

GPL-3.0-or-later, following the upstream BraveHeart project.
