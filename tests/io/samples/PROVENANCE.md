# Test sample provenance — `tests/io/`

Per-format record of the fixtures used by the Stage 7 IO loader tests.

## `muse_xml` — GE MUSE XML

- **Source:** the four upstream BraveHeart example ECGs, vendored in-repo at
  `original/Example ECGs/example{1..4}.xml`.
- **Origin/license:** BIVectors/BRAVEHEART (https://github.com/BIVectors/BRAVEHEART),
  GPL-3. Shipped with the MATLAB project as its bundled examples.
- **Usage:** referenced **in place** from `original/` by `test_musexml.py` (not copied
  here — parallel to how goldens are referenced from `port_feasibility/reference/`).
- **Truth values:** `func_goldens_stage3.mat::raw_leads` (12×5000, mV) is the
  MATLAB-decoded lead matrix for `example1.xml`; the loader reproduces it at
  `max|Δ| = 0` (integer-exact decode). All four examples are 500 Hz, 5000 samples.

## `braveheart_mat` — BRAVEHEART native `.mat`

- **Fixture:** fabricated at test time (`test_native.py`) — a `data.ecg_raw` struct
  built from the `func_goldens_stage3` lead set and written with `scipy.io.savemat`,
  then round-tripped. No real public sample committed (the format is BraveHeart-native).

## `unformatted` — whitespace-delimited text

- **Fixture:** fabricated at test time (`test_native.py`) — the golden leads written as
  12 columns with a prepended sampling-frequency row (the format's freq-in-first-sample
  convention), then round-tripped. No real public sample committed.

## `generic_csv` — configurable numeric CSV (Stage 7b)

- **Fixture:** fabricated at test time (`test_generic_csv.py`) — the golden lead set
  written as 12 comma-separated columns in the default `generic_csv_params.csv`
  layout (`orientation=cols`, `unitspermv=1`, `lead_order = I II III AVR AVL AVF
  V1..V6`), then round-tripped at `max|Δ| = 0`. A second fixture drops the limb
  leads (I, II, V1..V6 only) to exercise the limb-lead reconstruction path. No real
  public sample committed (a "generic" CSV has no canonical source).

## `physionet_csv` — PhysioNet CSV export (Stage 7b)

- **Fixture:** fabricated at test time (`test_physionet_csv.py`) — the golden lead
  set written in the PhysioNet export layout (quoted header row, units row,
  `m:ss.SSSS` elapsed-time column), covering both the `mV` (gain 1) and `uV`
  (gain 1/1000) unit paths and the timestamp-based Hz inference. Round-tripped to
  `max|Δ| ≤ 1e-6` (the fixture stores 10 significant figures). No real public
  sample committed (PhysioNet CSV exports are not redistributable without a DUA per
  database).

## `bidmc_txt` / rdsamp — BIDMC & WFDB rdsamp text (Stage 7b)

- **Fixture:** fabricated at test time (`test_bidmc.py`) — the golden lead set
  written in the BIDMC layout (sample-index column + 12 leads, 200 units/mV) and in
  the WFDB `rdsamp` layout (time column + 16 columns, `aVR,aVL,aVF` ordering +
  VM/X/Y/Z), each round-tripped at `max|Δ| ≤ 1e-12`. No real public sample committed.

## `edf` — European Data Format (Stage 7b)

- **Fixture:** fabricated at test time (`test_edf.py`) with `pyedflib.EdfWriter`
  from the golden lead set. EDF stores 16-bit digital samples, so the round-trip is
  **lossy** — leads are compared within the physical quantization step (~1.5× the
  digital resolution), not at `max|Δ| = 0`. Dedicated fixtures exercise the
  descriptive-label normalization (`ECG II` → `ii`) and the trailing flat-artifact
  trimmer. No real public sample committed (a small redistributable 12-lead EDF was
  not sourced in-sandbox; the writer-based fixtures fully cover the loader logic).
