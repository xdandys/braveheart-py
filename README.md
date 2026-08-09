# braveheart

A Python port of **BraveHeart** ([BIVectors/BRAVEHEART](https://github.com/BIVectors/BRAVEHEART),
GPL-3), a tool for electrocardiographic (ECG) and vectorcardiographic (VCG)
analysis — Global Electrical Heterogeneity (GEH), lead morphology, and VCG-loop
morphology from 12-lead ECGs.

A single `braveheart` package = headless analysis library + CLI/batch runner +
PySide6 GUI, with numerical parity to the MATLAB original proven by golden
regression tests.

![The BraveHeart GUI: 12-lead / VCG traces, median beats, the interactive 3D VCG
loop, and the annotation controls.](doc/images/gui-screenshot.png)

> **Unofficial community port.** Not affiliated with, endorsed by, or maintained
> by the BraveHeart authors (Hans F. Stabenau & Jonathan W. Waks). The algorithms
> and methods are theirs (see [Credits and citation](#credits-and-citation)); this
> Python translation is independent. Please report issues with *this port*
> [here](https://github.com/xdandys/braveheart-py/issues) — not against the upstream
> MATLAB repository.

## Download (self-contained bundles)

Pre-built, self-contained bundles for **Windows** and **Linux** are attached to each
[GitHub Release](../../releases) — no Python, uv, or dependency install required.
Download the archive for your OS, extract it, and run from the `braveheart/` folder:

- **GUI** — run `braveheart-gui` (`braveheart-gui.exe` on Windows).
- **CLI / batch** — run `braveheart` (`braveheart.exe`), e.g. `braveheart --help`.

Both live in the same folder and share one bundled runtime. The bundles are built by
`.github/workflows/release.yml` (PyInstaller) and are the recommended path for end
users. To develop against the code, install from source instead:

## Install

Requires Python 3.12+. The project is installed from source with
[uv](https://docs.astral.sh/uv/), which manages the venv and dependencies:

```bash
git clone https://github.com/xdandys/braveheart-py
cd braveheart-py
uv sync                 # create the venv and install runtime + dev deps
uv sync --extra gui     # also install the (optional) PySide6 GUI dependencies
```

## Usage

```bash
# One ECG -> a single metrics row (stdout, or -o file.csv)
uv run braveheart analyze ecg.xml --format muse_xml

# A folder of ECGs -> processed_ecgs / check_ecg_list / errors CSVs
uv run braveheart batch ./ecgs --format muse_xml

# Launch the interactive GUI (requires `uv sync --extra gui`)
uv run braveheart-gui
```

Both subcommands accept `--annoparams <file.csv>` and `--qualparams <file.csv>` to
supply custom annotation / quality parameters (2-column `name,value` and
`name,low,high` CSVs; see the packaged `Annoparams.csv` / `Qualparams.csv`). A
co-located `<basename>.anno` sidecar always overrides `--annoparams`.

## Differences from the MATLAB original

See [`doc/DIFFERENCES.md`](doc/DIFFERENCES.md) (features, design, deliberately
dropped support) and [`doc/PARITY.md`](doc/PARITY.md) (numeric swaps, tolerances,
preserved MATLAB quirks).

## Versioning

This port tracks two **independent** version axes, so upstream's numbering and this
project's own changes never collide:

- **Port version** — `braveheart.__version__` (currently **0.1.0**), plain
  [SemVer](https://semver.org). This is the package's own version, and it bumps on
  *this project's* schedule: patch/minor/major for fork fixes and features,
  independently of upstream.
- **Upstream parity** — `braveheart.__upstream_version__` (currently **MATLAB
  BraveHeart v1.8.2**). Metadata, *not* part of the port version. It moves only when
  a new upstream release is merged and the golden regression suite is re-greened, and
  it is the single source of truth for the version stamped into result rows.

The two are composed only for display — `braveheart --version`, the GUI title bar,
and the About dialog show e.g. `0.1.0 (parity: MATLAB BraveHeart v1.8.2)`. When a new
MATLAB release lands: diff upstream tag→tag, port the deltas, re-green `pytest`, then
bump `__upstream_version__` (and usually a minor `__version__`), recording the mapping
in [`CHANGELOG.md`](CHANGELOG.md). See [`doc/PARITY.md`](doc/PARITY.md) for the
version-specific parity ledger.

## Development

```bash
uv run pytest           # golden/regression suite (the per-stage gate)
uv run ruff check       # lint
uv run ruff format      # format
uv run mypy src         # type-check
uv run braveheart --help
```

## Authorship

Most of this port was written by an AI model (Claude Opus 4.8), under human
direction and review. The golden regression suite and the numeric-parity ledger
in [`doc/PARITY.md`](doc/PARITY.md) are how that work was held to the MATLAB
original.

## Credits and citation

All credit for the algorithms, methods, and original implementation belongs to the
BraveHeart authors, **Hans F. Stabenau, MD, PhD & Jonathan W. Waks, MD**
([BIVectors/BRAVEHEART](https://github.com/BIVectors/BRAVEHEART), copyright
2016–2026). This project is an independent Python port of their work.

If you use this in research, please link the upstream repository and cite their
methods manuscript:

> Stabenau, H. F. and Waks, J. W.
> **BRAVEHEART: Open-source software for automated electrocardiographic and
> vectorcardiographic analysis.**
> *Computer Methods and Programs in Biomedicine* 242, 107798 (Dec 2023).
> [doi:10.1016/j.cmpb.2023.107798](https://doi.org/10.1016/j.cmpb.2023.107798)

## License

GPL-3.0-or-later, inherited from the upstream BraveHeart project.
