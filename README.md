# braveheart

A Python port of **BraveHeart** ([BIVectors/BRAVEHEART](https://github.com/BIVectors/BRAVEHEART),
GPL-3), a tool for electrocardiographic (ECG) and vectorcardiographic (VCG)
analysis — Global Electrical Heterogeneity (GEH), lead morphology, and VCG-loop
morphology from 12-lead ECGs.

A pip-installable `braveheart` package = headless analysis library + CLI/batch
runner + PySide6 GUI, with numerical parity to the MATLAB original proven by
golden regression tests.

## Install

Requires Python 3.12+.

```bash
pip install braveheart            # runtime library + CLI
pip install "braveheart[gui]"     # also install the PySide6 GUI
```

For development, [uv](https://docs.astral.sh/uv/) is used for the venv and deps:

```bash
uv sync                 # create the venv and install runtime + dev deps
uv sync --extra gui     # also install the (optional) GUI dependencies
```

## Usage

```bash
# One ECG -> a single metrics row (stdout, or -o file.csv)
uv run braveheart analyze ecg.xml --format muse_xml

# A folder of ECGs -> processed_ecgs / check_ecg_list / errors CSVs
uv run braveheart batch ./ecgs --format muse_xml
```

Both subcommands accept `--annoparams <file.csv>` and `--qualparams <file.csv>` to
supply custom annotation / quality parameters (2-column `name,value` and
`name,low,high` CSVs; see the packaged `Annoparams.csv` / `Qualparams.csv`). A
co-located `<basename>.anno` sidecar always overrides `--annoparams`.

## Differences from the MATLAB original

See [`doc/DIFFERENCES.md`](doc/DIFFERENCES.md) (features, design, deliberately
dropped support) and [`doc/PARITY.md`](doc/PARITY.md) (numeric swaps, tolerances,
preserved MATLAB quirks).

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
