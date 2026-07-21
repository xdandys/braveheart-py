# Test data provenance — `tests/data/`

The single home for every on-disk artifact the test suite loads. All paths are
resolved from `tests/golden.py` (`GOLDENS_DIR`, `MUSE_DIR`, `EDF_DIR`, `DEMO_DIR`),
so the suite is self-contained and cwd-independent.

```
tests/data/
├── goldens/        # MATLAB golden .mat vectors — the regression oracle
│   └── matlab/         # the MATLAB scripts that generate those vectors
└── ecg/
    ├── muse/           # GE MUSE example{1..4}.xml inputs
    ├── edf/            # 6 pathological 200 Hz EDF resilience fixtures
    └── demographics/   # synthetic MUSE XML with a <PatientDemographics> block (C2)
```

## `goldens/` — MATLAB golden vectors

- **Source:** captured from MATLAB runs of the upstream BraveHeart pipeline (the
  regression oracle the port is validated against). The `func_goldens*` per-stage
  I/O vectors (incl. `func_goldens_stage11_abnormal.mat` — the Stage-11 resilience
  branches), `pipeline_example{1..4}.mat` full-pipeline outputs, and
  `nn_v{1,2}_example1.mat` neural-net vectors. `speed_trace.mat` (keys `ex1`..`ex4`)
  is the VCG-Speed compute block (`speed_graph_gui.m:59-81`: `speed_3d`/`accel_3d`
  + the four `min_max_locs` feature segments) at default blanking, captured on the
  `pipeline_example{1..4}` median beats for the E3 `metrics/speed.py` escape.
- **Regenerable** from MATLAB only, never from the Python port; treat as truth. The
  generator scripts live in `goldens/matlab/` (run in MATLAB against the upstream
  BraveHeart sources). Loaded via `tests/golden.py::load_golden` → `tests/conftest.py`.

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

## `ecg/demographics/` — synthetic MUSE XML with demographics

- **Source:** `example_demographics.xml` is a copy of `ecg/muse/example1.xml` with a
  `<PatientDemographics>` block injected after the `<RestingECG>` root
  (`PatientAge=72`, `Gender=MALE`, `Race=Caucasian`, plus a synthetic `PatientID`).
  The bundled MUSE examples are de-identified (no demographics), so this fixture
  supplies the *populated* case for the C2 demographics extractor + GUI auto-fill.
- **Why here, not `ecg/muse/`:** kept out of `MUSE_DIR` so the corpus-iterating tests
  (`test_controller.py`'s `MUSE_DIR.iterdir()` file-list check) still see exactly the
  four `example{1..4}.xml`. Resolved via `DEMO_DIR`.
- **Usage:** `test_demographics.py` (io + gui). Signal content is identical to
  `example1.xml`; only the demographics tags are added.

## `ecg/edf/` — real 200 Hz EDF resilience fixtures

- **Source:** 6 real-world records (200 Hz, 2000 samples/lead), the Stage-11
  resilience subset of the user's larger 200 Hz EDF corpus. **Copied** here (only
  these 6 are loaded by the suite). Two groups:
  - `converted_20250831_{133530,190030,200030,215220}.edf` — the original tranche-1/2
    subset; each hits a per-module / per-beat try→NaN degradation branch.
  - `converted_20250831_{134140,140700}.edf` — the abnormal-corpus additions:
    **134140** has a valid median beat but `nnet_flag = 1` (the non-early-out NNet-flag
    Quality path) plus a broad spread of range flags; **140700** trips the Quality
    **NaN-fiducial early-out** end-to-end (`mb_isnan = 1`, `sum_se` present). Selected
    by a full-corpus scan for the resilience branches the clean examples never hit.
- **Usage:** `test_stage11.py` (first 4) and `test_stage11_abnormal.py` (last 2) run
  the full port pipeline on each (`EDF_DIR`, `wavelet_level_highpass = 9`) and diff the
  `AnnoResult` row + Quality vector against `func_goldens_stage11{,_abnormal}.mat`.
  These exercise resilience branches the clean 500 Hz MUSE examples never hit.
- **Not covered:** the full 3198-file corpus contains **no** `missing_lead = 1` or
  genuine non-early-out `nnet_nan = 1` record, so those two Quality sub-branches have
  no real trigger and are left uncovered by golden (`missing_leads` itself is
  Stage-3 golden-tested; the Quality forcing they drive is trivial wiring).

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
