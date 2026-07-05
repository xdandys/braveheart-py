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

## Deferred (Stage 7b)

`generic_csv`, `physionet_csv`, `load_ecg` (BIDMC/rdsamp), and `edf` will each get a
downloaded real public sample (PhysioNet-sourced where possible) under
`tests/io/samples/<format>/`, recorded here, when 7b lands.
