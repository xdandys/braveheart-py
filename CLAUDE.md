# CLAUDE.md — BraveHeart Python Port

Orientation for any Claude session working in this repo.

## What this is

A Python port of **BraveHeart** (BIVectors/BRAVEHEART, GPL-3), a MATLAB tool for
ECG/VCG analysis (GEH, lead morphology, VCG-loop morphology). Goal: a
pip-installable `braveheart` package = headless library + CLI/batch runner +
PySide6 GUI, with numerical parity to the MATLAB original proven by golden tests.

## Read this first

**`PLAN.md` (repo root) is the master, living plan.** Start every session by
reading it — it holds the staged roadmap, the current status of each stage, the
confirmed design decisions, and the change log. Keep it updated as you work:
mark stage status, record achieved validation tolerances, and log any deviation.

**GUI sessions (Stage 9) — read `PORTING-GUI.md`, not all of `PLAN.md`.** Stages
1–8/10/11 are complete; their ~2000-line detail is irrelevant to GUI work and
just wastes context. For any GUI stage, read **`PORTING-GUI.md`** (self-contained:
compute-API table, 10-section map, architecture, all substages A–H) plus only
`PLAN.md`'s status table (top) and the Stage 9 pointer (~line 1353). Pull specific
`PLAN.md` compute-stage sections on demand if a stage references one. Update
`PORTING-GUI.md` (status + change log) as you work, same discipline as `PLAN.md`.

A stage is **not done** until `uv run pytest` is green for its golden tests.

## Repo layout

- `original/` — upstream MATLAB source (204 `.m` files, flat). **Read-only
  reference.** Do not modify.
- `port_feasibility/` — completed feasibility study. Contains the validated
  assets we build on:
  - `port_feasibility/python/compat/` — 12 MATLAB-equivalent numeric modules,
    verified to machine precision. Port them into their natural subpackage
    (`math/`/`signal/`, homes pinned in `PLAN.md` Stage 2) — **not** a
    `src/braveheart/compat/` bucket. Keep the algorithm equivalent (deviations
    logged + golden still green); rename/restructure freely. Flag any deliberate
    MATLAB-parity quirk in place with a docstring + a `# MATLAB-parity` marker.
  - `port_feasibility/python/nnet_infer.py` — the NNetV2 ONNX annotation path.
  - `port_feasibility/artifacts/*.onnx` — the exported neural nets.
  - `port_feasibility/FEASIBILITY.md` — the analysis, gotchas, and parity results.
    (The MATLAB golden `.mat` vectors that used to live in
    `port_feasibility/reference/` have been consolidated into `tests/data/goldens/`;
    see below.)
- `src/braveheart/` — the port (created starting at Stage 1; see `PLAN.md` for
  the subpackage layout: `math/ signal/ annotate/ core/ metrics/ io/
  pipeline/ gui/`).
- `tests/` — golden-based regression suite, mirroring `src/braveheart/`. All on-disk
  test data is consolidated under `tests/data/` (`goldens/` = the MATLAB regression
  oracle, 55 per-function I/O pairs + 4 full-pipeline outputs; `ecg/muse/` = the GE
  MUSE XML inputs; `ecg/edf/` = the 4 pathological 200 Hz resilience EDFs). Paths are
  resolved from `tests/golden.py` (`GOLDENS_DIR`/`MUSE_DIR`/`EDF_DIR`); see
  `tests/data/PROVENANCE.md`. **Preserve `goldens/`** — it is regenerable from MATLAB
  only, never from the port.

## Key conventions

- **Tooling:** `uv` for deps/venv; `ruff` (lint+format); `mypy` (typed); `pytest`.
  Python **3.12+**.
- **Neural net:** **V2 only** (V1 is deprecated and dropped — no FSST needed).
  Inference is **ONNX Runtime**, no PyTorch.
- **Parity discipline:** every ported unit gets a pytest test comparing it to its
  MATLAB golden at a documented `max|Δ|` tolerance. MATLAB trial is still active,
  you can run it (e.g. to retrieve some remaining goldens) in /opt/MATLAB
- **1-based indexing:** MATLAB is 1-indexed; fiducial offsets (`qend=S-(Q-1)`,
  `1000/hz`, `+1` in fiducial extraction) are load-bearing. Be careful porting.
- **Organization:** do NOT replicate the original's flat single-directory dump —
  code goes in the logical subpackages defined in `PLAN.md`.

## Commands

```bash
uv sync                 # install deps
uv run pytest           # run the golden/regression suite (the stage gate)
uv run ruff check       # lint
uv run ruff format      # format
uv run mypy src         # type-check
braveheart --help       # CLI (once Stage 8 lands)
```
