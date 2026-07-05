# Test data provenance — `tests/data/`

The single home for every on-disk artifact the test suite loads. All paths are
resolved from `tests/golden.py` (`GOLDENS_DIR`, `MUSE_DIR`, `EDF_DIR`), so the
suite is self-contained and cwd-independent.

```
tests/data/
├── goldens/        # MATLAB golden .mat vectors — the regression oracle
└── ecg/
    ├── muse/       # GE MUSE example{1..4}.xml inputs
    └── edf/        # 4 pathological 200 Hz EDF resilience fixtures
```

## `goldens/` — MATLAB golden vectors

- **Source:** captured from MATLAB runs of the upstream BraveHeart pipeline (the
  regression oracle the port is validated against). 20 `.mat` files: the
  `func_goldens*` per-stage I/O vectors, `pipeline_example{1..4}.mat` full-pipeline
  outputs, and `nn_v{1,2}_example1.mat` neural-net vectors.
- **History:** relocated here from `port_feasibility/reference/` (see PLAN.md change
  log). Loaded via `tests/golden.py::load_golden` → `tests/conftest.py` fixtures.
- **Regenerable** from MATLAB only, never from the Python port; treat as truth.

## `ecg/muse/` — GE MUSE XML inputs

- **Source:** the four upstream BraveHeart example ECGs, **copied** here from the
  read-only `original/Example ECGs/` git submodule (`example{1..4}.xml`).
- **Origin/license:** BIVectors/BRAVEHEART (https://github.com/BIVectors/BRAVEHEART),
  GPL-3. Shipped with the MATLAB project as its bundled examples.
- **Usage:** loaded by `test_musexml.py`, `test_registry.py`, and the
  `test_batch*.py` / `test_annoresult.py` pipeline tests (`MUSE_DIR`). Copied rather
  than referenced in place so the suite does not depend on the submodule being
  checked out.
- **Truth values:** `func_goldens_stage3.mat::raw_leads` (12×5000, mV) is the
  MATLAB-decoded lead matrix for `example1.xml`; the loader reproduces it at
  `max|Δ| = 0` (integer-exact decode). All four examples are 500 Hz, 5000 samples.

## `ecg/edf/` — real 200 Hz EDF resilience fixtures

- **Source:** 4 real-world records (`converted_20250831_{133530,190030,200030,215220}.edf`,
  200 Hz, 2000 samples/lead), the Stage-11 resilience subset of the user's larger
  200 Hz EDF corpus. **Copied** here (only these 4 are loaded by the suite).
- **Usage:** `test_stage11.py` (`EDF_DIR`) runs the full port pipeline on each and
  diffs the whole `AnnoResult` row against `func_goldens_stage11.mat`. These exercise
  resilience branches (per-module / per-beat try→NaN) the clean 500 Hz MUSE examples
  never hit.

---

## Fabricated at test time (no committed artifact)

The remaining Stage-7 IO loader formats have **no file under `tests/data/`** — each
fixture is synthesized into `tmp_path` from the golden lead set and round-tripped.
Recorded here for completeness.

### `braveheart_mat` — BRAVEHEART native `.mat`

- **Fixture:** fabricated at test time (`test_native.py`) — a `data.ecg_raw` struct
  built from the `func_goldens_stage3` lead set and written with `scipy.io.savemat`,
  then round-tripped. No real public sample committed (the format is BraveHeart-native).

### `unformatted` — whitespace-delimited text

- **Fixture:** fabricated at test time (`test_native.py`) — the golden leads written as
  12 columns with a prepended sampling-frequency row (the format's freq-in-first-sample
  convention), then round-tripped. No real public sample committed.

### `generic_csv` — configurable numeric CSV (Stage 7b)

- **Fixture:** fabricated at test time (`test_generic_csv.py`) — the golden lead set
  written as 12 comma-separated columns in the default `generic_csv_params.csv`
  layout (`orientation=cols`, `unitspermv=1`, `lead_order = I II III AVR AVL AVF
  V1..V6`), then round-tripped at `max|Δ| = 0`. A second fixture drops the limb
  leads (I, II, V1..V6 only) to exercise the limb-lead reconstruction path. No real
  public sample committed (a "generic" CSV has no canonical source).

### `physionet_csv` — PhysioNet CSV export (Stage 7b)

- **Fixture:** fabricated at test time (`test_physionet_csv.py`) — the golden lead
  set written in the PhysioNet export layout (quoted header row, units row,
  `m:ss.SSSS` elapsed-time column), covering both the `mV` (gain 1) and `uV`
  (gain 1/1000) unit paths and the timestamp-based Hz inference. Round-tripped to
  `max|Δ| ≤ 1e-6` (the fixture stores 10 significant figures). No real public
  sample committed (PhysioNet CSV exports are not redistributable without a DUA per
  database).

### `bidmc_txt` / rdsamp — BIDMC & WFDB rdsamp text (Stage 7b)

- **Fixture:** fabricated at test time (`test_bidmc.py`) — the golden lead set
  written in the BIDMC layout (sample-index column + 12 leads, 200 units/mV) and in
  the WFDB `rdsamp` layout (time column + 16 columns, `aVR,aVL,aVF` ordering +
  VM/X/Y/Z), each round-tripped at `max|Δ| ≤ 1e-12`. No real public sample committed.

### `edf` (loader unit tests) — European Data Format (Stage 7b)

- **Fixture:** fabricated at test time (`test_edf.py`) with `pyedflib.EdfWriter`
  from the golden lead set — distinct from the real `ecg/edf/` corpus above, which
  drives the Stage-11 pipeline test. EDF stores 16-bit digital samples, so the
  round-trip is **lossy** — leads are compared within the physical quantization step
  (~1.5× the digital resolution), not at `max|Δ| = 0`. Dedicated fixtures exercise
  the descriptive-label normalization (`ECG II` → `ii`) and the trailing flat-artifact
  trimmer.
