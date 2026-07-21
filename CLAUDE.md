# CLAUDE.md — BraveHeart Python

Orientation for any Claude session working in this repo.

## What this is

A Python port of **BraveHeart** (BIVectors/BRAVEHEART, GPL-3), a MATLAB tool for
ECG/VCG analysis (GEH, lead morphology, VCG-loop morphology). It is a
pip-installable `braveheart` package = headless library + CLI/batch runner +
PySide6 GUI, with numerical parity to the MATLAB original proven by golden tests.

The port is feature-complete (compute layer, CLI, and GUI) and validated against
the MATLAB regression oracle. Behavioral differences from the MATLAB original are
documented in `doc/DIFFERENCES.md`; the numeric-parity ledger (library swaps,
tolerances, deliberately preserved MATLAB quirks) is in `doc/PARITY.md`.

## Repo layout

- `src/braveheart/` — the package, organized into logical subpackages:
  `math/ signal/ annotate/ core/ metrics/ io/ pipeline/ gui/` (plus `data/` for
  the vendored ONNX net + preset CSVs, and `cli.py`).
- `tests/` — golden-based regression suite, mirroring `src/braveheart/`. All on-disk
  test data lives under `tests/data/` (`goldens/` = the MATLAB regression oracle;
  `goldens/matlab/` = the MATLAB scripts that generate it; `ecg/muse/` = GE MUSE XML
  inputs; `ecg/edf/` = pathological 200 Hz resilience EDFs). Paths resolve from
  `tests/golden.py` (`GOLDENS_DIR`/`MUSE_DIR`/`EDF_DIR`); see `tests/data/PROVENANCE.md`.
  **Preserve `goldens/`** — it is regenerable from MATLAB only, never from the port.
- `doc/` — `DIFFERENCES.md` (user-visible differences) and `PARITY.md` (numeric ledger).
- `original/` — upstream MATLAB source, kept locally as a **read-only** parity
  reference. Not tracked in git (gitignored) and not shipped; clone from
  github.com/BIVectors/BRAVEHEART if absent.

## Key conventions

- **Tooling:** `uv` for deps/venv; `ruff` (lint+format); `mypy` (strict, typed);
  `pytest`. Python **3.12+**.
- **Neural net:** **V2 only** (V1 / FSST is not supported). Inference is **ONNX
  Runtime**, no PyTorch.
- **Parity discipline:** every ported unit has a pytest test comparing it to its
  MATLAB golden at a documented `max|Δ|` tolerance. The golden suite is the gate —
  a change is not done until `uv run pytest` is green.
- **1-based indexing:** MATLAB is 1-indexed; fiducial offsets (`qend=S-(Q-1)`,
  `1000/hz`, `+1` in fiducial extraction) are load-bearing. Deliberate MATLAB-parity
  quirks are flagged in-code with a `# MATLAB-parity` marker — do not "fix" them
  without a golden to prove the change.

## Commands

```bash
uv sync                 # install deps
uv run pytest           # run the golden/regression suite (the gate)
uv run ruff check       # lint
uv run ruff format      # format
uv run mypy src         # type-check
braveheart --help       # CLI
```
