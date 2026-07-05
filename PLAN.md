# BraveHeart MATLAB → Python Port — Staged Implementation Plan

> **This is the master, living plan.** I keep it updated as implementation
> progresses — checking off stages, recording deviations, and noting validation
> results as each stage lands. **Every new implementation session starts by
> re-reading this file to recover state.** See `CLAUDE.md` for orientation.

**Status legend:** ⬜ not started · 🟨 in progress · ✅ done

| Stage | Title | Status |
|---|---|---|
| 1 | Project scaffolding & infrastructure | ✅ |
| 2 | MATLAB-compat primitives + Layer-0 math utilities | ✅ |
| 3 | Signal processing: filtering, peaks, pacing-spike, noise | ✅ |
| 4 | Beat detection & annotation (heuristic + NNetV2) — substaged 4a/4b/4c | ✅ |
| 5 | Core data classes (the OOP spine) | ✅ |
| 6 | GEH & morphology calculation modules + Quality — substaged 6a/6b/6c/6d | ✅ |
| 7 | IO loaders (first pass) + format registry — substaged 7a/7b | ✅ |
| 8 | `batch_calc` orchestrator + CLI / batch mode — substaged 8a/8b | ✅ |
| 9 | GUI (PySide6), built in substages | ⬜ |
| 10 | Non-default config completion & parity (Tendstr + alt-options) — substaged 10a/10b | ✅ |
| 11 | Extended ECG corpus & resilience-branch validation | ✅ |

**Execution order ≠ table order for the two appended stages** (added 2026-07-05
after the Stage-6 completion audit; numbered by append, not by sequence).
**Stage 10** depends only on the compute layer (Stages 2–6) → do it next, before
or in parallel with Stage 7; it MUST land before Stage 9 exposes the
`Tendstr`/`baseline_flag`/`origin_flag`/`align_flag`/`transform_matrix_str`
dropdowns to users. **Stage 11** depends on Stage 8 (needs the headless batch
pipeline) → run it after Stage 8. Existing Stages 7–9 keep their numbers so
earlier references stay valid.

---

## Context

**Why this project exists.** BraveHeart (BIVectors/BRAVEHEART, GPL-3) is a
MATLAB tool for electrocardiographic (ECG) and vectorcardiographic (VCG)
analysis — it computes Global Electrical Heterogeneity (GEH), lead morphology,
and VCG-loop morphology metrics from 12-lead ECGs. We are porting it to Python
to remove the MATLAB + toolbox licensing dependency (Signal Processing, Deep
Learning, Wavelet, Parallel Computing toolboxes) and to get a faster, freely
distributable, scriptable library + CLI + GUI.

**What's already done (feasibility phase — complete).** See `port_feasibility/`:
- **No numerical blocker.** All 16 "risky" MATLAB functions (the entire Wavelet
  Toolbox layer — `wden`'s proprietary `'mln'` rescaling, `modwt`/`imodwt`,
  Morse `cwt`, plus `fsst`, `resample`, `svd`, `findpeaks`, `sgolay`, …) were
  ported to pure numpy/scipy/pywt and **verified to machine precision** against
  MATLAB golden vectors. Ported modules live in `port_feasibility/python/compat/`.
- **The neural network is solved.** The default median-beat re-annotation net
  (**NNetV2**) was exported from MATLAB to **ONNX (opset 13)** and reproduces
  end-to-end in pure Python (fiducials bit-exact, 100 % per-sample class
  agreement). Runtime is **ONNX Runtime only** — no PyTorch, no retraining. The
  full V2 path (resample→butter LPF→z-score→ONNX→Viterbi→fiducial extraction) is
  ported in `port_feasibility/python/nnet_infer.py`.
- **Golden oracle captured.** MATLAB-locked artifacts (unrecoverable after the
  trial license expires) are saved as scipy-readable `.mat`: the two ONNX nets,
  55 per-function I/O vectors (`reference/func_goldens.mat`), and full-pipeline
  outputs for 4 example ECGs (`reference/pipeline_example{1..4}.mat` — 85 GEH +
  215 lead-morphology + 42 VCG-morphology metrics each). These are our
  regression oracle for the whole port and must be preserved.

**Decisions for this port (confirmed with user):**
- **V2 neural net only.** V1 (`MedianAnnoNet`, FSST-based) is deprecated and
  dropped. This lets us skip the FSST layer (`fsst_compat.py`) entirely.
- **GUI:** PySide6 (Qt) + embedded matplotlib for 2D plots + pyqtgraph/VisPy for
  interactive 3D VCG loops and draggable fiducials. Built last, in substages.
- **IO first pass:** the simple loaders — BraveHeart native `.mat`, unformatted
  text, generic CSV, PhysioNet CSV — plus **EDF** (via `pyedflib`) **and GE MUSE
  XML**. MUSE was promoted into the first pass (2026-07-05): it is the format of
  **all four `Example ECGs/` files**, so it is the only format that can validate
  the loaders against real data and unlock full-pipeline golden testing (Stages
  8/11) — see Stage 7a. WFDB/DICOM and all proprietary vendor formats (Philips
  XML, SCP-ECG/BioSig, MFER, …) plus the XML **demographics/metadata** extraction
  remain **deferred** to a later optional pass / to the batch+GUI stages that need
  them.
- **Python 3.12+**, managed with **uv**.

**Intended outcome.** A pip-installable Python package `braveheart` exposing (a)
a headless analysis library mirroring the MATLAB class structure, (b) a `braveheart`
CLI / batch runner, and (c) a PySide6 GUI — with a golden-based regression suite
proving numerical parity with the MATLAB original at every stage.

---

## Guiding principles (apply to every stage)

1. **Golden-driven parity.** Each ported unit is validated against its MATLAB
   golden (`port_feasibility/reference/*.mat`) with an explicit `max|Δ|`
   tolerance, wired into pytest. No unit is "done" until its golden test passes.
2. **Reuse the feasibility work.** The feasibility `compat/` modules and
   `nnet_infer.py` are validated assets — port them into their natural
   subpackage (`math/`, `signal/`, …), not a `compat/` bucket. You may rename,
   re-signature, split, merge, type, and re-document freely; what must stay
   invariant is the *algorithm*. Deviate from the original algorithm only with a
   good reason, logged in the change log, and only if the golden parity test
   still passes. Every ported unit keeps a golden test at a documented `max|Δ|`.
6. **Flag MATLAB-parity quirks in place.** Some ported code deliberately
   reproduces a MATLAB numerical quirk (hazen quantile, SVD sign
   canonicalization, `filtfilt` padlen, `wden` `'mln'` factor, not-a-knot
   spline, `modwt` filter scaling, `findpeaks` greedy-by-height). Since these no
   longer live in a dedicated `compat/` folder, each such unit must carry a
   docstring explaining the quirk **and** a one-line marker comment
   `# MATLAB-parity: do not change without re-running the golden` so a later
   cleanup pass doesn't "simplify" it away.
3. **Mind 1-based indexing.** MATLAB is 1-indexed; fiducial math uses load-bearing
   offsets (`qend = S-(Q-1)`, `1000/hz` sample-time, `+1` in fiducial extraction).
   Centralize index conventions and test them.
4. **Layered bottom-up build.** Follow the dependency layers (leaf utils →
   signal → annotation → classes → morphology → orchestration → GUI) so every
   stage only depends on already-tested code.
5. **Preserve resilience semantics.** MATLAB wraps each metric/module in
   try/catch → NaN. Replicate this (per-metric NaN fallback, `.allnan()`
   constructors) so one bad computation never aborts a batch.

---

## Package layout (deliberately NOT the original's flat 204-file directory)

The MATLAB source dumps every `.m` file into one directory. The port must be
organized into logical subpackages by responsibility. Target tree:

```
src/braveheart/
├── __init__.py
├── cli.py                 # CLI entry point (Stage 8)
├── data/                  # packaged non-code assets: *.onnx nets, preset CSVs
├── math/                  # leaf math utils (Stage 2): geometry, vectors,
│                          #   transforms (kors/dower/ecgtransform), derivatives,
│                          #   curve_length, saiqrst, mean/max_vector, medianbeat …
│                          #   incl. MATLAB-parity primitives deriv5/deriv2nd5,
│                          #   interp1_spline, matlab_quantile, svd_canon,
│                          #   sgolay, polyfit
├── signal/                # filtering, peaks, pacing-spike, noise (Stage 3)
│                          #   ecgfilter, findpeaksecg, qrs_width_est,
│                          #   pacing spike removal, noise_test, missing_leads
│                          #   incl. MATLAB-parity primitives wander_remove,
│                          #   modwt/imodwt, wden_modwt, findpeaks, findpeakswavelet,
│                          #   resample_matlab, cwt_morse, medfilt1
├── annotate/              # beat detection & annotation (Stage 4)
│                          #   heuristic (annoMF, autoMFannotate, wave*, energyoff,
│                          #   findT*), nnet (NNetV2 ONNX path), median beat build,
│                          #   outlier/pvc
├── core/                  # value classes (Stage 5): annoparams, ecg12, vcg, beats
├── metrics/               # GEH & morphology (Stage 6): geh_calculations, vcg_calc,
│                          #   vcg_morphology, lead_morphology, tcrt, svd_twave,
│                          #   plane_svd, beat_stats, hrv, quality, qualparams,
│                          #   normal/abnormal vals, module_output
├── io/                    # loaders + format registry (Stage 7): registry,
│                          #   loaders/{braveheart_mat, unformatted, generic_csv,
│                          #   physionet_csv, edf}, lead reconstruction
├── pipeline/              # batch_calc orchestrator + batch runner (Stage 8)
└── gui/                   # PySide6 app, substaged (Stage 9): app, views/, dialogs/,
                           #   widgets/ (embedded matplotlib + pyqtgraph)
tests/                     # mirrors the package; golden-based regression suite
```

Rules: no module lives at the top level except `cli.py`/`__init__.py`; each
subpackage has its own `__init__.py` exposing a clean public API; tests mirror
the source tree (`tests/math/`, `tests/signal/`, `tests/metrics/`, …). Every
stage below names the subpackage it populates.

## Stage 1 — Project scaffolding & infrastructure

**Goal:** a professional, empty-but-runnable Python project with the subpackage
skeleton above in place. No BraveHeart logic yet beyond migrating the validated
feasibility assets.

- **uv project**, `src/` layout: `src/braveheart/` (package), `tests/`,
  `pyproject.toml` (PEP 621 metadata, `requires-python = ">=3.12"`).
- **Subpackage skeleton** created empty per the layout above (`compat/`, `math/`,
  `signal/`, `annotate/`, `core/`, `metrics/`, `io/`, `pipeline/`, `gui/`, each
  with `__init__.py`), with `tests/` mirroring it.
- **Runtime deps:** numpy, scipy, PyWavelets, onnxruntime, pyedflib, shapely
  (for `plane_svd` loop area/perimeter). **Dev deps:** pytest, pytest-cov, ruff,
  mypy. GUI deps (PySide6, pyqtgraph) added later as an optional extra
  `[project.optional-dependencies] gui`.
- **Tooling config** in `pyproject.toml`: ruff (lint + format), mypy (typed
  package), pytest (test discovery + markers), coverage.
- **Console entry point:** `braveheart = "braveheart.cli:main"` (stub for now).
- **Package data:** vendor the two `.onnx` nets into `src/braveheart/data/` and
  load via `importlib.resources`. Vendor the annotation/quality preset CSVs
  (`Annoparams.csv`, `Qualparams.csv`, presets) as package data too.
- **Golden test harness:** `tests/conftest.py` fixtures that locate and
  `scipy.io.loadmat` the goldens from `port_feasibility/reference/`, plus an
  `assert_close(actual, expected, tol)` helper reporting `max|Δ|`. Copy or
  reference the golden `.mat` files into the test tree so tests run offline.
- **CI:** GitHub Actions workflow (lint + type-check + test on 3.12/3.13).
- **Docs:** create `PLAN.md` (this plan) and `CLAUDE.md` (project orientation +
  pointer to `PLAN.md`) at the project root; a short `README.md`.

**Done when:** `uv sync` works; `uv run pytest`, `uv run ruff check`, and
`uv run mypy` all run green on an empty suite; the ONNX nets load from package
data; `braveheart --help` prints.

**✅ Done (2026-07-04).** All gates green on Python 3.12.13 (venv provisioned by
uv from the `.python-version` pin): `uv sync` (23 pkgs), `uv run ruff check`,
`uv run ruff format --check`, `uv run mypy src` (12 files, strict), `uv run pytest`
(17 smoke tests pass), `braveheart --help`/`--version`. Wheel builds and bundles
the net + CSVs.
- **Layout built:** `src/braveheart/` package + 8 empty subpackages
  (`math/ signal/ annotate/ core/ metrics/ io/ pipeline/ gui/`), `cli.py`
  stub, `data/` with `net_path()`/`preset_path()` `importlib.resources` accessors.
  `tests/` mirrors the tree (`tests/golden.py` = `load_golden` + `assert_close`
  `max|Δ|` helper; `conftest.py` fixtures; `test_smoke.py`).
- **Vendored data** → `src/braveheart/data/`: `MedianAnnoNetV2.onnx` + 8 preset
  CSVs (`Annoparams`, `Qualparams`, `ecg_formats`, `generic_csv_params`,
  `quality_presets`, `search_presets`, `transform_mats`, `batch_settings`).
- **Tooling:** hatchling build backend; ruff (E,F,I,UP,B) with
  `extend-exclude = [original, port_feasibility]`; mypy strict with
  `ignore_missing_imports` overrides for scipy/onnxruntime/pyedflib/shapely/pywt;
  pytest `pythonpath=["."]` + `golden` marker; dev deps as a PEP 735
  `[dependency-groups]` (installed by default on `uv sync`). CI on 3.12/3.13.
- **Deviations from the stage text:**
  - **V2 net only** vendored (not "the two nets") — V1 is dropped; it stays as an
    unpackaged reference in `port_feasibility/artifacts/`.
  - Goldens **referenced in place** from `port_feasibility/reference/` via
    `tests/golden.py` (no ~2.9 MB copy into `tests/`).
  - Data assets bundle automatically because `data/` is inside the package; listed
    under `[tool.hatch.build.targets.wheel] artifacts` (an initial `force-include`
    caused duplicate-path build failures and was removed).
  - `git init` done (branch `main`); **no commits** made.
  - `mypy src` (not bare `mypy`) is the type gate — `src`-only checking.

---

## Stage 2 — MATLAB-compat primitives + Layer-0 math utilities

**Goal:** the reusable numerical bedrock everything else calls.

- **Port & harden the feasibility `compat/` modules** from
  `port_feasibility/python/compat/` into their natural subpackage (no
  `src/braveheart/compat/` bucket — see principle #2), converting each self-test
  into a pytest golden test. Homes (decided now to avoid later ambiguity):
  - → **`math/`**: `deriv5`/`deriv2nd5`, `interp1_spline`, `matlab_quantile`,
    `svd_canon`, `sgolay` + `polyfit` (from `misc_signal`).
  - → **`signal/`**: `wander_remove`, `modwt`/`imodwt`, `wden_modwt`,
    `findpeaks_compat`, `findpeakswavelet`, `resample_matlab`, `cwt_morse`,
    `medfilt1` (from `misc_signal`).

  You may rename/re-signature/split/merge freely; the algorithm stays
  equivalent (deviations logged + golden still green). **Skip `fsst_compat`**
  (V1-only). Preserve every documented gotcha as a docstring + the
  `# MATLAB-parity` marker (principle #6) + a regression test: filtfilt padlen,
  not-a-knot spline, hazen quantile, svd sign canonicalization, findpeaks
  greedy-by-height, modwt filter scaling, wden `'mln'` factor.
- **Port Layer-0 leaf math** (no internal deps): `deriv2nd5`, `curve_length`,
  `norm_corr`, `korsmatrix`, `dowermatrix`, `ecgtransform`, `azel2xyz`,
  `xyz2azel`, `vector`, `dihedral`, `center_of_mass`, `mirror`, `middlethird`,
  `resamp_loc`, `shift_xyz`, `max_vector`, `mean_vector`, `mean_vector_leadmorph`,
  `saiqrst`, `vm_integral`, `min_max_locs`, `ecg_axis`, `loop_rotation_dir`,
  `medianbeat`. Group into `braveheart/math/` (geometry, vectors, derivatives,
  transforms).

**Validate against:** `func_goldens.mat`, `func_goldens_extra.mat`.
**Done when:** every migrated compat module and leaf util has a passing golden
test at its documented tolerance.

**✅ Done (2026-07-04).** All gates green: `uv run pytest` (89 tests, 72 new
`@pytest.mark.golden`), `uv run mypy src` (30 files, strict), `uv run ruff check`
+ `ruff format --check`. Achieved parity (worst-case `max|Δ|`, all far inside the
documented tolerances):
- **`math/` compat:** `deriv5`/`deriv2nd5` **0 (bit-exact)**; `interp1_spline`
  2.2e-16; `matlab_quantile`/`prctile`/`median` 4.4e-16; `svd_canon` 3.4e-15;
  `sgolay` g 7.4e-16 / deriv1 2.8e-16; `polyfit` 3.3e-16.
- **`signal/` compat:** `modwt_M` 4.4e-16, `imodwt_band234` 3.3e-16; `wden_out`
  5.7e-12; `medfilt1` **0**; `wander_remove` 2.2e-16 (maxlvl exact); `findpeaks`
  **exact index set**; `findpeakswavelet` **QRS/QRSwav bit-exact**, R 3.6e-16;
  `resample` 8.9e-16; `cwt_morse` 2.6e-16.
- **Layer-0 leaf math (24 fns):** all ≤ 2.8e-14 vs fresh MATLAB goldens (kors/
  dower/com/max_vector/shift_xyz/min_max_locs/medianbeat/resamp_loc **exact**).
- **New golden asset:** `port_feasibility/matlab/gen_goldens_layer0.m` →
  `reference/func_goldens_layer0.mat` (89 fields, example1 median VCG + 12L median
  beat + raw VCG; MATLAB R2026a). Captured now while the trial license lasts, per
  the verification strategy. `conftest.py` gains a `func_goldens_layer0` fixture.
- **Module homes:** `math/` = `derivatives, interpolate, quantile, svd, sgolay,
  rounding, arrays, geometry, transforms, vectors, curves`; `signal/` = `modwt,
  wden, medfilt, wander, peaks, findpeakswavelet, resample, cwt`. Each carries its
  MATLAB-parity docstring + `# MATLAB-parity` marker.
- **Deviations from the stage text:**
  - **MODWT consolidated to one implementation.** The three feasibility copies
    (`modwt.py` rec-filter FFT, `wden_modwt.py` reversed-dec FFT, `findpeakswavelet.py`
    spatial-roll dec) collapse into a single canonical `signal/modwt.py` (rec-filter
    FFT). Verified it satisfies `modwt_M`, `imodwt_band234`, `wden_out` **and** the
    `findpeakswavelet` R/QRS goldens (risk #1 resolved — no fallback needed;
    `rec_lo == dec_lo[::-1]` for orthogonal wavelets, and R is squared so the
    dec-filter sign convention washes out).
  - **`np.trapz` → `np.trapezoid`** (numpy 2.5 removed `trapz`); added
    `math/rounding.py::matlab_round` (round-half-away-from-zero) for
    `center_of_mass`/`resamp_loc`.
  - **`misc_signal` split** as planned: `sgolay`/`polyfit` → `math/sgolay.py`,
    `medfilt1` → `signal/medfilt.py`. `fsst_compat` skipped (V1-only).
  - `norm_corr`'s unequal-length path has **no golden**: MATLAB's own `norm_corr`
    errors on unequal lengths at its `isnan(a)|isnan(b)` guard, so only the
    equal-length call is valid (the Python truncation branch is kept but untested).
  - The `sgolay_b_*` projection matrices in `func_goldens_extra.mat` are not
    ported — no BraveHeart code uses `b`; only the differentiation matrix `g` and
    `conv(-g[:,1])` first derivative are needed.

---

## Stage 3 — Signal processing: filtering, peaks, pacing-spike removal, noise

**Goal:** raw-ECG conditioning and R-peak detection (dependency Layers 1–2).

- **Filtering:** `ecgfilter` (HPF via `wander_remove` on mirrored signal +
  `middlethird`; LPF via `wden` `'modwtsqtwolog'/'s'/'mln'`), `baseline_shift_hfs`,
  `baseline_voltage`. Reuse Stage-2 `wander_remove`/`wden_modwt`.
- **Peak detection:** `findpeaksecg` (dispatches to `findpeaks` or Stage-2
  `findpeakswavelet`), `qrs_width_est` (uses `medfilt1`).
- **Pacing-spike removal:** `find_and_interpolate_pacing_spikes_12L` (uses Morse
  `cwt` → Stage-2 `cwt_morse`), `wavelet_find_spikes`, `pacer_spike_removal`,
  `interpolate_pacer_spikes`, fallback `remove_pacer_spikes` (width-based).
- **Noise:** `noise_test`, `findHighpassLvl`, `missing_leads`, `mod_z_score`,
  `median_abs_dev` / `mean_abs_dev`.

**Validate against:** `func_goldens.mat` filter/peak vectors; sanity-check filter
output on the `Example ECGs/` raw leads.
**Done when:** `ecgfilter`, `findpeaksecg`, and pacing-spike interpolation
reproduce MATLAB outputs on the golden signals.

**✅ Done (2026-07-04).** All gates green: `uv run pytest` (112 tests, 38 new
`@pytest.mark.golden` in `tests/signal/`), `uv run mypy src` (35 files, strict),
`uv run ruff check` + `ruff format --check`. Achieved parity (worst-case
`max|Δ|`, all far inside tolerances):
- **Filtering:** `ecgfilter` both/HF/LF **1.9e-13** (level reported exact);
  `wander_remove` auto-level (`n=0`) branch **≤1e-13**; `baseline_shift_hfs`
  leads + shifts **0 (bit-exact)**; `baseline_voltage` **0**.
- **Peaks:** `findpeaksecg` **exact index set** (both wavelet + quantile paths);
  `qrs_width_est` width/qr/rs **exact**, start/end **exact**, removed mask exact.
- **Pacing:** `interpolate_pacer_spikes` **0**; `wavelet_find_spikes` **exact**;
  `pacer_spike_removal` endspikes **exact** + NaN-blanked signal aligned;
  `find_and_interpolate_pacing_spikes_12L` spikeless **6.7e-16** (synthetic paced
  case), `None`/identity + all-zero flags on the unpaced example.
- **Noise:** `snr` **1.4e-13**; `noise_test` `sig_noise_ratio` 1.4e-13 /
  `lf_noise_var` 1.9e-14, flags/matrices exact; `mod_z_score` **0** (incl.
  MAD-zero → mean-AD fallback); `median/mean_abs_dev` ≤4.2e-17;
  `findhighpass_lvl` exact; `missing_leads` exact.
- **New golden asset:** `port_feasibility/matlab/gen_goldens_stage3.m` →
  `reference/func_goldens_stage3.mat` (91 fields; example1 raw 12-lead, a
  synthetic paced ECG12 to exercise the spike branch, a zeroed lead for
  `missing_leads`; MATLAB R2026a). `conftest.py` gains a `func_goldens_stage3`
  fixture.
- **Module homes:** `signal/` = `ecgfilter, baseline, ecgpeaks, pacing, noise`
  (+ the extended `wander`).
- **Deviations from the stage text:**
  - **Pure-array, class-decoupled signatures.** Every function takes plain
    arrays / a name-keyed `leads` dict + explicit params (defaulted to the
    `Annoparams` defaults) and returns arrays/dicts. Indices are **0-based**
    (goldens are 1-based; tests bridge with `+1`). The class glue — `ECG12.filter`,
    `VCG.remove_pacer_spikes`/`baseline_shift`, `Annoparams.*_samp` — is Stage 5.
  - **Three distinct 12-lead orderings** handled via name-keyed dicts:
    `ecgfilter`/`baseline_shift_hfs` stack `avR,avF,avL`; `noise_test` builds its
    arrays `avR,avL,avF`; the `ECG12` *fieldnames* order used by
    `find_and_interpolate...`/`missing_leads` is **`avF,avL,avR`** (the real
    `ECG12.m` property order — not the `avR,avF,avL` initially assumed).
  - **`wander_remove` extended** with the MATLAB `n==0` auto-level branch
    (`n=ceil(log2((freq/2)/(hr/60)))`, needs `freq`/`hr`). Its 3rd return stays
    `max_lvl` (Stage-2 golden parity, not MATLAB's `lvl=n`); `ecgfilter` computes
    its own reported LF level.
  - **`noise_test`/`missing_leads` are the numeric cores** (take `leads` dict +
    params); the ECG12-object MATLAB wrappers are Stage 5. `snr` ported as
    `10*log10(Σsig²/Σnoise²)`; all `var` use `ddof=1` (MATLAB sample variance).
  - **Quirks preserved + flagged** (`# MATLAB-parity`): `interpolate_pacer_spikes`
    MF is a no-op (smoothing commented out upstream) and the 12-lead path calls
    `pacer_mf_samp(500)` with the literal 500; the `_spike_bounds` `+1`/`-2` edge
    offsets; `pacer_spike_removal` indexing `qrs_peak[t]` against the
    post-NaN-removal width array (aligned only when no beats dropped).
  - `wavelet_find_spikes` returns only locations (the widths output is discarded
    by every caller). `find_and_interpolate...` returns `(None, None, flags)`
    when nothing is paced (MATLAB returns `[]`), so the caller keeps the original.

---

## Stage 4 — Beat detection & annotation (heuristic + NNetV2)

**Goal:** turn R-peaks into fiducial points (Q, QRS, S, T, Tend).

Populates `annotate/`. This stage is the largest so far (~1,800 lines of MATLAB
across 16 functions in two independent subsystems) and — crucially — **most of
its golden oracle does not exist yet**: only `nn_v2_example1.mat` is captured, so
the heuristic annotator, `find_outliers`, and `pvc_stats` have no MATLAB
reference. Per the feasibility judgement (change log 2026-07-04) the stage is
therefore built in **three independently golden-gated substages** rather than one
monolithic session. Follow the Stage-3 discipline: pure-array / class-decoupled
signatures (name-keyed arrays + explicit params, 0-based indices; tests bridge
1-based goldens with `+1`); the `Beats`/`ECG12`/`VCG` class glue is Stage 5.

**Golden prerequisite (do before 4b/4c).** Author
`port_feasibility/matlab/gen_goldens_stage4.m` →
`reference/func_goldens_stage4.mat` while the MATLAB trial license lasts (it is a
live deadline — see memory). It must capture: `annoMF` outputs
(`Q/newQRS/S/T/Tend`) on the example median beats with the default `Tendstr =
'Energy'`; the wave-boundary primitives on a representative window; `find_outliers`
and `pvc_stats` outputs on a multi-beat example. Add a `func_goldens_stage4`
fixture to `conftest.py`. The NNetV2 golden (`nn_v2_example1.mat`, fields
`scores`, `Q=23/S=73/T=195/Tend=247`, `sum_se`, `flag`, `nan_count`) already
exists, so **4a has no MATLAB dependency**.

### Stage 4a — NNetV2 annotation path (default) — lowest risk, do first

Fully written and machine-precision-validated in feasibility
(`port_feasibility/python/nnet_infer.py`, 140 lines: ONNX session,
`viterbi_decode`, `extract_fiducial_points`, resample→500 Hz→butter 100 Hz
LPF+filtfilt→z-score). This substage is a **relocation + wiring**, not a fresh
port.

- Migrate `nnet_infer.py` → `braveheart/annotate/nnet.py`, wrapping
  `nnet_median_annotateV2` (T-peak search + Shannon-entropy `sum_se` included).
  Load the ONNX net via the Stage-1 `data.net_path()` accessor; create the
  `InferenceSession` **once** and reuse.
- **V1 (`nnet_median_annotate`, FSST, `extract_points`) is intentionally not
  ported.**
- Carry forward the one flagged caveat: MATLAB `resample()` vs the port's
  `resample_poly` (nnet_infer.py:103) — confirm parity holds against the golden.

**Validate against:** `nn_v2_example1.mat` (scores, fiducials
Q=23/S=73/T=195/Tend=247, `sum_se`). **Done when:** V2 re-annotation reproduces
the golden fiducials exactly and `sum_se`/scores within tolerance.

**✅ Done (2026-07-04).** All gates green: `uv run pytest` (119 tests, 7 new
`@pytest.mark.golden` in `tests/annotate/`), `uv run mypy src` (36 files, strict),
`uv run ruff check` + `ruff format --check`. Achieved parity vs `nn_v2_example1.mat`:
fiducials **exact** (Q=23/S=73/T=195/Tend=247), `flag`/`nan_count` exact;
`signal_filt` **1.8e-15**, `sig_norm` likewise; `scores` **1.25e-6** (net emits
float32); `sum_se` **1.2e-6**.
- **Module home:** `annotate/nnet.py` — `nnet_median_annotate_v2` (top level),
  `viterbi_decode`, `extract_fiducial_points`, plus a frozen `NNetV2Annotation`
  dataclass return; re-exported from `annotate/__init__.py`.
- **Deviations from the feasibility source (`nnet_infer.py`):**
  - **Reuses sanctioned Stage-2/3 primitives** instead of the inline copies:
    `braveheart.math.curves.resamp_loc` and `braveheart.signal.resample.resample`
    (the `hz != 500` remap/resample branch; untested by this 500 Hz golden but
    load-bearing, flagged in place).
  - **ONNX session created once and cached** via a module-level `@functools.cache`
    loader keyed on the net filename (was per-call). Net path resolves through
    `data.net_path()` + `importlib.resources.as_file`; no hardcoded path.
  - **Return type is a typed dataclass** (`NNetV2Annotation`) not the feasibility
    `dict`, for mypy-strict cleanliness. Fields: the MATLAB tuple
    (`Q,S,T,Tend,flag,nan_count,sum_se`) + `scores,signal_filt,sig_norm`.
  - **T-peak search made MATLAB-faithful:** `find(signal == max(signal(S+1:Tend)))(1)`
    — first *global* sample equal to the window max, not the in-window argmax the
    feasibility port used (identical on this golden; matters for ties elsewhere).
    Flagged `# MATLAB-parity`.
  - `nan_count` follows MATLAB's incremental logic (per-flag + T-peak branch).
  - ORT's benign fixed-batch-dim shape warning silenced via
    `SessionOptions.log_severity_level = 3` (outputs unaffected).
  - `debug`/`plot_scores` path not ported (GUI-only → Stage 9); V1 not ported.

### Stage 4b — Heuristic annotator — needs `gen_goldens_stage4.m` first

- `annoMF`, `autoMFannotate`, and the wave-boundary primitives `waveStart2`,
  `waveStartPk`, `waveEnd2`, `waveEndPk`, `waveEnd`, `energyoff`, `findT`. All
  operate on plain signal arrays + params, so the Stage-3 pure-array pattern
  applies directly. Build on Stage-2 `deriv5`/`deriv2nd5` and Stage-3
  `qrs_width_est`/`medfilt1` (already ported).
- **Default Tend path is `'Energy'` → `energyoff`** (uses already-ported
  `deriv5`), which avoids the nonlinear optimizer entirely. Port and validate
  this path first.
- **`findTGauss` deferred within the substage:** it uses `fminsearch`
  (Nelder-Mead → `scipy.optimize.fmin`) and only serves the `'baseline'`/
  `'tangent'` Tend methods, not the default. Port it last (or as a 4b follow-up)
  and flag the optimizer as a `# MATLAB-parity` risk.

**Validate against:** `func_goldens_stage4.mat` heuristic vectors (annoMF
fiducials + wave primitives on the example median beats). **Done when:** the
Energy-path annotator reproduces the golden fiducials; `findTGauss` paths match
within optimizer tolerance.

**✅ Done (2026-07-04).** All gates green: `uv run pytest` (129 tests, 10 new
`@pytest.mark.golden` in `tests/annotate/test_heuristic.py`), `uv run mypy src`
(37 files, strict), `uv run ruff check` + `ruff format --check`. Parity vs
`func_goldens_stage4.mat` (example1 Kors VM, 500 Hz, default `Tendstr='Energy'`):
the end-to-end `automf_annotate` fiducials (Q/QRS/S/T/Tend over all 8 beats) and
every wave primitive + `energyoff` on the representative interior beat reproduce
the MATLAB indices **exactly** (`max|Δ| = 0`).
- **Module home:** `annotate/heuristic.py` — `automf_annotate`, `annomf`,
  `wave_start2`, `wave_start_pk`, `wave_end2`, `wave_end_pk`, `energyoff`, and a
  frozen `HeuristicAnnotation(q, qrs, s, t, tend)` return; re-exported from
  `annotate/__init__.py`.
- **New golden asset:** `port_feasibility/matlab/gen_goldens_stage4.m` →
  `reference/func_goldens_stage4.mat` (43 fields; MATLAB R2026a). Captures the
  end-to-end fiducials plus per-primitive unit goldens for one interior beat
  (mirroring `annoMF`'s window computation up to each call site). `conftest.py`
  gains a `func_goldens_stage4` fixture.
- **Deviations from the stage text:**
  - **Pure-array / 0-based signatures** (Stage-3 discipline): every function takes
    plain arrays + explicit params and returns **0-based** indices; the golden is
    1-based; tests bridge with `+1`. (Contrast `nnet.py`, which returns 1-based.)
  - **Tangent/baseline path deferred**, as planned: `findTGauss`/`findT`/
    `waveFitGauss` (needs `fminsearch`) and `waveEnd` (only reached via `findT`)
    are **not** ported; `annomf` raises `NotImplementedError` for
    `Tendstr='baseline'|'tangent'`. To land as a 4b follow-up before any code path
    selects those methods.
  - **`energyoff` ported in MATLAB 1-based window convention internally** (arrays
    indexed `arr[i-1]`), only the final result offset back to 0-based — chosen over
    a full 0-based rewrite to keep the dense index bookkeeping visibly faithful.
    Flagged `# MATLAB-parity`.
  - **NaN-aware reductions** (`nanmax`/`nanargmax`/`nanargmin`) in the wave
    primitives and `energyoff` match MATLAB `max`/`min` skipping the `deriv5`/
    `deriv2nd5` NaN edges; threshold `find`s rely on NaN comparisons being false
    (same in numpy and MATLAB).
  - **`None` sentinel, never truthiness**, for "wave boundary not found" (`_mmax`/
    `_mmin`) — a legitimate 0-based index can be `0`, so MATLAB's `~any(x)`
    empty-check maps to `is None`, not falsiness.
  - **`endspikes` snap path preserved but untested** (example1 is unpaced): kept
    with the MATLAB `endspikes(i)-1` offset and flagged `# MATLAB-parity`.

### Stage 4c — Median-beat selection + outlier/PVC

- **Median-beat construction & selection:** `medianloc`, `com_or_rpeak`,
  `median_fit` (pairwise `norm_corr`). `medianbeat` + `norm_corr` are Stage-2
  (already ported); these are thin selection wrappers.
- **Outlier handling:** `find_outliers` — clean, array-based (uses already-ported
  `mod_z_score` + `matlab_quantile`/`prctile`).
- **PVC handling — class-coupling caveat:** `pvc_stats` calls `beatsig`,
  `beatmatrix`, `norm_corr_matrix`, `rmse_matrix`, all defined inside `Beats.m`
  (**Stage 5**). Either (a) port `pvc_stats` here against a temporary pure-array
  shim of those four helpers and note the deviation, or (b) **defer `pvc_stats`
  to land alongside the `Beats` class in Stage 5**. Decide at implementation time
  based on how cleanly the shim isolates; default to (b) if the coupling proves
  deep.

**Validate against:** `func_goldens_stage4.mat` `find_outliers`/`pvc_stats`
vectors. **Done when:** median selection + `find_outliers` match the goldens;
`pvc_stats` matches here or is explicitly carried into Stage 5.

**Stage 4 done when:** all three substages are green — V2 re-annotation reproduces
golden fiducials exactly, the Energy-path heuristic annotator matches on the
example median beats, and median selection/outlier detection match their goldens
(with any `pvc_stats` deferral to Stage 5 logged).

**✅ Done (2026-07-04).** All gates green: `uv run pytest` (146 tests, 17 new
`@pytest.mark.golden` in `tests/annotate/test_median.py` + `test_outliers.py`),
`uv run mypy src` (39 files, strict), `uv run ruff check` + `ruff format --check`.
Parity vs `func_goldens_stage4c.mat` (example1 Kors VCG, 500 Hz, 8 clean sinus
beats): `com_or_rpeak` (CoV + Rpeak), `medianloc` (startb/endb/qoffb), and
`find_outliers` (6×N matrix) + `pvc_stats` (per-lead markers, N×N corr/RMSE
matrices, `max_index`, ≥2-of-3 vote) reproduce the MATLAB outputs **exactly**
(`max|Δ| = 0`); `median_fit` correlations match within 1e-9 (rounded to 3 dp).
- **Module homes:** `annotate/median.py` — `com_or_rpeak`, `medianloc`,
  `median_fit`, frozen `CorrelationTest(x, y, z)`. `annotate/outliers.py` —
  `find_outliers`, `pvc_stats`, `min_qrst_window`, frozen `PvcStats(delete_index,
  norm_corr_matrix, rmse_matrix, pvc_marker, max_index)`. Both re-exported from
  `annotate/__init__.py`.
- **`pvc_stats` ported here (PLAN option (a)), not deferred.** The exploration
  overturned the PLAN's coupling worry: in `pvc_stats.m` the names
  `beatsig`/`norm_corr_matrix`/`rmse_matrix` are **local variables, not `Beats`
  methods** — the function is pure-array (`beatmatrix` N×4 + one `ecg_lead`), its
  only extra dep the trivial `minQRSTwindow` (ported as `min_qrst_window`) plus
  the already-ported `norm_corr`. So all five 4c functions land now; only the
  `Beats` glue (`Beats.medianloc` shifts, `Beats.find_pvcs` X/Y/Z loop + ≥2/3
  vote, `Beats.find_outliers` `row4|row1` reduction) stays for Stage 5.
- **New golden asset:** `port_feasibility/matlab/gen_goldens_stage4c.m` →
  `reference/func_goldens_stage4c.mat` (45 fields; MATLAB R2026a). Reuses the 4b
  example1 heuristic beat stack; captures each function's I/O (incl. the shifted
  medianbeat stacks + single-beat-annotated `fidpts` for `median_fit`, and the
  ≥2-vote `P`). `conftest.py` gains a `func_goldens_stage4c` fixture.
- **Deviations from the stage text:**
  - **Pure-array / 0-based signatures** (Stage-3/4b discipline): index inputs and
    outputs are 0-based; the golden is 1-based; tests bridge with ±1. The binary
    outlier/PVC flag matrices and the corr/RMSE matrices are index-free.
  - **`find_outliers` drops the MATLAB `hz` arg** — it is forwarded only to
    `mod_z_score`, which ignores it. The commented-out `prctile`/`iqr`/`isoutlier`
    block in `find_outliers.m` is dead code (live path is modified-Z only), so no
    `matlab_quantile` is used here.
  - **`com_or_rpeak` off-by-one flagged `# MATLAB-parity`:** `center_of_mass`
    returns a 1-based local index, so the global 0-based R is `com − 1 + start_qrs`
    (MATLAB `com + start_qrs − 1`, all 1-based). Its CoV path inherits MATLAB's
    assumption that width-estimation keeps every beat (true on this golden;
    misaligns if beats are dropped).
  - **`median_fit` MATLAB-parity:** only the upper triangle (incl. diagonal) is
    summed; `(sum − N)` drops the N unit self-correlations; final `round(x, 3)` via
    `matlab_round(x*1000)/1000` (round-half-away-from-zero).
  - **Untested branches (flagged `# MATLAB-parity`, per the approved plan):**
    example1 is clean sinus, so `pvc_stats`' bigeminy QRS/QT width-tiebreak branch,
    `median_fit`'s NaN early-return, and `find_outliers`' NaN-fiducial column path
    are not exercised by the golden (no ectopy / no NaN fiducials on this example).

---

## Stage 5 — Core data classes (the OOP spine)

**Goal:** the value classes that the pipeline and GUI both drive. Compute methods
only — file-loading constructors come in Stage 7.

- **`Annoparams`** — dataclass of ~55 params loaded from `Annoparams.csv`
  (defaults: Kors transform, `median_reanno_method='NNetV2'`, etc.), plus the
  sample-conversion helpers (`QRsamp`, `RSsamp`, `STstartsamp`, `STendsamp`,
  `MF_width_samp`, `shiftq_samp`, …). `.to_file`/`.from_file` for `.anno` sidecars.
- **`ECG12`** — 12-lead container; derived-lead identities (`III=II-I`, etc.);
  `filter()` → Stage-3 `ecgfilter`; `medianbeat()`; `split`/`lead`/`sample_time`.
- **`VCG`** — Kors/Dower transform via Stage-2 `ecgtransform`; `VM=√(X²+Y²+Z²)`;
  `peaks()` → Stage-3 `findpeaksecg`; `baseline_shift` (nested `shift_onelead`
  via `sgolay`); `remove_pacer_spikes`; `medianbeat`; crop/stretch/mask helpers.
- **`Beats`** — annotation container; constructor dispatches to Stage-4
  heuristic or NNetV2 annotator; `medianloc`, `find_pvcs`, `find_outliers`,
  `fixTend`, add/delete/shift, `beatmatrix`.

**Validate against:** construct `VCG` from `ECG12` on example ECGs; compare X/Y/Z/VM
and detected peaks to the pipeline goldens' intermediate arrays.
**Done when:** the raw ECG → VCG → peaks → Beats spine runs headless on example
data and matches golden intermediates.

**✅ Done (2026-07-04).** All gates green: `uv run pytest` (192 tests, 46 new in
`tests/core/`), `uv run mypy src` (43 files, strict), `uv run ruff check` +
`ruff format --check`. The four value classes land in `core/` (`annoparams.py`,
`ecg12.py`, `vcg.py`, `beats.py`), re-exported from `core/__init__.py`, all with
**value semantics** (transforming methods return new instances). Parity vs a fresh
`func_goldens_stage5.mat` (MATLAB R2026a classes driven end-to-end on example1):
- **Annoparams:** all 10 `*_samp` helpers **exact** (incl. negative `shiftq_samp`,
  the RR-in-samples `st_end_samp` with its round-half-away `.5` tie), `from_csv`
  loads defaults, `.anno` round-trips.
- **ECG12:** derived limb leads (III/avR/avF/avL) **exact (0)**; `filter` all 12
  leads **1.9e-13** + `highpass_lvl_min` exact; `medianbeat` **2.2e-16**.
- **VCG:** Kors X/Y/Z/VM **2.2e-16**; `peaks` **exact**; `baseline_shift`
  (sgolay `shift_onelead`) **2.2e-16**; `ecg` inverse (`pinv`) **1.3e-15**;
  `stretch_x` (not-a-knot spline) **2.1e-13**; `medianbeat` med/beatsig
  **2.2e-16**; `remove_pacer_spikes` (NaN-blank + `fillmissing` linear) X/Y/Z/VM
  **≤2.2e-16**, endspikes exact.
- **Beats:** multi-beat heuristic `annotate` (Q/QRS/S/T/Tend), `beatmatrix`,
  `medianloc` (startb/endb/qonb/qoffb/toffb), `find_outliers` (`row(Q)|row(RT)`),
  `find_pvcs` (2-of-3 vote), `fixTend`, and the single-beat **NNetV2** median
  re-annotation (Q/S/T/Tend) all reproduce the golden indices **exactly**.
- **Integration spine** (`test_spine.py`): raw ECG → `VCG.from_ecg` → `peaks` →
  `Beats.annotate` → `medianloc` → median `VCG`/`ECG12` → NNetV2 reproduces the
  golden intermediates headless.
- **New golden asset:** `port_feasibility/matlab/gen_goldens_stage5.m` →
  `reference/func_goldens_stage5.mat` (57 fields, R2026a); `conftest.py` gains a
  `func_goldens_stage5` fixture + a `tests/core/conftest.py` building the spine once.
- **Deviations from the stage text:**
  - **0-based internal indexing** (Stage-3/4 discipline): all fiducials stored
    0-based; the 1-based `nnet_median_annotate_v2` output is converted on ingest
    (−1); `medianloc`'s 0-based `startb`/`endb` are lifted to
    `math.medianbeat`'s 1-based convention inside `VCG`/`ECG12.medianbeat` (+1).
    Tests bridge with `±1`. Flagged at each seam.
  - **`VM` recompute sentinel:** an empty `VM` field means "recompute from
    X/Y/Z" (every constructor path); `remove_pacer_spikes`/`mask`/`crop` pass an
    explicit `VM` so MATLAB's independent gap-fill of VM (≠ `sqrt(X²+Y²+Z²)`) is
    preserved. Flagged `# MATLAB-parity`.
  - **`fillmissing('linear')`** ported as `scipy.interp1d(..., fill_value=
    'extrapolate')` (MATLAB's default `EndValues='extrap'` for the linear method).
  - **Value semantics via frozen dataclasses** + `dataclasses.replace`; leads
    stored name-keyed so the three conflicting Stage-3 lead orderings resolve by
    key, never position.
  - **`ECG12.filter` naming inversion** carried through: `aps.lowpass` drives the
    HF-denoise pass, `aps.highpass` the LF baseline-wander pass (per `ecgfilter`).
  - **`septum` and the V1 net not ported** (`median_reanno_method='NNet'` raises
    `NotImplementedError`, consistent with Stage 4a); the MUSE-XML `VCG`/`ECG12`
    file constructors and `ECG12.write` are deferred to Stage 7.
  - **`sgolay`/`pinv`/`matlab_round`** quirks + the 0↔1-based seams carry
    docstrings + `# MATLAB-parity` markers.

---

## Stage 6 — GEH & morphology calculation modules + Quality

**Goal:** the clinical metric outputs (85 GEH + 215 lead-morph + 42 VCG-morph),
plus beat stats, quality, and reference ranges.

This stage is the **largest in the plan** — ~3,575 lines of MATLAB across 20
new functions (four Stage-2 leaf utilities — `dihedral`, `loop_rotation_dir`,
`mean_vector_leadmorph`, `ecg_axis` — are already ported), roughly **double**
Stage 4. Following the Stage-4 precedent it is built in **four independently
golden-gated substages** rather than one session. Keep the established
discipline: pure-array where practical, `VCG`/`Beats`/`ECG12` inputs from the
Stage-5 classes, per-function golden tests at a documented `max|Δ|`, and the
try/catch→NaN resilience preserved.

**Golden oracle — mixed availability (read before starting):**
- The **three metric modules** already have goldens for all 4 examples in
  `pipeline_example{1..4}.mat` (85 `geh` + 215 `lead_morph` + 42 `vcg_morph`
  fields), and those files also carry the required inputs (`median_X/Y/Z/VM`,
  `fid_Q/QRS/S/T/Tend`). So **6a/6b/6c need no new MATLAB capture** — feed the
  golden median beats + fiducials in and diff the metric structs.
- `Beat_Stats`, `HRV_Calc`, `Quality`/`Qualparams` (incl. the logistic-regression
  good-quality probability), and `NormalVals`/`AbnormalVals`/`normal_ranges` are
  **not** in any existing golden. **6d requires a new
  `gen_goldens_stage6.m` → `reference/func_goldens_stage6.mat` capture**,
  authored **while the MATLAB trial license lasts** (live deadline — see memory),
  with a `func_goldens_stage6` fixture added to `conftest.py`. Author this
  capture early (it is independent of the port code) so 6d is unblocked.

Populates `metrics/`.

### Stage 6a — GEH + VCG_Calc — existing golden, lowest risk, do first

- `GEH_calculations` (SAI QRST via `saiqrst`, area/peak vectors via
  `mean_vector`/`max_vector`/`shift_xyz`, spatial angles, speeds via
  `min_max_locs`, VTIs via `vm_integral`), `VCG_Calc` (wraps GEH +
  `curve_length` loop lengths + `baseline_voltage` + `tpeak_loc`). All Stage-2
  leaf-math deps are already ported.

**Validate against:** `pipeline_example{1..4}.mat` `.geh` (85 metrics).
**Done when:** GEH reproduces the pipeline goldens for all 4 example ECGs.

**✅ Done (2026-07-04).** All gates green: `uv run pytest` (197 tests, 5 new
`@pytest.mark.golden` in `tests/metrics/test_geh.py`), `uv run mypy src` (45
files, strict), `uv run ruff check` + `ruff format --check`. The two modules land
in `metrics/` (`geh.py` = `geh_calculations` + `GEHResult`; `vcg_calc.py` =
`VCGCalc` + `tpeak_loc`), re-exported from `metrics/__init__.py`. Parity vs
`pipeline_example{1..4}.mat` `.geh`: **all 85 metrics × 4 examples reproduce the
MATLAB values with worst-case `max|Δ| = 2.8e-14`** (achieved at `sai_qrst`; test
gate 1e-11).
- **`VCGCalc.from_beat(vcg, medianbeat, aps)`** mirrors the `VCG_Calc`
  constructor: NaN-guard → `allnan()`, `crop(Q,Tend)`, `qend = S-Q+1`, delegates
  to `geh_calculations`, adds loop lengths (`curve_length`), QRST ratios,
  `baseline_voltage`, `tpeak_loc`, and the QRS/QT intervals. `labels()`/`values()`
  expose the 85-field order (= golden field order). Reuses the Stage-2 leaves
  (`saiqrst`/`mean_vector`/`max_vector`/`shift_xyz`/`min_max_locs`/`vm_integral`/
  `curve_length`) and Stage-3 `baseline_voltage` unchanged.
- **`min_max_locs` made NaN-aware** (Stage-2 `math/vectors.py`): switched
  `argmax`/`argmin` → `nanargmax`/`nanargmin` so GEH's `speed_3d[0]=NaN` (included
  in the `B=0` QRS/QRST windows) is skipped, matching MATLAB `max`/`min`. The
  Stage-2 golden zeroes NaN before calling, so it stays exact; flagged in place.
- **Deviations from the stage text:**
  - **Pure-array `geh_calculations` (1-based `qend`)** + a thin class wrapper,
    per the Stage-5 seam discipline: `Beats` fiducials are 0-based; the golden
    `fid_*` 1-based. `VCG.crop`/`Beats.qend` are base-consistent, so only
    `tpeak_loc` needs an explicit `+1` lift (its `(S-1)` JT term is base-sensitive
    and mixes absolute S with a Q-relative interval — flagged `# MATLAB-parity`).
  - **`tpeak_loc` ported here** (not a Stage-2 leaf; forces `sample_time=1`,
    outputs in samples, VCGCalc converts to ms via `*(1000/hz)`).
  - **GEH returns 73 scalars**, not the "72" the signature comment suggests
    (recount of `GEH_calculations.m:24-34`); `VCGCalc` adds 12 → 85.
  - Spatial angles computed inline via one `_angle_between(u,v)` =
    `degrees(atan2(|u×v|, u·v))` helper — MATLAB's `atan2d(...)` and
    `rad2deg(atan2(...))` forms are numerically identical.
  - The median VM is passed explicitly (not recomputed): the golden `median_VM`
    is a per-lead median, ≠ `sqrt(X²+Y²+Z²)`.
  - `septum`/`initial forces` (commented out upstream) and `cells()` (GUI-only)
    not ported.

### Stage 6b — VCG-loop morphology — existing golden, highest algorithmic risk

- `VCG_Morphology`, `tcrt` (+ `svd_8lead`, `tcrt_width_est`), `svd_twave`
  (TMD/TWR), `plane_svd` (planarity; loop area/perimeter via **shapely**
  replacing MATLAB `polyshape`). `dihedral`/`loop_rotation_dir` overlays are
  Stage-2 (already ported). Watch the SVD sign conventions (reuse `svd_canon`)
  and the shapely-vs-`polyshape` area/perimeter parity.

**Validate against:** `pipeline_example{1..4}.mat` `.vcg_morph` (42 metrics).
**Done when:** VCG-morphology reproduces the pipeline goldens for all 4 ECGs.

**✅ Done (2026-07-05).** All gates green: `uv run pytest` (202 tests, 5 new
`@pytest.mark.golden` in `tests/metrics/test_vcg_morphology.py`), `uv run mypy src`
(46 files, strict), `uv run ruff check` + `ruff format --check`. The module lands
in `metrics/vcg_morphology.py` (`plane_svd` + `PlaneSVDResult`, `svd_twave`,
`svd_8lead`, `tcrt_width_est`, `tcrt`, and the `VCGMorphology` dataclass), re-exported
from `metrics/__init__.py`. Parity vs the new `func_goldens_stage6b.mat`: **all 42
metrics × 4 examples reproduce the MATLAB values with worst-case `max|Δ| = 5.7e-14`**
(the four `*_loop_dir` string fields match exactly), test gate 1e-9.
- **NEW GOLDEN CAPTURE REQUIRED (PLAN correction).** The claim that 6a/6b/6c need no
  new capture was **wrong for 6b**: `tcrt`/`svd_8lead` and `svd_twave` SVD the median
  **8-lead ECG** (I, II, V1–V6), which `pipeline_example*.mat` does not store (only
  median VCG X/Y/Z/VM — the 8 leads can't be recovered from a 3-component VCG). New
  `port_feasibility/matlab/gen_goldens_stage6b.m` → `reference/func_goldens_stage6b.mat`
  (R2026a; a 1×4 struct array of median 8 leads + median VCG + fiducials + the
  42-field `vcg_morph`). It mirrors `gen_goldens.m` PART A (`batch_calc` →
  `batchout.{median_12L, medianvcg1, medianbeat}` → `VCG_Morphology`) and asserts the
  fresh `vcg_morph` matches `pipeline_example{i}.vcg_morph` (**max|Δ| = 0**, all 4).
  `conftest.py` gains a `func_goldens_stage6b` fixture. (6c will hit the same wall —
  `Lead_Morphology` also needs the median 12-lead ECG; capture the same way.)
- **`fidpts(4) = Tend, not the T peak.**  `beatmatrix()` = `[Q QRS S Tend]` (4 cols);
  the T loop / `svd_twave` window and `tcrt`'s Toff all use **Tend**. `beats.T` (T peak)
  is unused by `VCG_Morphology`. (Caught in dev: using T peak mismatched only the
  T-loop plane fields while QRS/TCRT stayed exact.)
- **Deviations from the stage text:**
  - **`polyshape` → shapely `make_valid`** for loop area/perimeter (self-intersection
    repair); on these clean-sinus loops the loops are simple so it equals the shoelace
    area (cross-checked: `qrsloop_area` == `best_qrs_signed_area` to ~1e-15). Flagged.
  - **`plane_svd` uses raw `np.linalg.svd` + explicit sign/handedness rules** (`V[2,2]>0`
    flip, `V[0,0]<0` flip, `V[:,1]=cross(V[:,2],V[:,0])`), **not `svd_canon`** — PLAN's
    "reuse `svd_canon`" hint doesn't apply (the conventions differ). `svd_8lead`/
    `svd_twave` use the raw `V` with no sign fix; the column-sign arbitrariness cancels
    in the TCRT cosines and in the TMD/TWR magnitudes.
  - **`tcrt`/`svd_8lead`/`tcrt_width_est` kept in 1-based internally** (0-based fiducials
    lifted at the boundary), preserving the load-bearing off-by-one rebasing
    (`timeRs -= qon` with no `+1`) + the 80 ms T-peak offset + hardcoded `cutpt=0.7`.
    Flagged `# MATLAB-parity`.
  - **`VCGMorphology.from_beats(ecg, vcg, beats)`** (no `aps` — the MATLAB constructor
    takes none); `allnan()` sets every field (incl. the two normal vectors + four dir
    strings) to NaN (`# type: ignore[arg-type]`), mirroring MATLAB. No `values()`
    (MATLAB's is commented out); the port keeps `labels()`/`allnan()`/`from_beats()`.
  - **Untested branches** (clean-sinus examples): `plane_svd`'s `roundness` NaN guard
    and `svd_8lead`'s multi-match `Emax_loc` tiebreak — flagged `# MATLAB-parity`.

### Stage 6c — Lead morphology — existing golden, largest single cluster

- `Lead_Morphology` (565 lines), `rs_values`, `twave_values`. Uses the
  already-ported `mean_vector_leadmorph`/`ecg_axis`.

**Validate against:** `pipeline_example{1..4}.mat` `.lead_morph` (215 metrics).
**Done when:** lead-morphology reproduces the pipeline goldens for all 4 ECGs.

**✅ Done (2026-07-05).** All gates green: `uv run pytest` (210 tests, 8 new
`@pytest.mark.golden`: 5 in `tests/metrics/test_lead_morphology.py` + parametrized,
3 in `tests/signal/test_peaks.py`), `uv run mypy src` (47 files, strict),
`uv run ruff check` + `ruff format --check`. The module lands in
`metrics/lead_morphology.py` (`rs_values`, `twave_values`, and the
`LeadMorphology` dataclass), re-exported from `metrics/__init__.py`. Parity vs the
new `func_goldens_stage6c.mat`: **all 215 metrics × 4 examples reproduce the MATLAB
values with worst-case `max|Δ| = 2.8e-14`** (at the trapz area fields; test gate
1e-9).
- **NEW GOLDEN CAPTURE REQUIRED (as the 6b note predicted).** `Lead_Morphology`
  reads all 12 named median leads (I,II,III,avF,avL,avR,V1–V6); the median limb
  leads are per-lead medians and can't be reconstructed from I+II, and
  `pipeline_example*.mat` stores only the median VCG. New
  `port_feasibility/matlab/gen_goldens_stage6c.m` →
  `reference/func_goldens_stage6c.mat` (R2026a; a 1×4 struct array of all 12 median
  leads + median VCG + `endspikes` + fiducials + the 215-field `lead_morph`). It
  mirrors `gen_goldens.m` PART A (`batch_calc` → `Lead_Morphology(m12, mvcg, mbeat,
  ap)` — note the 4th `ap` arg) and asserts the fresh `lead_morph` matches
  `pipeline_example{i}.lead_morph` (**max|Δ| = 0**, all 4). Also captures a direct
  `findpeaks` width/prominence unit golden. `conftest.py` gains a
  `func_goldens_stage6c` fixture.
- **`findpeaks` extended with prominence + half-prominence width** (`signal/peaks.py`)
  — `twave_values` needs `[~,locs,w,p]`, which the Stage-2 port did not compute. Added
  MATLAB-faithful topographic prominence (`getPeakBase`, per-peak scan = the stack
  machine on tie-free float data) + `WidthReference='halfprom'` width
  (`getHalfMaxBounds`, linear-interpolated crossings clamped at the prominence-base
  saddles) + a `MinPeakProminence` filter applied **before** the `MinPeakDistance`
  prune (MATLAB's pipeline order). New `min_peak_prominence`/`return_width_prominence`
  params (default off → existing `(pks, locs)` callers + 38 signal goldens untouched;
  typed via `@overload`). Validated **bit-exact** (locs/w/p `max|Δ| = 0`) vs the direct
  findpeaks golden on the J-shifted median II/VM signals.
- **Deviations from the stage text:**
  - **`labels()` faithful to MATLAB = 210, not 215.** `length()`/the stored dataclass
    is 215 properties; `labels()` drops the 5 meaningless VM fields (`VM_s_wave`,
    `VM_s_wave_loc`, `VM_rs_wave`, `VM_rs_ratio`, `VM_sr_ratio` — VM is a magnitude, no
    S wave) for CSV export. The golden test diffs all **215** stored fields; a separate
    test pins `labels()` to the 210. (Contrast VCGMorphology, where `labels()` = all
    fields.)
  - **1-based-faithful internals** (Stage-4b/6b discipline): `rs_values`/`twave_values`
    index in MATLAB's 1-based convention (windows `arr[q-1:s]`, `signal(spt)` etc.);
    `from_beat` lifts 0-based `beatmatrix()` to 1-based (`+1`) at the boundary.
    `rs_values` returns `*_loc` in ms; `twave_values` returns a 1-based absolute sample
    the constructor converts to ms.
  - **Two T-loc→ms conversion quirks preserved** (flagged `# MATLAB-parity`): the 12L
    loop rounds the whole product `round((1000/freq)*(loc-Qon))` **outside** the
    try/catch (:388); the VCG loop binds `round` to `1000/freq` only,
    `round(1000/freq)*(loc-Qon)`, **inside** the try (:442).
  - **Three separate try/except→NaN groups** per 12L lead (rs, twave, area), two per VCG
    lead (rs, twave) — mirroring MATLAB's per-call granularity; `qrst_area =
    qrs_area + t_area`.
  - **`endspike` seam:** `rs_values` NaN-blanks `signal[:endspike]` from `vcg.endspikes`
    (MATLAB 1-based leading-sample count). Example 4 is paced (`endspikes=26`) and
    exercises it — the reason its avR S-wave is the 2nd-negative trough, not the global
    min; examples 1–3 are unpaced (`None`). The base convention of the real Stage-5
    `VCG.endspikes` must be confirmed to match when `batch_calc` wires this in (Stage 8).
  - **Reuses** the already-ported `mean_vector_leadmorph` (1-based `fidpts`,
    `t=fidpts[3]=Tend`) and `ecg_axis` unchanged. The dead SAI/SVG per-beat block
    (`Lead_Morphology.m:472-499`, writes no property) and the `twave_values` `debug`
    figure block are not ported.
  - **Untested branches** (flagged): `rs_values`' `jpt60` out-of-range → try/except→NaN
    path, and `twave_values`' discordant width/amplitude → prominence tiebreak and
    both-empty NaN returns are not hit by these clean example beats.

### Stage 6d — Beat stats + Quality + reference ranges — needs new golden

- **Stats:** `Beat_Stats` (+ `HRV_Calc`).
- **Quality:** `Quality` (+ `Qualparams`, incl. the logistic-regression
  good-quality probability).
- **Reference ranges:** `NormalVals`/`AbnormalVals`/`normal_ranges`
  (lower priority within the substage).
- **`module_output`** — the try/catch dispatcher building the three metric
  modules with `.allnan()` fallbacks; lands here to tie the substages together.

**Golden prerequisite:** author `gen_goldens_stage6.m` →
`func_goldens_stage6.mat` first (trial deadline) + `conftest.py` fixture.
**Validate against:** `func_goldens_stage6.mat` stats/quality/reference-range
vectors. **Done when:** `Beat_Stats`, `HRV_Calc`, `Quality`, and the reference
ranges match their goldens, and `module_output` assembles the three modules
with NaN fallbacks.

**Stage 6 done when:** all four substages are green — GEH, VCG-morphology, and
lead-morphology reproduce `pipeline_example{1..4}.mat` within tolerance, and
beat stats / quality / reference ranges match the new `func_goldens_stage6.mat`.

**✅ Done (2026-07-05) — Stage 6 complete.** All gates green: `uv run pytest`
(229 tests, 19 new `@pytest.mark.golden` in `tests/metrics/test_beat_stats.py`,
`test_quality.py`, `test_normal_vals.py`, `test_module_output.py`), `uv run mypy
src` (53 files, strict), `uv run ruff check` + `ruff format --check`. Parity vs
the new `func_goldens_stage6d.mat`:
- **Beat_Stats + HRV_Calc:** all 22 fields × 4 examples **max|Δ| = 0 (bit-exact)**,
  including the removed-beat `RR_n` path (examples 2/3/4 drop 3/2/1 beats via
  `QRS_rem_*`).
- **Quality:** all 18 flag/value fields × 4 examples **max|Δ| = 0 (bit-exact)**,
  including the logistic-regression `prob_value` (0.99987… on example1) and
  `sum_se`.
- **Reference ranges:** `normal_ranges` low/high/est **2.8e-14**; `NormalVals`
  population + custom **≤2.8e-14**; `AbnormalVals` classification **exact**.
- **Module homes:** `metrics/beat_stats.py` (`BeatStats`, `HRVCalc`),
  `metrics/quality.py` (`Quality`), `metrics/qualparams.py` (`Qualparams`,
  `QUALITY_ONLY_FIELDS`), `metrics/normal_vals.py` (`normal_ranges`,
  `NormalRanges`, `NormalVals`, `AbnormalVals` + private
  `_normal_ranges_data.py`), `metrics/module_output.py` (`module_output`,
  `ModuleFlags`); all re-exported from `metrics/__init__.py`.
- **New golden asset:** `port_feasibility/matlab/gen_goldens_stage6d.m` →
  `reference/func_goldens_stage6d.mat` (R2026a; 1×4 `data` struct array +
  scalar `refdata`). Mirrors the 6b/6c skeleton: `batch_calc` already builds
  `batchout.beat_stats`/`batchout.quality` (batch_calc.m:300/341), so it stores
  both result structs plus every reconstruction input (the `beats_final` rhythm
  incl. `QRS_rem_*` lists, median VCG, raw 12L ECG, median-beat fiducials + NNet
  fields, and the `hr_orig`/`NQRS_orig`/`noise`/`correlation_test` scalars). The
  GUI-only reference ranges land in `refdata`. `conftest.py` gains a
  `func_goldens_stage6d` fixture.
- **Deviations from the stage text:**
  - **`normal_ranges` constants extracted programmatically**, not hand-typed: a
    one-off parser reads the eight 9×9 covariance matrices + beta/RMSE/quantile
    coefficients out of `normal_ranges.m` into `metrics/_normal_ranges_data.py`
    (spot-checked against source; the golden then validates end-to-end). Flagged
    `# MATLAB-parity` with a "regenerate, don't hand-edit" note.
  - **`Qualparams` default `qt=(250,700)`** matches the MATLAB in-code default
    (what `Qualparams()` uses non-deployed, and what the golden ran with), NOT
    the shipped `data/Qualparams.csv` (`qt=200,700`). `from_csv` gives the CSV
    values; both paths tested separately. Flagged `# MATLAB-parity`.
  - **`Beat_Stats`/`HRV_Calc` emit vector fields** (RR/RR_n/RR_pct/RR_sd…),
    breaking the scalar-per-field `values()` contract of the other containers —
    the golden test compares per-field over arrays; empty-vs-NaN preserved (the
    `≤1`-RR-interval case stays empty, not NaN).
  - **`Quality` uses `zero()` not `allnan()`** (MATLAB `Quality.zero`); flag
    polarity is 1=suspicious; `vector()` order ≠ property order (flagged); the
    "magic 5" assert reads against `QUALITY_ONLY_FIELDS`; `t_mag` window
    `VM[S+1:Tend]` and the hardcoded logistic coefficients flagged.
  - **`NormalVals.from_demographics` arg order is `(age, male, white, bmi, hr)`**
    (white 3rd, bmi 4th) and calls `normal_ranges(age, male, bmi, hr, white)`
    (reordered) — both flagged. `NormalVals()` no-arg → empty object; 5 empty
    args → population means (matches MATLAB's nargin split).
  - **`missing_leads`'s vestigial `maxBPM`/`pkthresh` args dropped** — the MATLAB
    body ignores them (variance-only); its `leads` param widened to `Mapping` so
    `ECG12.leads` (a `dict[str, ndarray]`) type-checks.
  - **`module_output` catches `Exception`** per module → the class `allnan()`
    fallback (`ModuleFlags` dataclass replaces the MATLAB `flags` struct);
    `VCGMorphology.from_beats` takes no `aps`.
  - **Untested branches** (clean-sinus / good-quality examples, flagged): the
    `Quality` NaN-fiducial early-out and every out-of-range flag (all 4 examples
    score 0 flags); `iqr`'s NaN handling; `HRV_Calc`'s `≤1`-RR empty-return path.
    The `module_output` NaN-fiducial → `allnan` fallback IS covered by a test.

---

## Stage 7 — IO loaders (first pass) + format registry

**Goal:** get real files into `ECG12`. **Scope (confirmed): simple loaders + EDF
+ GE MUSE XML.** Populates `io/`.

**Substaged (2026-07-05) into 7a/7b along the validation-asset fault line.** The
loader *code* is light (each loader 40–190 lines of mostly straightforward
parsing), but the binding cost is **validation fixtures, not code**: only MUSE
XML has both real example files *and* an existing golden (`func_goldens_stage3.mat`
already carries the MATLAB-decoded `raw_leads`, 12×5000, for `example1.xml`). The
other six in-scope formats have **no sample file in the repo and no golden raw
leads**, so each needs a fabricated/round-tripped fixture or a fresh small MATLAB
capture — that per-format fixture work (and the format quirks it exercises) is
what makes one monolithic session infeasible. Splitting by validation-asset
availability also happens to be priority order: MUSE first (unlocks everything),
the fixture-hungry formats second.

Keep the established discipline: one clean loader return contract (`hz, units,
and the 8 measured leads` → limb-lead reconstruction via the existing
`ECG12.from_leads`), 0-based internal indexing, per-loader golden/fixture test,
the try/except resilience preserved.

**Sample-file sourcing (applies to every format ported).** For each in-scope
format, **download one small, freely/openly-licensed real sample ECG from the
internet** and commit it as a test fixture — real files beat fabricated ones
(they exercise the actual header/encoding/lead-name quirks a hand-built fixture
would miss). Store them under `tests/io/samples/<format>/` with a
`tests/io/samples/PROVENANCE.md` recording, per file: source URL, dataset/record
name, license (must permit redistribution — prefer CC0 / ODC / PhysioNet-open;
skip anything requiring a DUA or that forbids redistribution and fall back to a
fabricated fixture, noted as such), and any known truth values. Keep each file
**small** (trim to a few beats / a single record if the source is large).
Candidate sources: **PhysioNet** (WFDB/EDF/CSV — e.g. PTB-XL, LUDB, BIDMC),
EDFbrowser/pyedflib example EDFs, and vendor/format-spec sample files. MUSE XML
already has the four `Example ECGs/`, so no download is needed for 7a's MUSE path. **Out of scope for both substages (deferred):**
WFDB, DICOM, Philips/other vendor XML, ISHNE, SCP-ECG/BioSig, MFER, proprietary
binaries; the XML **demographics/metadata** extraction (`read_xml_metadata` 384 +
`xml_demographics` 447 lines) — the waveform loaders don't need it, so it folds
into Stage 8 (batch demographic CSV columns) / Stage 9 (GUI display) when those
columns are actually surfaced; `ECG12.write` writers (Stage-5 deferral stands —
land them only if/when a round-trip fixture or Stage-8 output needs them). Leave a
documented extension point + the full `ecg_formats.csv` stub table so the deferred
formats can be added later.

### Stage 7a — Format registry + MUSE XML + native/text loaders (the validation-unlocking set)

**This is the linchpin substage: it makes full-pipeline golden testing from real
files possible for Stages 8 & 11.** Without it, Stage 8's "diff the metrics CSV
against `pipeline_example{1..4}.mat`" integration milestone has no way to get the
raw `Example ECGs/` into the pipeline (all four are MUSE XML).

- **Format registry / dispatch:** port `read_format_csv` (→ the `ecg_formats.csv`
  format table) and the `ECG12(filename, format)` constructor path as an
  `ECG12.from_file(filename, format)` classmethod that dispatches to the loaders,
  reconstructs limb leads via `from_leads`, and reproduces MATLAB's
  "`<format> seems to be incorrect — could not find ECG data`" empties check
  (`ECG12.m:203-209`) + the row→column normalization.
- **`load_musexml`** (`load_musexml.m`): select the `WaveformType` (`Rhythm`
  default, `Median` optional); per `LeadData` decode base64 → little-endian
  `int16`, add `FirstSampleBaseline`, apply `LeadAmplitudeUnitsPerBit` gain,
  assert `MICROVOLTS`/`SampleExponent==0`/`LeadSampleSize==2`, scale `/1000` to mV;
  keep the 8 measured leads (I, II, V1–V6). Python: `xml.etree.ElementTree` +
  `base64` + numpy — no Java/`xmlread` dependency. The `Rhythm` (raw) path is the
  one the default pipeline uses.
- **`load_braveheart_mat`** (scipy) and **`load_unformatted`** (`numpy.loadtxt`) —
  the two trivial, no-extra-dependency loaders sharing the simple contract; land
  them here to keep 7b's dependency surface (pandas/pyedflib) isolated.

**Validate against:** `func_goldens_stage3.mat::raw_leads` — load `example1.xml`
in pure Python and diff the decoded + reconstructed 12 leads (**zero new MATLAB
capture**; target `max|Δ| = 0`, integer-decoded). Then load all four example
XMLs end-to-end through the Stage-5 raw→VCG→peaks spine and confirm the
intermediates match the existing goldens. For `braveheart_mat`/`unformatted`,
round-trip a small fixture built from a golden lead set (or a tiny fresh capture).
**Done when:** MUSE `example1.xml` reproduces `raw_leads` exactly and the four
examples feed cleanly into Stage-5/6; the two text/mat loaders round-trip.

**✅ Done (2026-07-05).** All gates green: `uv run pytest` (302 tests, 13 new in
`tests/io/`), `uv run mypy src` (58 files, strict), `uv run ruff check` +
`ruff format --check`. Parity:
- **MUSE `example1.xml`** decodes **bit-exactly** (`max|Δ| = 0`) to
  `func_goldens_stage3.mat::raw_leads` across all 12 reconstructed leads — **zero new
  MATLAB capture**. All four `original/Example ECGs/example{1..4}.xml` load into a
  well-formed 500 Hz / 5000-sample `ECG12`; the `median` waveform (600 samples) is
  selectable and distinct from `rhythm`.
- **`braveheart_mat` / `unformatted`** round-trip fixtures built from the golden lead
  set at `max|Δ| = 0`.
- **Module homes:** `io/registry.py` (`FormatSpec`, `REGISTRY`, `load`), `io/loaders/`
  (`musexml.py`, `braveheart_mat.py`, `unformatted.py`); `ECG12.from_file` added.
  Tests in `tests/io/` + `tests/io/samples/PROVENANCE.md`.
- **Deviations from the stage text:**
  - **Format metadata is hardcoded per-loader** (each module's `FORMAT_ID`/
    `EXTENSIONS`/`DEFAULT_HZ` constants), assembled into `FormatSpec`s by the registry
    — no runtime CSV parse (user decision; `read_format_csv` has no golden, principle
    #2). `data/ecg_formats.csv` stays on disk as the full 27-format catalog for the
    Stage-9 GUI + deferred-format stub. New loaders register by appending to
    `registry._LOADERS`.
  - **`ECG12.from_file(filename, format=None)`** — `format` is **optional with
    extension autodetect** (user decision), unambiguous among the 3 implemented
    loaders (`.xml→muse_xml`, `.txt→unformatted`, `.mat→braveheart_mat`); explicit
    `format` always wins. Delegates to `io.registry.load` via a **lazy import** (avoids
    the `core`↔`io` cycle, mirroring `vcg.py`). The MATLAB "could not find ECG data"
    empties check (`ECG12.m:203-209`) lives in `load`; row→column normalization is
    already handled by `ECG12.__post_init__`.
  - **MUSE loader reuses `ECG12.from_leads`** for the 8-lead→12-lead limb
    reconstruction; the int16/baseline/gain/÷1000 decode chain is flagged
    `# MATLAB-parity`. `xml.etree.ElementTree` + `base64` (no Java/`xmlread`);
    `np.frombuffer(raw, '<i2')` for the little-endian decode.
  - **Assertions ported as `ValueError`s** (not `assert`, which `-O` strips), preserving
    the MATLAB message intent (MICROVOLTS / SampleExponent==0 / LeadSampleSize==2 /
    frequency-mismatch).
  - **MUSE examples referenced in place** from `original/Example ECGs/` (not copied to
    `tests/io/samples/`), parallel to how goldens are referenced from
    `port_feasibility/reference/`; recorded in `PROVENANCE.md`. `braveheart_mat`/
    `unformatted` use fabricated round-trip fixtures (no redistributable real sample).
  - **Deferred (unchanged):** XML demographics/metadata, `ECG12.write`, and the 7b
    tabular/EDF loaders + the other 24 catalog formats (documented stub in `registry`).
- **Stage-7 status row → 🟨** (7b, the fixture-hungry tabular/EDF loaders, remains).

### Stage 7b — Tabular + EDF loaders (fixture-hungry, lower priority)

Grouped because they share the "no real example file in the repo" validation
problem and a heavier dependency surface (pandas, pyedflib). No example ECG uses
these, so they are not on the Stage-8 critical path.

- **`load_generic_csv`** + **`read_generic_csv_params`** (`generic_csv_params.csv`:
  orientation, `row_start`, `col_start`, `lead_order`, units-per-mV) — pandas.
- **`load_physionet_csv`** (pandas; PhysioNet header/units handling).
- **`load_ecg`** (`load_ecg.m`: BIDMC `bidmc_format` + `rdsamp_format` columns,
  units-per-mV scaling).
- **`load_edf`** via **pyedflib** (lead-name mapping to the 12-lead set,
  per-signal sampling-rate/units handling).

**Validate against:** a **downloaded real public sample per format** (see the
sample-file sourcing note above) — PhysioNet is the natural source here
(`physionet_csv`, `rdsamp`/`load_ecg`, EDF all originate there). Confirm the
loaded leads are sane (units, lead count, sampling rate) and, where a MATLAB
reference or published truth value exists, diff the downstream metrics. Fall back
to a fabricated/round-tripped fixture (or a small fresh MATLAB capture) only for a
format whose real samples are unavailable/redistribution-restricted or too
intricate to trust without a reference (EDF lead-name mapping, generic_csv
orientation matrix) — note the fallback in `PROVENANCE.md`.
**Done when:** each in-scope tabular/EDF format loads into `ECG12` and reproduces
its fixture's leads (and, where a MATLAB reference exists, the downstream metrics).

**✅ Done (2026-07-05).** All gates green: `uv run pytest` (317 tests, 15 new in
`tests/io/`), `uv run mypy src` (63 files, strict), `uv run ruff check` +
`ruff format --check`. All four loaders round-trip a fabricated fixture built from
the golden lead set (`func_goldens_stage3::raw_leads`); a `generic_csv` fixture also
drives cleanly through the Stage-5 `ECG12 → VCG → peaks` spine (8 R-peaks). Parity:
- **`generic_csv`** cols-orientation round-trip **`max|Δ| = 0`**; the 8-lead
  (I,II,V1..V6) variant reconstructs the limb leads to the golden at ≤1e-12.
- **`physionet_csv`** mV + uV(gain 1/1000) round-trip ≤1e-6 (fixture stores 10 sig
  figs); timestamp-based Hz inference → 500.
- **`bidmc_txt`** (200 u/mV) and **rdsamp** (16-col, aVR,aVL,aVF order + dropped
  VM/X/Y/Z) round-trip ≤1e-12.
- **`edf`** (via `pyedflib`) round-trips within the 16-bit digital quantization step
  (lossy by format); the label-normalization and flat-artifact-trim branches have
  dedicated tests.
- **Module homes:** `io/loaders/{generic_csv,physionet_csv,bidmc,edf}.py` +
  `io/limb_reconstruct.py` (the 60-rule `reconstruct_limb_leads` port); registered
  in `io/registry.py`, re-exported from both `io/__init__.py` files. Tests +
  `PROVENANCE.md` under `tests/io/`.
- **Deviations from the stage text:**
  - **No pandas** (user decision): stdlib `csv` + `numpy.genfromtxt`. Only new dep
    is `pyedflib`, already vendored.
  - **Fabricated round-trip fixtures** (user decision): no real public sample was
    sourced in-sandbox; the fixtures fully exercise each loader's parsing/scaling.
    `PROVENANCE.md` records the fallback per format.
  - **`.csv` and `.txt` autodetect now ambiguous** — `generic_csv`/`physionet_csv`
    share `.csv`, and `bidmc_txt`/`unformatted` share `.txt`, so `load()` requires an
    explicit `format=` for those (faithful: MATLAB always picks format explicitly).
    Documented in `registry.py`; asserted in `test_registry.py`.
  - **`bidmc_txt`→`bidmc_format` mismatch resolved:** upstream `ECG12.m` passes the
    registry id `bidmc_txt` to `load_ecg`, whose switch wants `bidmc_format`; the
    registered `load_bidmc` wrapper supplies the correct source. `rdsamp_format` is
    ported but **not registered** (no catalog id; WFDB has its own deferred loader) —
    reachable via direct `load_ecg(..., "rdsamp_format")`. Its precomputed VM/X/Y/Z
    are dropped (`ECG12` holds only 12 leads; the pipeline recomputes the VCG).
  - **`reconstruct_limb_leads`** ported verbatim (60-rule iterative table); only the
    standard-pair path is fixture-exercised, alternate-pair rules flagged untested.
  - **Scaling directions preserved** (`# MATLAB-parity`): generic_csv/load_ecg
    **divide** by unitspermv; physionet_csv/edf **multiply** by gain. physionet Hz
    `second()`-only divisor and EDF's artifact-trim thresholds/longest-first label
    match carried faithfully.
- **Stage-7 status row → ✅.**

**Stage 7 done when:** both substages are green — MUSE + the native/text loaders
match their goldens (7a) and the tabular/EDF loaders match their fixtures (7b);
`ECG12.from_file` dispatches every in-scope format and the deferred formats have a
documented stub/extension point.

---

## Stage 8 — `batch_calc` orchestrator + CLI / batch mode

**Goal:** the end-to-end headless pipeline and the `braveheart` CLI.

Populates `pipeline/` (+ `cli.py`). Built in **two independently golden-gated
substages** (decided 2026-07-05 after a feasibility audit — see the change log).
Stage 8 is *low algorithmic risk* (every compute unit it touches is already
ported and golden-tested) but *broad in new surface* (orchestrator + runner +
`AnnoResult` + CLI + serialization + side files) and it carries a **new-golden
dependency** that must be captured while the MATLAB trial license lasts. That
combination — new glue + new golden capture — is the same one that got Stages 4,
6, and 7 substaged; do the same here. Keep the established discipline: pure/
class-driven signatures from the Stage-5 classes, per-function golden tests at a
documented `max|Δ|`, try/catch→NaN resilience preserved, and the `save_figures`
plotting path (`batch_calc.m:345–507`) **deferred to Stage 9**.

**Golden oracle — mixed availability (read before starting):**
- The existing `pipeline_example{1..4}.mat` carry `median_X/Y/Z/VM`, `fid_*`, and
  the three metric structs (`geh`/`lead_morph`/`vcg_morph`) — but **only** those.
  So **8a can validate the full raw→median→metrics chain against existing
  goldens with no new MATLAB capture**: run `batch_calc` from the raw example
  ECG and diff its self-produced median beat + fiducials + 3 metric structs.
- They do **not** carry the batchout scalars `AnnoResult` needs — `noise`,
  `hr_orig`, `NQRS_orig`, `correlation_test`, `beat_stats`, `quality.*`
  (`prob_value`/`sum_se`/`missing_lead`), the `num_*_removed` counts, or
  `lead_ispaced`. **8b therefore requires a new `gen_goldens_stage8.m` →
  `func_goldens_stage8.mat` capture** (the batchout scalars + a full `AnnoResult`
  header+row for each example), authored **early while the R2026a trial lasts**
  (live deadline — see memory). Add a `func_goldens_stage8` fixture to `conftest.py`.

### Stage 8a — `batch_calc` orchestrator — existing golden, do first

- **`batch_calc`** — the compute orchestrator tying Stages 3–6 together: noise
  test → raw VCG → R-peaks → pacing-spike interpolation → filter → baseline
  shift → `Beats` annotate → PVC/outlier removal → median-beat build (VCG + 12L)
  → NNetV2 median re-annotation → `median_fit` correlation → `Beat_Stats` →
  `Quality`. Returns the `batchout` result bundle (a typed dataclass, not a
  MATLAB struct). Pure orchestration of already-ported, golden-tested units; the
  STend-scaling seam (`batch_calc.m:290`) was already validated in Stage 6d.
- **Skip the `save_figures` half** (`batch_calc.m:345–507`) — GUI, Stage 9.
- **Flag-and-carry the untested branches** (the clean/unpaced example corpus does
  not exercise them, per the Stage-4/6 precedent): the pacing-spike interpolation
  paths (`ap.interpolate==0` restore, `ap.cwt_spike_removal` lead-count gate), the
  legacy width-based `ap.spike_removal` path, and PVC/outlier removal. Wire them
  faithfully, mark `# MATLAB-parity`, and note them untested.

**Validate against:** `pipeline_example{1..4}.mat` — feed each raw example ECG
through `batch_calc` and confirm the self-produced `median_X/Y/Z/VM` + `fid_*`
and the three metric structs reproduce the goldens. **This is the true headless
integration milestone** (first time the full raw→median chain runs end-to-end
from raw, vs. Stage 6's fed-golden-median tests). **Watch:** metric tolerances
may need slight loosening vs. the 6a–6c fed-golden-median tolerances, since the
median is now self-produced through the full filter/annotate chain (expected
drift ~1e-13, given Stage-5's `medianbeat` 2.2e-16 + NNetV2 exact fiducials).
**Done when:** `batch_calc` reproduces the pipeline goldens for all 4 examples
from raw, at documented tolerances, with no default-path metric golden regressing.

**✅ Done (2026-07-05).** All gates green: `uv run pytest` (333 tests, 16 new
`@pytest.mark.golden` in `tests/pipeline/test_batch_calc.py`), `uv run mypy src`
(64 files, strict), `uv run ruff check` + `ruff format --check`. **The headless
integration milestone: `batch_calc` runs the full raw→filter→annotate→median chain
end-to-end from the raw MUSE-XML example ECGs** (loaded via the Stage-7 io
registry) and reproduces `pipeline_example{1..4}.mat`:
- **Median beat** (self-produced, X/Y/Z/VM × 4) **max|Δ| = 2.3e-13** — matches the
  ~1e-13 prediction (Stage-5 `medianbeat` 2.2e-16 + NNetV2 exact fiducials,
  compounded through the full chain). Gate 1e-9.
- **Median-beat fiducials** (Q/QRS/S/T/Tend × 4) **exact** (NNetV2).
- **Three metric modules** (via `module_output` on the bundle, the exact seam
  Stage 8b's `AnnoResult` will use): geh **8.0e-11**, lead_morph **1.9e-10**,
  vcg_morph **3.5e-11** — ~1e-10, looser than Stage 6's ~1e-14 fed-golden-median
  (as flagged) because the median is now self-produced. Gate 1e-9.
- **Module home:** `pipeline/batch_calc.py` — `batch_calc(ecg_raw, aps, qps, *,
  ovrbeats=None) -> BatchOutput` (a frozen dataclass mirroring the MATLAB
  `batchout` fields we produce); re-exported from `pipeline/__init__.py`.
- **Deviations from the stage text:**
  - **`batch_calc` is pure orchestration — it does NOT compute the three metric
    modules** (kept faithful to MATLAB `batchout`, which carries median beats +
    beats_final + correlation_test + beat_stats + quality but not GEH/lead/vcg
    morph). The 8a test builds them via the already-ported
    `metrics.module_output`, mirroring how Stage 8b's `AnnoResult` will.
  - **`quality`/`beat_stats` are computed and returned but only smoke-tested** (no
    golden for their scalars until the new `gen_goldens_stage8.m` capture in 8b);
    the 8a golden validates median + fiducials + the three metric structs.
  - **`Beats.delete` takes 0-based indices, not a boolean mask.** MATLAB
    `beats.delete(beats.pvc, "pvc")` passes a logical mask (MATLAB logical
    indexing); the Python `delete` contract is indices, so the orchestrator
    converts with `np.flatnonzero(mask)`. (A boolean mask handed to the Python
    `delete` would be read as `[0,0,…]` and wrongly delete beat 0 — caught in dev
    when examples lost their first two beats.)
  - **Endspikes 0↔1-based seam resolved (the Stage-6c deferral, PLAN :851).** The
    real Stage-5 `VCG.endspikes` is **0-based**; `LeadMorphology.rs_values` blanks
    `signal(1:endspike)` in MATLAB 1-based. Reconciled at the class boundary:
    `LeadMorphology.from_beat` now lifts `vcg.endspikes` with `+1` (the same lift
    it already applies to the 0-based `beatmatrix` fidpts). The 6c/10b tests
    (which fed the golden's 1-based endspikes into a hand-built VCG) now feed the
    0-based value, so their goldens stay bit-exact (effective blank window
    `sig[:26]` unchanged). Exercised by the paced example 4 (`endspikes = 25`
    0-based → 26 1-based). Flagged `# MATLAB-parity`.
  - **STend seam** (`batch_calc.m:290`): `ap.STend` scaled by `medRR` via
    `dataclasses.replace` (never mutating the shared `aps`) before the median
    re-annotation — a no-op for the default NNetV2 path, load-bearing for the Std
    single-beat path (`Beats.annotate` does not scale STend itself). Flagged.
  - **GUI-only args dropped:** the `ovrmedianbeat/vcg/12L`, `ovrvcgbeatsig`,
    `save_figures`, `title_name`, `other` MATLAB parameters and the whole
    figure-plotting half (`batch_calc.m:345-507`) are not ported (Stage 9). The
    `ovrbeats` manual-annotation override is wired but not exercised by 8a.
  - **`ECG12.leads` (`dict[str, NDArray]`) cast to `dict[str, ArrayLike]`** at the
    three signal-fn boundaries (`noise_test`/`find_and_interpolate`/
    `baseline_shift_hfs`) — dict is invariant; cast localizes the widening to the
    orchestrator rather than touching the golden-tested signal signatures.
  - **Default-path branch coverage:** `spike_removal`/`pvc_removal`/
    `outlier_removal`/`baseline_correct_flag` all default on, so the legacy
    width-`remove_pacer_spikes`, PVC, outlier, and baseline-shift paths DO run on
    the examples (examples 2/3/4 drop 3/2/1 beats via outlier/PVC removal, per
    Stage 6d). **Untested branches** (flagged `# MATLAB-parity`): the CWT
    pacing-spike path (`cwt_spike_removal` defaults 0) + its lead-count gate + the
    `interpolate==0` restore, the width-filter `lead_ispaced=-1` sentinel
    (examples are unpaced → peaks unchanged), and the `ovrbeats` path.

### Stage 8b — Batch runner + `AnnoResult` + CLI — needs `gen_goldens_stage8.m`

- **Batch runner** — port `braveheart_batch`: directory scan by extension
  (via the Stage-7 io registry), per-file try/except with error/quality
  accumulation, `.anno` sidecar support (`Annoparams(apfile)` → beats + params;
  disables auto pvc/outlier removal, note='manual'), optional per-file
  `.mat`/`.anno`/figure output. Replace `parfor` with `concurrent.futures`
  (`detect_num_cores` → CPU/HPC-aware worker count); the 13/14/15-arg MATLAB
  variants + `waitbar` progress are **not** ported — replaced by a clean CLI +
  optional `tqdm`/counter.
- **`AnnoResult`** — the row-aggregation class (`AnnoResult.m`, 190 lines). Its
  `.cells()`/`.labels()` machinery is **already ported** on all 9 metric/core
  classes, so this is: gather per-property cells, build the ~400-col header from
  blank-object `.labels()` (info(23) + geh(85) + ap(55) + beat_stats + beats +
  lead_morph(215) + vcg_morph(42)), emit rows. The fiddly parts are the
  `pacing_detected`/`num_paced_leads` logic (CWT vs. legacy width filter, the
  `lead_ispaced` sign conventions) and exact empty-cell/`num2cell` formatting to
  match MATLAB `writecell` ordering.
- **Output serialization** — `AnnoResult` → CSV/XLSX (honour the Stage-7 "no
  pandas" decision: stdlib `csv` for `.csv`; add a minimal writer or `openpyxl`
  for `.xlsx` only if `.xlsx` is required); `errors_*` and `check_ecg_list_*`
  side files with their exact headers (`braveheart_batch.m:500–503`).
- **CLI** — `argparse` front end (extend the existing `cli.py` stub): single-file
  analyze, batch-folder, params overrides, output format/note, worker count.

**Validate against:** `func_goldens_stage8.mat` (new) for the batchout scalars +
`AnnoResult` row/header; plus a full `braveheart batch <Example ECGs>` run whose
metric columns match MATLAB end-to-end. **This is the headless MVP milestone.**
**Done when:** `braveheart batch <folder>` produces a metrics CSV matching MATLAB
on the example set, with `errors`/`check_ecg_list` side files as MATLAB emits them.

**Stage 8 done when:** both substages are green — `batch_calc` reproduces the
pipeline goldens from raw (8a), and the CLI batch runner emits a MATLAB-matching
CSV + side files (8b), with any untested pacing/pvc/outlier branch deferrals logged.

**✅ Done (2026-07-05).** All gates green: `uv run pytest` (364 tests, 31 new in
`tests/pipeline/test_annoresult.py` + `test_batch.py`), `uv run mypy src` (68 files,
strict), `uv run ruff check` + `ruff format --check`. `braveheart batch <folder>`
now produces a 438-column `processed_ecgs_<ts>.csv` matching MATLAB end-to-end.
- **New golden asset:** `port_feasibility/matlab/gen_goldens_stage8.m` →
  `reference/func_goldens_stage8.mat` (MATLAB R2026a; a 1×4 `data` struct array +
  a shared `header` cellstr). Captures the batchout scalars that were only
  smoke-tested in 8a — `hr_orig`, `noise_hf/lf`, `NQRS_orig`, `num_samples`,
  `num_beats`, the four `num_*_removed`, `correlation_test` X/Y/Z (+ `cross_corr`),
  `quality.prob_value/sum_se/missing_lead`, `quality.vector()`+`counter()`, and the
  `pacing_detected`/`num_paced_leads` cells — plus the full 438-col export header.
  `conftest.py` gains a `func_goldens_stage8` fixture. `date`/`time` excluded
  (nondeterministic). Parity: info scalars ≤1e-6 (`sum_se` ≤1e-5, float32 net),
  metric columns ≤1e-9 (reuse of the 8a seam), header/column count **exact**.
- **Module homes:** `pipeline/annoresult.py` (`AnnoResult` + `build_header` +
  `export_table`), `pipeline/batch.py` (`run_batch`/`detect_num_cores`/`FileResult`/
  `BatchSummary`), `pipeline/serialize.py` (the 3 CSV writers), `core/_export.py`
  (`format_cell_numeric`), `cli.py` (`batch`/`analyze` subcommands). Re-exported
  from `pipeline/__init__.py`.
- **The `cells()` parity glue was NOT already ported** (the plan/PLAN assumed it
  was). Only `labels()` + `values()` existed. Added MATLAB-faithful `cells()` to
  `VCGCalc` (scalar identity), `BeatStats`/`Beats`/`VCGMorphology` (`mat2str(x')`-
  strip; loop-dir strings pass through on `VCGMorphology`), `LeadMorphology`
  (scalar — the 7 `num2str` `*_individual` fields are **commented out** in this
  BRAVEHEART version, `Lead_Morphology.m:264+`, so the branch is dead). All six
  block `labels()` match the MATLAB `export_data` header exactly (verified against
  the golden `header`).
- **Deviations from the stage text:**
  - **CSV only** (confirmed with the user): stdlib `csv` for all three files;
    `.xlsx` raises `NotImplementedError` (no `openpyxl` dep) — deferred.
  - **Numeric/structural CSV parity** (confirmed): column order, empty-cell (`''`)
    semantics, and which fields are string-joined are exact; numbers render `%.15g`
    single-space. The `num2str` multi-space/5-sig-fig alignment is **not** emulated
    (a documented cosmetic deviation, flagged `# MATLAB-parity` in `core/_export.py`);
    dead here anyway (no `*_individual` fields). Golden compares scalars by
    tolerance, vector cells by parse-back.
  - **`Beats.cells()` lifts index fields 0→1-based on export** (`Q/QRS/S/Tend` +
    the four `QRS_rem_*`), mirroring `Annoparams.to_file`'s `beatmatrix()+1`; the
    scalar `sum_se` passes through. Flagged `# MATLAB-parity`.
  - **`format_cell_numeric` lives in `core/_export.py`, not `metrics/`** — `Beats`
    (core) needs it, so it sits at the core layer to avoid a core→metrics import
    inversion; `metrics/*` import it from there.
  - **`parfor` → `ProcessPoolExecutor` with the `spawn` start method** (not the
    Linux-default `fork`): `batch_calc` holds an ONNX Runtime session + numpy
    thread pools, and forking a multi-threaded process can deadlock. Default is
    serial (`workers=1`); parallel is smoke-tested (serial==parallel rows).
  - **`detect_num_cores`** probes the five HPC env vars (`SLURM_CPUS_PER_TASK`,
    `PBS_NUM_PPN`, `NCPUS`, `LSB_DJOB_NUMPROC`, `NSLOTS`) then `os.cpu_count()`.
  - **`.anno` manual path:** `Annoparams.from_file` → `(ap, beats)`; when beats
    present, `replace(ap, outlier_removal=0, pvc_removal=0)`, `note='manual'`,
    passed as `ovrbeats`. Exercised by a synthetic-`.anno` test (the `ovrbeats`
    branch the 8a note flagged untested — now covered).
  - **`waitbar`/figures/`isdeployed`/`batch_settings.csv`/the 13-15-arg variants
    are not ported** (GUI/deployment concerns → Stage 9). `save_figures`/`save_data`
    dropped; `save_annotations` kept (writes `.anno` into `annotations_<ts>/`).
  - **Surfaced by the golden:** **example4 fires the legacy width-filter pacing
    branch** (`lead_ispaced` = all-`-1`, `pacing_detected=1`) — the 8a note assumed
    this branch was untested on the example corpus; it is now golden-covered.

---

## Stage 9 — GUI (PySide6), built in substages

**Goal:** rebuild the desktop app on top of the finished headless library. Each
substage is independently shippable and context-window-sized. Framework: PySide6
+ embedded matplotlib (2D) + pyqtgraph/VisPy (3D loops, draggable fiducials).

- **9a — App skeleton & main window:** file open (`ecg_source_gui` equivalent),
  12-lead display (`view_12lead_ecg`, `display_leads`), the "Calculate" driver
  (`calc_plot`), demographics, results tables (`view_lead_morph_fig`,
  `lead_morph_uitable`, `clear_GEH_calculations_GUI`). Widget↔`Annoparams`
  marshalling (`push_guiparams`/`pull_guiparams`).
- **9b — VCG loop & median-beat visualization:** `view_vcgloops`, `plot_vcg_gui`,
  `vcg_loop_fig_GUI`, `view_xyz_ecg`, `view_median12lead_ecg`,
  `display_medianbeats`, `plane_svd`/`loop_rotation_dir` overlays.
- **9c — Interactive beat/annotation editing (hardest):** draggable fiducials
  (`draggable.m` → pyqtgraph interaction), `add_beat_GUI`, `delete_beat_GUI`,
  `update_select_beat_GUI`, `shift_annotations_GUI`, `median_offset_measure_GUI`.
- **9d — Outlier / PVC / quality figures:** `remove_outliers_GUI`,
  `remove_pvcs_GUI`, `outlier_figure`, `graph_outliers_pvcs`,
  `pvc_data_visualization`, `quality_figure`, `noise_reduction_figure`,
  `threshold_figure_gui`.
- **9e — Stats dialogs, animation, theming, settings:** `normal_ranges`/
  `normal_range_figure`, `polar_figures`, `geh_sensitivity`, `summary_figure`,
  `plot_animated_VCG` (→ matplotlib FuncAnimation / pyqtgraph), annotation/quality
  settings dialogs, dark mode / fonts.

**Validate:** interactive parity is visual/manual; every GUI action must call the
already-validated headless library (no computation logic in the GUI layer).
**Done when:** the GUI can open a file, calculate, display all figures, edit
annotations, and export — matching the MATLAB app's outputs.

---

## Stage 10 — Non-default configuration completion & parity

**Goal:** finish and validate the `Annoparams` options that the Stage 1–6 build
left unfinished or unproven, per the 2026-07-05 config-selector audit. Two
buckets: **(a)** the one **unported** option — `Tendstr ∈ {Tangent, Baseline}`
(`annomf` currently raises `NotImplementedError`); **(b)** the options that are
**implemented but golden-untested** because every example ECG uses the default
(`baseline_flag`, `origin_flag`, `align_flag`, `transform_matrix_str`,
`median_reanno_method='Std'`). Populates `annotate/` (10a) + tests (10a/10b).

**Sequencing:** compute-layer work — depends only on Stages 2–6, independent of
IO (7) and batch (8). Do it next (or in parallel with Stage 7). It **must** land
before Stage 9 exposes these as GUI dropdowns, and before any batch `.anno`
sidecar can select them (a headless `.anno` with `Tendstr=Tangent` reaches this
code — `braveheart_batch.m:326`). Goldens need MATLAB (R2026a trial); capture any
time in the trial window — **no urgency** (≈29 days remain as of 2026-07-05).

### Stage 10a — Tendstr Tangent/Baseline (the unported path)

- Port `findTGauss`, `findT`, `waveEnd` (the standalone `waveEnd.m`, distinct from
  the already-ported `waveEnd2`/`waveEndPk`), and `waveFitGauss` — the
  `'baseline'`/`'tangent'` Tend-detection branch of `annoMF.m:186-203`. The
  nonlinear fit uses MATLAB `fminsearch` → `scipy.optimize.fmin` (Nelder-Mead).
- Remove the `NotImplementedError` guard in `annotate/heuristic.py::annomf` and
  wire the `Tendstr` dispatch (Energy → `energyoff` | Tangent/Baseline → `findTGauss`).
- **Parity expectation — NOT bit-exact.** MATLAB `fminsearch` and scipy's
  Nelder-Mead differ in initial-simplex construction and default tolerances, so
  document a **looser tolerance** (target: fiducial agreement within a small
  window, e.g. `|Δ| ≤ 1–2 samples`), not `max|Δ| = 0`. Pin scipy `fmin` options
  (`xatol`/`fatol`/`initial_simplex`) to MATLAB's defaults as closely as possible;
  record the residual + a `# MATLAB-parity` marker on the optimizer seam.

**Golden:** `gen_goldens_stage10a.m` → `func_goldens_stage10a.mat` — `annoMF`
fiducials (Q/QRS/S/T/Tend) on the example median beats with `Tendstr='Tangent'`
and `='Baseline'`, plus the `findTGauss`/`waveEnd` primitives on a representative
window. Add a `func_goldens_stage10a` fixture.
**Done when:** both methods reproduce the MATLAB fiducials within the documented
optimizer tolerance; the default Energy-path golden is unchanged.

**✅ Done (2026-07-05).** All gates green: `uv run pytest` (244 tests, 15 new
`@pytest.mark.golden` in `tests/annotate/test_tend_gauss.py`), `uv run mypy src`
(53 files, strict), `uv run ruff check` + `ruff format --check`. Parity vs
`func_goldens_stage10a.mat` (example1 Kors VM, 500 Hz) came out **exact
(`max|Δ| = 0`)** for *both* Tangent and Baseline — all end-to-end fiducials
(Q/QRS/S/T/Tend over the 8 beats) and every primitive (`find_t`, `wave_end`,
`find_t_gauss`) reproduce the MATLAB indices bit-for-bit, well inside the ≤1-sample
optimizer tolerance the plan budgeted. The default Energy-path golden
(`func_goldens_stage4.mat`) is unchanged.
- **Module home:** all new functions land in `annotate/heuristic.py` alongside the
  Energy path — `wave_end` (standalone Laguna threshold, distinct from the
  already-ported `wave_end2`/`wave_end_pk`), `find_t` (`findpeaks(...,'descend')`
  T-peak + `wave_end` seed), `find_t_gauss` (two-pass baseline+Gaussian fit driver),
  and private `_gauss_model`/`_wave_fit_gauss`/`_baseline_tangent_intersect`/
  `_baseline_signal_intersect`. Re-exported from `annotate/__init__.py`.
- **Dispatch wired:** `annomf`'s `NotImplementedError` guard is replaced by an
  Energy/Tangent/Baseline branch (invalid method → `ValueError`); `baseline_est =
  zeros(N)` added (annoMF.m:73). Q/QRS/S/T-peak-search are computed *before* the
  branch and are path-independent (verified: identical across all three methods).
- **New golden asset:** `port_feasibility/matlab/gen_goldens_stage10a.m` →
  `reference/func_goldens_stage10a.mat` (32 fields; MATLAB R2026a). Clones
  `gen_goldens_stage4.m` (same VM/R-peaks/`Annoparams` window params), swapping the
  `'Energy'` literal for `'Tangent'`/`'Baseline'` and the `energyoff` primitive
  block for `findT`/`waveEnd`/`findTGauss`. `conftest.py` gains a
  `func_goldens_stage10a` fixture.
- **Deviations / MATLAB-parity notes:**
  - **Optimizer seam** (`_wave_fit_gauss`, flagged `# MATLAB-parity`): MATLAB
    `fminsearch` → `scipy.optimize.fmin`. scipy replicates the same Lagarias et al.
    initial simplex (5% / 0.00025) and default tolerances
    (`xtol=ftol=1e-4`, `maxiter=maxfun=200·3`), so the fit tracks MATLAB's simplex
    path and the final `round()` erases any sub-sample residual → exact here.
    (Notably MATLAB itself hits `MaxFunEvals` on the representative beat without
    converging; the port lands on the same result regardless.) The plan budgeted
    ≤1 sample; the test keeps that headroom (`TOL=1`) on the two optimizer-dependent
    T-ends while asserting the deterministic fiducials exact.
  - **Generalized-Gaussian model** `a·exp(−((x−T)/f₃²)^b)` uses the width `f₃²`
    (always squared → non-negative), centered at the absolute (0-based) index `T`;
    `s₀ = sqrt((peak−len)/2)` is real in practice (`peak ≫ window length`). The
    0^(negative-exponent) → Inf that `fminsearch` probes silently is suppressed via
    `np.errstate` to match MATLAB (benign; yields a large residual the optimizer
    walks away from). Flagged `# MATLAB-parity`.
  - **`try/except` guards** mirror `findTGauss.m`'s `try … catch return` around each
    polyfit / fit / tangent-intersect (the second Gaussian fit is unguarded in
    MATLAB, so it is here too); any failure returns `(T, None)` → caller maps to NaN.
  - **`find_t` no-peak path** returns `(None, None)` (MATLAB errors on `peaks(1)`;
    upstream try/catch→NaN covers it) — untested on the clean golden, flagged
    `# MATLAB-parity`.
  - **Pure-array / 0-based** signatures throughout (Stage-3/4 discipline); the
    1-based goldens bridge with `±1`. `matlab_polyfit`/`matlab_round`/`deriv5`/
    `deriv2nd5`/`findpeaks` reused unchanged.

### Stage 10b — Alternative-option validation (code already implemented)

Validation-only — the branches exist (verified in the audit); this substage
captures the missing oracle and asserts it. For each, drive the relevant module
with the non-default override and diff against MATLAB:
- `baseline_flag ∈ {Tend, Qon, Avg}` — GEH (`saiqrst`, `mean_vector`) + lead-morph
  (`mean_vector_leadmorph`); the SAI-QRST and area/peak vectors change.
- `origin_flag ∈ {Avg, Tend}` — `shift_xyz` (GEH origin).
- `align_flag='Rpeak'` — `com_or_rpeak` / median-beat construction.
- `transform_matrix_str='Dower'` — `VCG.from_ecg` X/Y/Z/VM.
- `median_reanno_method='Std'` — `Beats` median re-annotation via the heuristic
  annotator instead of NNetV2.

**Golden:** `gen_goldens_stage10b.m` → `func_goldens_stage10b.mat` — each metric
module / VCG re-run under each override on example1 (+ a second example where a
branch is example-sensitive). Add a `func_goldens_stage10b` fixture.
**Done when:** every non-default option reproduces the MATLAB metrics/indices at
the module's documented tolerance; no default-path golden regresses.

**✅ Done (2026-07-05).** All gates green: `uv run pytest` (289 tests, 45 new
`@pytest.mark.golden` in `tests/pipeline/test_stage10b.py`), `uv run mypy src`
(53 files, strict — **no `src/` change**, validation-only), `uv run ruff check` +
`ruff format --check`. All five non-default options reproduce MATLAB across
examples 1–4 at worst-case `max|Δ|`:
- **`baseline_flag ∈ {Tend,Qon,Avg}`** — GEH **8.5e-14**, lead-morph **2.8e-14**.
- **`origin_flag ∈ {Avg,Tend}`** — GEH **2.8e-14**.
- **`transform_matrix_str='Dower'`** — `VCG.from_ecg` X/Y/Z/VM **4.4e-16**.
- **`median_reanno_method='Std'`** — median-beat Q/QRS/S/T/Tend **exact (0)**.
- **`align_flag='Rpeak'`** — `Beats.medianloc` startb/endb/qonb/qoffb/toffb
  **exact (0)**.
- **New golden asset:** `port_feasibility/matlab/gen_goldens_stage10b.m` →
  `reference/func_goldens_stage10b.mat` (R2026a; 1×4 `data` array). Clones the
  6c/6d skeleton: one default `batch_calc` per example, then re-calls the metric
  drivers / re-annotates / `medianloc`s with value-class `ap` copies carrying each
  override (a `setflag` helper). Stores the fixed median inputs (12 median leads,
  median VCG X/Y/Z/VM, endspikes, fiducials) reused by the downstream flags, the
  full-rhythm `bf_*` + `rhythm_VM` for `align_flag`, plus per-flag `geh_*`/`lm_*`
  structs (85/215 fields via `obj2struct`), `dower_{X,Y,Z,VM}`, `std_*` fiducials,
  and `rp_*` windows. `conftest.py` gains a `func_goldens_stage10b` fixture.
- **No production code changed** — the audit was right that every branch already
  existed; 10b is pure oracle capture + assertion. The test reuses the Stage-6a/6c
  helper shapes (`_vcgcalc_from_golden`/`_lm_from_golden`) with a
  `dataclasses.replace(Annoparams(), flag=…)` override.
- **Deviations / MATLAB-parity notes:**
  - **STend scaling seam (Std):** `batch_calc.m:290` pre-scales
    `ap.STend = round(ap.STend*medRR/100)` before the single-beat re-annotation
    (`Beats.m:85` then reads it as an absolute sample count); the port's
    `Beats.annotate` uses `aps.STend` raw (`beats.py:128`). The golden stores the
    pre-scaled `std_stend` and the test passes it in — omitting it shifts the Tend
    window. Flagged in the golden script header + the test docstring.
  - **`origin_flag` is GEH-only** (grep-confirmed absent from `Lead_Morphology.m`),
    so only `geh_origin_*` is captured — no lead-morph origin variant.
  - **Dower validated at the leaf via `VCG.from_ecg`** on the median 12L (not the
    median VCG): median-of-transform ≠ transform-of-median, so `Kors(median 12L)`
    is deliberately **not** cross-checked against the stored `median_X`. Dower VM
    is recomputed from Dower X/Y/Z (self-consistent).
  - **`align_flag` end-to-end:** the leaf `com_or_rpeak('Rpeak')` was already
    golden-tested (Stage 4c); 10b adds the full `Beats.medianloc` window
    (`com_or_rpeak → medianloc → shiftq/shiftt`) under Rpeak. `medianloc` reads
    only `vcg.VM`, so the rhythm VCG is built with X/Y/Z zeros + explicit VM.
  - **0↔1-based** bridged as elsewhere: `fid_*`/`bf_*` ingested −1; `std_*` and
    `rp_*` outputs compared +1. Per-lead-median VM passed explicitly (never
    recomputed).

**Stage 10 done when:** both substages green — Tangent/Baseline Tend within the
optimizer tolerance, and all five alternative options validated against MATLAB.
**✅ Stage 10 complete (2026-07-05)** — 10a + 10b both green.

---

## Stage 11 — Extended ECG corpus & resilience-branch validation

**Goal:** validate the resilience / edge-case branches that are **implemented but
never exercised** by the four clean-sinus example ECGs (all score 0 quality flags,
no ectopy, no NaN fiducials) — proving the try/catch→NaN and abnormal-input paths
*match MATLAB*, not merely that they don't crash. In scope:
- `Quality` out-of-range flags (all 18) + the NaN-fiducial early-out.
- `pvc_stats` bigeminy QRS/QT width tiebreak.
- `find_outliers` NaN-fiducial column path.
- `HRV_Calc` ≤1-RR-interval empty-return.
- (opportunistically) the paced `endspikes` seam in `rs_values` and any other
  flagged-but-untested branch the corpus happens to hit.

**Depends on Stage 8** — needs the headless `batch_calc`/`braveheart_batch`
pipeline to reproduce MATLAB batch outputs end-to-end, so run it after Stage 8
(before or after Stage 9 GUI — it is headless). No trial urgency (see Stage 10).

- **Assemble an abnormal corpus:** at least one ectopic/bigeminy ECG, one
  noisy/high-flag ECG, and one short/degenerate case (≤1 usable beat). Prefer real
  files (`original/Example ECGs/` if any qualify) over synthetic; note provenance.
- **Capture MATLAB reference:** run the corpus through MATLAB `braveheart_batch`
  and store the per-file metric + quality + pvc/outlier outputs as goldens
  (`gen_goldens_stage11.m` → `func_goldens_stage11.mat` / per-file references).
- **Diff Python end-to-end** against the reference; extend `conftest.py` fixtures.

**Validate against:** the new abnormal-corpus goldens.
**Done when:** the corpus reproduces MATLAB batch outputs, exercising the
Quality-flag, `pvc_stats` bigeminy, `find_outliers` NaN-column, and `HRV_Calc`
empty-RR branches that the clean examples leave untested.

### 🟨 Stage 11 tranche 1 — real 200 Hz EDF resilience-parity (2026-07-05)

First tranche done: a MATLAB-vs-port batch comparison on the user's real 200 Hz
EDF corpus (`_temp_test_batch/`, 3198 files, format `edf`) exposed four pathological
records that hard-crashed the port inside `batch_calc` where MATLAB 1.8.1 degraded
gracefully. All four are the same class of bug — a leaf numeric function that
*raised* on a degenerate input where MATLAB returns a finite/NaN value and keeps
going. Fixed to numerically **match** MATLAB (not merely swallow the exception),
each flagged `# MATLAB-parity` with a golden test:

- **conv `'same'`** (`math/sgolay.py` `_conv_same_matlab`): numpy's `mode="same"`
  returns `max(len(x),len(k))`; MATLAB returns `len(x)`. Bit the sgolay path in
  `baseline_shift_hfs` when `framelen > len(seg)` (few-beat/low-rate records).
- **`deriv5`/`deriv2nd5` N<5** (`math/derivatives.py`): all-NaN for short windows,
  matching `deriv5.m` (empty interior); numpy mis-sliced `x[0:n-4]` at n=3.
- **all-NaN `nanargmax`/`nanargmin`** (`annotate/heuristic.py` `_argmax_matlab`/
  `_argmin_matlab`): return 0 (MATLAB `[~,i]=max/min` first index) instead of
  raising, in `wave_start2`/`wave_end2`/`wave_end`/`energyoff`.
- **`std` of one NN interval** (`metrics/beat_stats.py` `_std1`): MATLAB `std([x])`
  is 0 (not NaN). Uncovered by the 50-file CSV diff (SDNN on a 3-beat record); this
  is the `HRV_Calc` ≤1-RR branch in the Stage-11 scope above.

**Goldens:** `gen_goldens_stage11.m` → `func_goldens_stage11.mat`; `func_goldens_stage11`
fixture in `conftest.py`; tests in `tests/math/{test_derivatives,test_sgolay}.py`,
`tests/annotate/test_heuristic.py`, `tests/metrics/test_beat_stats.py`, and
`tests/pipeline/test_stage11.py` (end-to-end row parity for the 4 files).

**Achieved parity (50-file subset, seed 20250705, both engines at
`wavelet_level_highpass = 9`; the required 200 Hz filter level — level 10 is
mathematically impossible at 6000 mirrored samples and crashes both engines):**
50/50 files processed on both, headers identical (438 cols), non-`sum_se` scalar
`max|Δ| = 7.4e-9`, `sum_se ≤ 8.5e-5` (float32 ONNX net), loop-normal vectors
`≤ 3.0e-11`, **zero NaN-position and zero string mismatches**. Per-file parity
holds including graceful degradation: 133530's VCG-morph fails on *both* engines
→ identical `errors.csv` entry + a row with the module NaN'd (module_output's
per-module try→`allnan`). All gates green: `uv run pytest` (405 tests, +41),
`ruff`, `mypy`.

**Remaining Stage 11 (after tranche 2):** an abnormal corpus exercising the
remaining untested branches — all 18 `Quality` out-of-range flags, `pvc_stats`
bigeminy tiebreak, `find_outliers` NaN-column; and (optional, separate) porting
the GUI's `findHighpassLvl(0.25, hz)` auto-level so low-rate data "just works"
without the manual level-9 override.

### ✅ Stage 11 tranche 2 — full 3198-file corpus parity (2026-07-05)

Ran **both engines over all 3198 files** at `wavelet_level_highpass = 9`
(MATLAB 1.8.1 vs port, 16 workers). The full corpus surfaced a handful of new
degenerate-file edge cases (`FIXME.md`, now closed). Same discipline as tranche 1
— reproduce, fix to numerically **match** MATLAB, capture goldens, re-run the full
corpus. Five port fixes, each `# MATLAB-parity` + a regression test:

- **Gap A — `Quality` empty-slice `max`** (`metrics/quality.py`): on a collapsed
  median beat (`Tend <= S`) the VM slice `VM(S+1:Tend)` is empty; MATLAB `max([])`
  → `[]`, the port's `np.max` raised and *dropped the whole file*. Guard → NaN
  `t_mag` (→ `prob_value` NaN, row still emitted). Recovered the 2 dropped rows
  (`134140`, `190240`) → 3194 rows / 1995 flagged, matching MATLAB.
- **Gap A upstream — `findpeaks` <3 samples** (`metrics/lead_morphology.py`
  `twave_values`): MATLAB `findpeaks` errors on a <3-sample data set; on the same
  collapsed beats that raise propagates through `Lead_Morphology`'s unwrapped VM
  seed → `module_output` drops the whole lead-morph module to all-NaN. The port
  tolerated it and computed partial finite values; now raises at the exact site so
  `134140`/`190240`'s lead-morph goes all-NaN like MATLAB (scoped to `twave_values`,
  **not** global `findpeaks`, which the annotation heuristic calls with short
  windows for these same files).
- **Gap B — `rs_values` 0/0 division** (`metrics/lead_morphology.py`): a flat QRS
  window → `r=s=rs_wave=0`; MATLAB `rs_ratio = 0/0 = NaN` (never errors), the port's
  Python float division raised `ZeroDivisionError` and the caller's `except` NaN'd
  the whole tuple (incl. the finite `0` amplitudes). Now numpy division → `0/0 = NaN`,
  amplitudes stay `0`. Fixed `133550`/`133700`/`133800`.
- **Gap B — `min_max_locs` all-NaN window** (`math/vectors.py`): `np.nanargmax`
  raises "All-NaN slice"; MATLAB `max([NaN…])` → `(NaN, index 1)`. On `qend == 1`
  (`133720`) the QRS speed segment is the lone NaN placeholder → the raise cascaded
  into a fully-NaN `VCGCalc`. Guard → NaN extremum, local index, no raise; the
  non-speed GEH fields (SAI/SVG/area/angles) stay finite. Fixed `133720`.
- **Gap C — HRV `[]` vs `"NaN"`** (`metrics/beat_stats.py`): with ≤1 RR interval
  MATLAB `HRV_Calc` leaves `SDNN/SDRR/RMSSD_*` empty (`writecell([])` → empty cell);
  the port wrote `"NaN"`. Undefined scalars now `None` → `""`, kept distinct from a
  real NaN (the `>1`-RR / collapsed-`RR_n` sub-case still renders `"NaN"`). Fixed
  `133450`/`133700`.

**Achieved parity (full 3198 files, both engines at level 9):** 3194/3194 rows
processed on both (identical row + error sets — the 4 both-rejected files
`133710`/`133930`/`134640`/`222650` stay rejected with the same outcome; port wall
**~40 s** vs MATLAB ~87 s), 438 identical columns, **1,379,808 cells**, scalar
`max|Δ| = 1.6e-8`, loop-normal vectors `≤ 1.7e-10`, **0 numeric / 0 NaN-position /
0 string mismatches** — `compare.py` VERDICT: **CLEAN — full parity**. All gates
green: `uv run pytest` (410 tests, +5 tranche-2 regressions), `ruff`, `mypy`.
`FIXME.md` deleted.

### ✅ Stage 11 tranche 3 — abnormal-corpus resilience branches (2026-07-05) — Stage 11 complete

Banked the golden oracle (while the MATLAB trial lasts) for the last resilience
branches the clean sinus examples never exercise — the ones in the Stage-11 scope
list above. Authored `port_feasibility/matlab/gen_goldens_stage11_abnormal.m` →
`tests/data/goldens/func_goldens_stage11_abnormal.mat` (two-tier, like
`gen_goldens_stage11.m`). Coverage:

- **`pvc_stats` bigeminy QRS-width label-REVERSAL** (`pvc_stats.m:223`) — captured at
  the **function level** on a hand-built 4-beat input (two 2-beat wide/narrow
  clusters; the tiebreak width `S−Q` is independent of the correlation window, so
  clusters and widths are controlled separately). MATLAB **and** the port both yield
  `pvc_marker=[1 0 1 0]`, `max_index=1`. (No real bigeminy exists in the corpus.)
- **`find_outliers` NaN-fiducial column** (`find_outliers.m:127`) — function-level,
  `Tend=NaN` and `Q=NaN` variants; the NaN beat's whole 6-row column forced to 1.
- **`Quality` all 18 flags + NaN-fiducial early-out** — the **13 range flags** flipped
  **both polarities** by tightening the mutable `Qualparams` (finite-huge bands, not
  `Inf`) around the *real example1 median beat* (reused from `func_goldens_stage6d`);
  the early-out (`sum_se` empty sub-branch) via a synthetic `Beats(...,Tend=NaN)`.
- **Tier B end-to-end** on **2 new real 200 Hz EDFs** copied into `tests/data/ecg/edf/`
  (chosen by a full-corpus scan): `134140` (non-early-out `nnet_flag=1` + rich range
  flags) and `140700` (natural NaN-fiducial early-out, `sum_se` present). All 18
  `Quality` fields + the 438-col `AnnoResult` row + fiducials + `mb_isnan` reproduce
  MATLAB.

**Documented uncovered (no real trigger):** the full 3198-file corpus contains **no**
`missing_lead=1` or genuine non-early-out `nnet_nan=1` record, so those two `Quality`
sub-branches are left uncovered by golden (`missing_leads` itself is Stage-3
golden-tested; the Quality forcing they drive is trivial wiring). Recorded in
`tests/data/PROVENANCE.md`. All gates green: `uv run pytest` (**426 tests**, +16),
`ruff check` + `ruff format --check`, `mypy src`.

---

## Verification strategy (end-to-end)

- **Unit/golden tests (every stage):** pytest comparing each ported function/
  module to its `port_feasibility/reference/*.mat` golden at a documented `max|Δ|`
  tolerance. `uv run pytest` is the gate for every stage.
- **Integration milestone (end of Stage 8):** run the full batch pipeline on
  `original/Example ECGs/` and diff the metrics CSV against
  `pipeline_example{1..4}.mat` (all 342 metrics/ECG). This proves the headless
  port reproduces MATLAB before any GUI work.
- **Regeneration note:** goldens can be regenerated with more signals/sampling
  rates via `port_feasibility/matlab/gen_goldens.m` **only while the MATLAB trial
  license lasts** — expand golden coverage early if broader validation is wanted
  (current goldens are single-vector / example1-based for several functions).
- **Static gates:** `ruff check`, `ruff format --check`, `mypy` in CI on 3.12/3.13.

## Progress tracking

This file is the living plan. As each stage completes I: update its row in the
status table above, record the actual validation tolerances achieved, and note
any deviation from this plan (e.g. a gotcha discovered, or a function that needed
a different approach). A stage is not marked ✅ until `uv run pytest` is green for
its golden tests.

### Change log
- _(2026-07-04)_ Plan created. Feasibility phase complete; implementation not yet
  started.
- _(2026-07-04)_ **Plan revision — no `compat/` subpackage.** Relaxed the
  "migrate as-is" rule to "port into the natural subpackage; algorithm stays
  equivalent (deviations logged + golden green)". The feasibility `compat/`
  modules now land in `math/`/`signal/` (homes pinned in Stage 2) instead of a
  dedicated bucket; MATLAB-parity quirks are flagged in place via a docstring +
  `# MATLAB-parity` marker (new guiding principle #6). Removed the empty
  `src/braveheart/compat/` folder created in Stage 1 (skeleton is now 8
  subpackages). Rationale: several of these (`deriv5`, `wander_remove`,
  `findpeakswavelet`) are BraveHeart's own domain code, not MATLAB-stdlib shims,
  so a `compat/` name was misleading; the rest have clear homes in `math/`/`signal/`.
- _(2026-07-04)_ **Stage 1 ✅** — uv project + subpackage skeleton + vendored data
  (V2 net + preset CSVs) + golden test harness (`tests/golden.py`, `conftest.py`,
  17 smoke tests). All gates green on 3.12; wheel bundles assets. Deviations logged
  in the Stage 1 section (V2-only net, goldens referenced in place, git init/no
  commits). Next: Stage 2 (migrate `compat/` + Layer-0 math with golden tests).
- _(2026-07-04)_ **Stage 2 ✅** — 12 compat modules + 24 Layer-0 leaf-math functions
  ported into `math/`/`signal/`, all golden-tested (89 tests total, all gates green).
  MODWT consolidated to one canonical implementation. Fresh MATLAB Layer-0 goldens
  captured (`gen_goldens_layer0.m` → `func_goldens_layer0.mat`, R2026a). Achieved
  tolerances + deviations logged in the Stage 2 section. Next: Stage 3 (signal
  processing — `ecgfilter`, `findpeaksecg`, pacing-spike removal, noise; builds on
  these primitives).
- _(2026-07-04)_ **Stage 3 ✅** — signal-processing layer ported into `signal/`
  (`ecgfilter, baseline, ecgpeaks, pacing, noise` + `wander` auto-level branch),
  all golden-tested (112 tests total, all gates green). Functions are pure-array /
  class-decoupled (name-keyed `leads` dicts, 0-based indices); the class glue is
  deferred to Stage 5. New MATLAB goldens captured (`gen_goldens_stage3.m` →
  `func_goldens_stage3.mat`, 91 fields incl. a synthetic paced case). Worst-case
  parity 1.9e-13 (most functions bit-exact / exact index sets). Tolerances +
  deviations (three lead orderings, `wander_remove` 3rd-return semantics, preserved
  quirks) logged in the Stage 3 section. Next: Stage 4 (beat detection & annotation
  — heuristic + NNetV2; builds on `deriv5`/`deriv2nd5` + Stage-3 `qrs_width_est`).
- _(2026-07-04)_ **Stage 4 substaged (4a/4b/4c)** after a feasibility judgement.
  Rationale: it is the largest stage yet (~1,800 lines / 16 functions across two
  independent subsystems), and its golden oracle is mostly uncaptured — only
  `nn_v2_example1.mat` exists, so the heuristic annotator, `find_outliers`, and
  `pvc_stats` need a new `gen_goldens_stage4.m` run **while the MATLAB trial
  license lasts** (live deadline). Split: **4a** NNetV2 path (relocate the already
  machine-precision-validated `nnet_infer.py` → `annotate/nnet.py`; no MATLAB
  dependency; do first); **4b** heuristic annotator (`annoMF`/`autoMFannotate` +
  wave primitives + `energyoff`, default `Tendstr='Energy'` path avoids
  `fminsearch`; `findTGauss` optimizer deferred within the substage); **4c**
  median selection (`medianloc`/`com_or_rpeak`/`median_fit`) + `find_outliers`,
  with `pvc_stats` likely carried into Stage 5 due to `Beats`-class coupling
  (`beatsig`/`beatmatrix`/`norm_corr_matrix`/`rmse_matrix`). Golden prerequisite +
  per-substage gates recorded in the Stage 4 section.
- _(2026-07-04)_ **Stage 4a ✅** — NNetV2 annotation path relocated into
  `annotate/nnet.py` (from feasibility `nnet_infer.py`), house-styled + typed +
  golden-gated (119 tests total, 7 new; all gates green). Fiducials **exact** vs
  `nn_v2_example1.mat`; worst float parity 1.25e-6 (float32 net scores). Reuses the
  ported `resamp_loc`/`resample` primitives; single cached ONNX session via
  `data.net_path()`; typed `NNetV2Annotation` dataclass return; T-peak search made
  MATLAB-faithful (global find, not in-window argmax). Deviations logged in the
  Stage 4a section. Stage-4 status row stays ⬜ until 4b/4c land. Next: **4b** —
  author `gen_goldens_stage4.m` (while the MATLAB trial lasts) then the Energy-path
  heuristic annotator.
- _(2026-07-04)_ **Stage 4b ✅** — heuristic annotator (Energy path) ported into
  `annotate/heuristic.py` (`automf_annotate`/`annomf` + `wave_start2`/`wave_start_pk`/
  `wave_end2`/`wave_end_pk`/`energyoff`), all golden-gated (129 tests total, 10 new;
  all gates green). New MATLAB golden captured (`gen_goldens_stage4.m` →
  `func_goldens_stage4.mat`, 43 fields, R2026a): end-to-end fiducials + per-primitive
  unit goldens on one interior beat. Parity **exact** (`max|Δ| = 0`) for all 8-beat
  Q/QRS/S/T/Tend and every primitive. Functions are pure-array / 0-based (tests
  bridge 1-based goldens with `+1`). The tangent/baseline Tend path
  (`findTGauss`/`findT`/`waveFitGauss`/`fminsearch`, plus `waveEnd`) is deferred —
  `annomf` raises `NotImplementedError` for those methods; to land before any code
  path selects them. Tolerances + deviations logged in the Stage 4b section. Next:
  **4c** — median-beat selection (`medianloc`/`com_or_rpeak`/`median_fit`) +
  `find_outliers`, with `pvc_stats` likely carried into Stage 5.
- _(2026-07-04)_ **Stage 4c ✅ — Stage 4 complete.** Median-beat selection
  (`com_or_rpeak`/`medianloc`/`median_fit` → `annotate/median.py`) + outlier/PVC
  detection (`find_outliers`/`pvc_stats`/`min_qrst_window` → `annotate/outliers.py`)
  ported, all golden-gated (146 tests total, 17 new; all gates green). **`pvc_stats`
  was ported here, NOT deferred** (PLAN option (a)): exploration overturned the
  coupling worry — its `beatsig`/`norm_corr_matrix`/`rmse_matrix` are local
  variables, not `Beats` methods, so it is pure-array (only dep `minQRSTwindow` +
  the ported `norm_corr`). New MATLAB golden captured (`gen_goldens_stage4c.m` →
  `func_goldens_stage4c.mat`, 45 fields, R2026a); parity **exact** (`max|Δ| = 0`)
  for all indices/matrices, `median_fit` corr within 1e-9. `find_outliers` drops
  the unused MATLAB `hz` arg; `com_or_rpeak` carries a flagged 1-based
  `center_of_mass` off-by-one. Only the `Beats`-class glue (shifts, X/Y/Z ≥2/3
  vote, `row4|row1` reduction) remains, for Stage 5. The bigeminy PVC tiebreak /
  NaN-fiducial paths stay flagged + untested (clean-sinus example). Stage-4 status
  row flipped to ✅. Next: **Stage 5** — core data classes (`Annoparams`, `ECG12`,
  `VCG`, `Beats`), which wrap these Stage-4 pure functions.
- _(2026-07-04)_ **Stage 5 ✅ — the OOP spine.** The four value classes
  (`Annoparams`, `ECG12`, `VCG`, `Beats` → `core/`) wire the Stage 2-4 pure
  functions into the object graph, all golden-gated (192 tests total, 46 new; all
  gates green). Value semantics throughout (methods return new instances); leads
  name-keyed to reconcile the three Stage-3 orderings. New MATLAB golden captured
  (`gen_goldens_stage5.m` → `func_goldens_stage5.mat`, 57 fields, R2026a) by
  driving the real MATLAB classes end-to-end on example1. Parity: index outputs
  **exact**; float paths ≤ 2e-13 (Kors/baseline/median **2.2e-16**, filter
  1.9e-13, `pinv` inverse 1.3e-15, spline stretch 2.1e-13, fillmissing ≤2.2e-16).
  Confirmed decisions honoured: fresh golden captured (trial deadline), value
  semantics. Deviations logged in the Stage 5 section (0-based internal indexing
  with flagged 1-based seams at `nnet`/`math.medianbeat`; `VM` recompute
  sentinel + explicit-VM pacer path; `fillmissing`→`interp1d` extrapolate;
  `septum`/V1/MUSE-XML-loaders/`write` deferred). Next: **Stage 6** — GEH &
  morphology metric modules + Quality (consume `VCG`/`Beats`/`ECG12`).
- _(2026-07-04)_ **Stage 6 substaged (6a/6b/6c/6d)** after a feasibility
  judgement. Rationale: it is the largest stage in the plan — ~3,575 lines of
  MATLAB across 20 new functions (four leaf utils already ported in Stage 2),
  roughly double Stage 4, spanning four separable subsystems. Golden oracle is
  **mixed**: the three metric modules (85 GEH + 215 lead-morph + 42 VCG-morph)
  already have goldens for all 4 examples in `pipeline_example{1..4}.mat` (with
  the median-beat + fiducial inputs), so **6a** (GEH + `VCG_Calc`), **6b**
  (VCG-loop morphology — SVD/planarity/TCRT, highest algorithmic risk), and
  **6c** (lead morphology — the 565-line `Lead_Morphology` cluster) need no new
  capture; but **6d** (`Beat_Stats`/`HRV_Calc`/`Quality`/`Qualparams` +
  `NormalVals`/`AbnormalVals`/`normal_ranges` + `module_output`) is uncaptured
  and requires a new `gen_goldens_stage6.m` → `func_goldens_stage6.mat` run
  **while the MATLAB trial license lasts** (live deadline). Do 6a first
  (lowest risk); author the 6d golden capture early since it is independent of
  the port code. Per-substage gates recorded in the Stage 6 section.
- _(2026-07-04)_ **Stage 6a ✅** — GEH + `VCG_Calc` ported into `metrics/`
  (`geh.py` = `geh_calculations`/`GEHResult`; `vcg_calc.py` = `VCGCalc`/`tpeak_loc`),
  golden-gated against `pipeline_example{1..4}.mat` `.geh` (197 tests total, 5 new;
  all gates green). **All 85 metrics × 4 examples reproduce MATLAB with worst-case
  `max|Δ| = 2.8e-14`.** No new MATLAB capture needed (existing pipeline goldens
  carry inputs + outputs). Pure-array `geh_calculations` (1-based `qend`) + a thin
  `VCGCalc.from_beat` wrapper following the Stage-5 seam discipline; `tpeak_loc`
  ported here with its base-sensitive `(S-1)` quirk flagged. `min_max_locs` made
  NaN-aware (`nanargmax`/`nanargmin`) so GEH's `speed_3d[0]=NaN` is skipped like
  MATLAB `max`/`min` (Stage-2 golden stays exact). Tolerances + deviations logged
  in the Stage 6a section. Stage-6 status row stays ⬜ until 6b/6c/6d land. Next:
  **6b** — VCG-loop morphology (SVD/planarity/TCRT; existing golden, highest risk).
- _(2026-07-05)_ **Stage 6b ✅** — VCG-loop morphology ported into
  `metrics/vcg_morphology.py` (`plane_svd`/`PlaneSVDResult`, `svd_twave`, `svd_8lead`,
  `tcrt_width_est`, `tcrt`, `VCGMorphology`), golden-gated (202 tests total, 5 new;
  all gates green). **All 42 metrics × 4 examples reproduce MATLAB with worst-case
  `max|Δ| = 5.7e-14`** (string direction fields exact). **PLAN correction: 6b DID
  need a new MATLAB capture** — `tcrt`/`svd_twave` SVD the median 8-lead ECG, absent
  from `pipeline_example*.mat` (only median VCG stored; 8 leads unrecoverable from a
  3-component VCG). New `gen_goldens_stage6b.m` → `func_goldens_stage6b.mat` (R2026a,
  1×4 struct array) mirrors `gen_goldens.m` PART A and cross-checks the fresh
  `vcg_morph` against the pipeline golden (**max|Δ| = 0**). Key gotcha: `beatmatrix()`
  = `[Q QRS S Tend]`, so `fidpts(4)` is **Tend, not the T peak** (the T loop /
  `svd_twave` window / `tcrt` Toff all use Tend). `plane_svd` uses raw `np.linalg.svd`
  + explicit sign/handedness rules (**not** `svd_canon`, contra the stage hint);
  `polyshape` → shapely `make_valid`; the `tcrt` 1-based off-by-one rebasing + 80 ms
  T-peak offset + hardcoded `cutpt=0.7` preserved and flagged. Tolerances + deviations
  logged in the Stage 6b section. Stage-6 status row stays ⬜ until 6c/6d land. **Note
  for 6c:** `Lead_Morphology` also needs the median 12-lead ECG — reuse the
  `gen_goldens_stage6b.m` capture approach. Next: **6c** — lead morphology.
- _(2026-07-05)_ **Stage 6c ✅** — lead morphology ported into
  `metrics/lead_morphology.py` (`rs_values`, `twave_values`, `LeadMorphology`),
  golden-gated (210 tests total, 8 new; all gates green). **All 215 metrics × 4
  examples reproduce MATLAB with worst-case `max|Δ| = 2.8e-14`** (trapz area fields).
  As the 6b note predicted, a new capture was needed (`gen_goldens_stage6c.m` →
  `func_goldens_stage6c.mat`, R2026a, all 12 median leads + VCG + `endspikes` +
  fiducials + the 215-field `lead_morph`), cross-checking the fresh `lead_morph`
  against the pipeline golden (**max|Δ| = 0**, all 4). **`findpeaks` was extended with
  MATLAB-faithful topographic prominence + half-prominence width + a
  `MinPeakProminence` filter** (`signal/peaks.py`, `@overload`-typed, default-off so
  existing callers/goldens are untouched) — validated **bit-exact** against a direct
  findpeaks w/p golden. `labels()` is faithful to MATLAB at **210** (drops the 5
  meaningless VM fields) while all **215** properties are stored/tested;
  `rs_values`/`twave_values` are 1-based-faithful internally; the two T-loc→ms
  conversion quirks + the per-call try/except→NaN granularity + the `endspike`
  pacing-blank (example 4, `endspikes=26`) are preserved and flagged. Tolerances +
  deviations logged in the Stage 6c section. Stage-6 status row stays ⬜ until 6d
  lands. Next: **6d** — Beat stats + Quality + reference ranges (needs a new
  `gen_goldens_stage6.m` capture; `module_output` dispatcher ties the substages).
- _(2026-07-05)_ **Stage 6d ✅ — Stage 6 complete.** Beat stats (`BeatStats` +
  `HRVCalc` → `metrics/beat_stats.py`), quality (`Quality` → `metrics/quality.py`,
  `Qualparams` → `metrics/qualparams.py`), reference ranges (`normal_ranges`/
  `NormalVals`/`AbnormalVals` → `metrics/normal_vals.py` + a programmatically
  extracted `_normal_ranges_data.py`), and the `module_output` dispatcher
  (`metrics/module_output.py`) ported, all golden-gated (229 tests total, 19 new;
  all gates green). New MATLAB golden captured (`gen_goldens_stage6d.m` →
  `func_goldens_stage6d.mat`, R2026a) by re-running `batch_calc` (which already
  builds `batch_stats`/`quality`) and storing both result structs + every
  reconstruction input, plus a `refdata` struct for the GUI-only reference
  ranges. **Beat_Stats (22 fields) and Quality (18 fields) reproduce MATLAB
  bit-exactly (`max|Δ| = 0`) across all 4 examples** — including the removed-beat
  `RR_n` path (ex 2/3/4) and the logistic `prob_value`; reference ranges ≤2.8e-14,
  `AbnormalVals` exact. Key decisions honoured: fresh golden captured (trial
  deadline), reference ranges included now to close Stage 6 (user choice).
  Deviations logged in the Stage 6d section (`normal_ranges` constants extracted
  not hand-typed; `Qualparams` default `qt=(250,700)` ≠ shipped CSV; vector-valued
  Beat_Stats/HRV fields break the scalar `values()` contract; `Quality.zero()` +
  flag polarity + `vector()` order; `NormalVals` white/bmi arg-order swap;
  `missing_leads` vestigial args dropped + `Mapping` widening). The clean-sinus
  examples leave the Quality out-of-range / NaN-early-out and HRV `≤1`-RR paths
  untested (flagged); `module_output`'s NaN→`allnan` fallback is covered.
  **Stage-6 status row flipped to ✅.** Next: **Stage 7** — IO loaders + format
  registry.
- _(2026-07-05)_ **Stage-6 completion audit + two new stages appended (10, 11).**
  A deep audit (full MATLAB compute-path call-graph trace + a config-selector
  sweep) confirmed Stage 6 is genuinely complete for the headless default path:
  **zero unaccounted-for missing compute functions** (229 pytest green). It also
  surfaced (a) the only *accidental* selectable-but-unported option —
  `Tendstr ∈ {Tangent, Baseline}` (needs `fminsearch`); `median_reanno_method=
  'NNet'` is an intentional V1/FSST drop and `gpu_setting='gpu'` silently runs on
  CPU (numerically identical), so neither is a real gap; (b) a cluster of
  *implemented-but-golden-untested* non-default options (`baseline_flag`
  Tend/Qon/Avg, `origin_flag` Avg/Tend, `align_flag` Rpeak, Dower transform,
  `median_reanno='Std'`); and (c) resilience branches unexercised by the
  clean-sinus examples (`Quality` flags, `pvc_stats` bigeminy, `find_outliers`
  NaN-column, `HRV_Calc` ≤1-RR). Added **Stage 10** (compute-layer: port Tendstr
  Tangent/Baseline + validate the alternative options — do next, independent of
  IO/batch, must precede the Stage-9 GUI dropdowns) and **Stage 11** (abnormal-ECG
  corpus to validate the resilience branches vs a MATLAB batch run — depends on
  Stage 8). Numbered by append; Stages 7–9 keep their numbers so earlier
  references stay valid (see the sequencing note under the status table). Trial
  goldens can be captured any time in the ≈29-day window — no urgency. `median_
  intervals`/`xyz_stats` confirmed GUI-only (Stage 9); `AnnoResult`/`batch_calc`
  confirmed Stage-8 orchestration, not Stage-6 gaps.
- _(2026-07-05)_ **Stage 10a done — Tendstr Tangent/Baseline ported.** The one
  genuinely unported `Annoparams` option is closed: `annomf`'s `NotImplementedError`
  is replaced by a full Energy/Tangent/Baseline dispatch, with `findTGauss`→`findT`→
  `waveEnd` + the generalized-Gaussian fit (`waveFitGauss`, MATLAB `fminsearch` →
  `scipy.optimize.fmin`) ported into `annotate/heuristic.py`. New golden
  `gen_goldens_stage10a.m` → `func_goldens_stage10a.mat` (R2026a, 32 fields) +
  `func_goldens_stage10a` fixture + `tests/annotate/test_tend_gauss.py` (15 golden
  tests). **Both methods reproduce MATLAB bit-exactly (`max|Δ| = 0`)** — end-to-end
  fiducials and all primitives — despite the optimizer seam (the plan budgeted
  ≤1 sample; `TOL=1` kept as headroom on the two T-ends). Energy default unchanged;
  244 tests green, mypy/ruff clean. Details + deviations in the Stage 10a section.
  **Stage-10 status row → 🟨** (10b, the alternative-option validation, remains).
- _(2026-07-05)_ **Stage 10b done — alternative options validated; Stage 10
  complete.** The five non-default `Annoparams` options that every example ECG
  left unexercised are now golden-tested against MATLAB: `baseline_flag ∈
  {Tend,Qon,Avg}` (GEH + lead-morph), `origin_flag ∈ {Avg,Tend}` (GEH),
  `transform_matrix_str='Dower'` (`VCG.from_ecg`), `median_reanno_method='Std'`
  (heuristic median re-annotation), `align_flag='Rpeak'` (`Beats.medianloc`).
  **Validation-only — no `src/` change:** the audit's claim that every branch was
  already implemented held. New `gen_goldens_stage10b.m` → `func_goldens_stage10b.mat`
  (R2026a, 1×4 `data` array) + `func_goldens_stage10b` fixture +
  `tests/pipeline/test_stage10b.py` (45 golden tests). Parity across all 4 examples:
  metrics ≤ **8.5e-14** (GEH/lead-morph), Dower **4.4e-16**, Std + Rpeak indices
  **exact (0)**. Key seam: `batch_calc.m:290` pre-scales `STend` before the Std
  single-beat reanno — the golden stores `std_stend` and the test passes it in.
  289 tests green, mypy (53 files) / ruff clean. Details in the Stage 10b section.
  **Stage-10 status row → ✅** (both substages green).
- _(2026-07-05)_ **Stage 7 substaged (7a/7b) + GE MUSE XML promoted into the first
  pass.** A feasibility judgement + a scope-contradiction fix. Judgement: the
  loader code is light, but the binding cost is validation fixtures — only MUSE
  XML has both real example files and an existing golden (`func_goldens_stage3.mat`
  already stores the MATLAB-decoded `raw_leads` 12×5000 for `example1.xml`),
  whereas the other six in-scope formats have no sample file and no golden, so each
  needs a fabricated/round-tripped fixture or a fresh capture — too much per-format
  fixture work for one session. Split along that fault line: **7a** = format
  registry/dispatch (`ECG12.from_file`) + `load_musexml` + the two trivial
  no-dependency loaders (`braveheart_mat`, `unformatted`), validatable against
  `raw_leads` with **zero new MATLAB capture**; **7b** = the fixture-hungry
  tabular + EDF loaders (`generic_csv`(+params), `physionet_csv`, `load_ecg`
  BIDMC/rdsamp, `edf` via pyedflib). Contradiction fixed: the original Stage 7 said
  "validate against the `Example ECGs/`" yet **deferred MUSE**, the only format
  those four files use — so as written it had nothing real to validate against.
  Promoting MUSE (7a) makes it the linchpin that unlocks the Stage-8 full-pipeline
  golden diff and the Stage-11 corpus. Explicitly scoped **out**: XML
  demographics/metadata (`read_xml_metadata`/`xml_demographics`, 831 lines → folds
  into Stage 8 batch columns / Stage 9 GUI) and `ECG12.write` writers (Stage-5
  deferral stands). Stage-7 status row annotated "substaged 7a/7b" (stays ⬜).
  **Added a sample-file sourcing policy:** for every format ported, download one
  small freely/openly-licensed real sample ECG from the internet into
  `tests/io/samples/<format>/` with a `PROVENANCE.md` (source URL + license, must
  permit redistribution — prefer PhysioNet/CC0), falling back to a fabricated
  fixture only when no redistributable real sample exists. Real files exercise the
  header/encoding/lead-name quirks fabricated ones miss. No code yet — planning only.
- _(2026-07-05)_ **Stage 7a done — MUSE XML + native/text loaders + registry.** The
  linchpin substage that unlocks full-pipeline golden testing from real files: all four
  `Example ECGs/` are MUSE XML, now loadable headless. `io/registry.py` (`FormatSpec` +
  `REGISTRY` + `load`), `io/loaders/{musexml,braveheart_mat,unformatted}.py`, and
  `ECG12.from_file(filename, format=None)` (optional extension autodetect) land. **MUSE
  `example1.xml` reproduces `func_goldens_stage3.mat::raw_leads` bit-exactly
  (`max|Δ| = 0`)** with zero new MATLAB capture; the two native loaders round-trip
  golden-derived fixtures; 302 tests green (13 new in `tests/io/`), mypy (58 files) /
  ruff clean. Two user decisions honoured: per-loader hardcoded format metadata (no
  runtime CSV parse; `ecg_formats.csv` kept as the GUI/deferred catalog) and
  optional-format autodetect. Details + deviations in the Stage 7a section.
  **Stage-7 status row → 🟨** (7b, the fixture-hungry tabular/EDF loaders, remains).
- _(2026-07-05)_ **Stage 7b done — tabular + EDF loaders; Stage 7 complete.** The four
  fixture-hungry loaders land: `io/loaders/{generic_csv,physionet_csv,bidmc,edf}.py`
  + `io/limb_reconstruct.py` (the 60-rule `reconstruct_limb_leads` port), registered
  in `io/registry.py`. Each round-trips a fixture built from the golden lead set
  (`generic_csv`/`bidmc`/`rdsamp` at ≤1e-12, `physionet_csv` ≤1e-6, `edf` within the
  16-bit digital step); a `generic_csv` fixture also drives cleanly through the
  Stage-5 `ECG12 → VCG → peaks` spine. 317 tests green (15 new), mypy (63 files) /
  ruff clean. Two user decisions honoured: **no pandas** (stdlib `csv` +
  `numpy.genfromtxt`; only new dep `pyedflib`, already vendored) and **fabricated
  round-trip fixtures** as the guaranteed-offline validation (no redistributable real
  sample sourced in-sandbox; `PROVENANCE.md` records the fallback per format). Notable
  faithful details: adding these loaders makes `.csv`/`.txt` autodetect ambiguous
  (explicit `format=` now required, as in MATLAB); the upstream `bidmc_txt` vs
  `bidmc_format` string mismatch is resolved in the `load_bidmc` wrapper; `rdsamp` is
  ported but unregistered (no catalog id) with its VM/X/Y/Z dropped. **Stage-7 status
  row → ✅** — the IO first pass is complete; Stage 8 (`batch_calc` + CLI) is next.
- _(2026-07-05)_ **Stage 8 substaged (8a/8b)** after a feasibility audit. Rationale:
  Stage 8 is *low algorithmic risk* — `batch_calc`'s compute core (`batch_calc.m:58–342`)
  is pure orchestration of already-ported, golden-tested units, and half the file
  (`345–507`) is `save_figures` plotting deferred to Stage 9 — but *broad in new
  surface* (orchestrator + `braveheart_batch` runner + `AnnoResult` + CLI +
  CSV/XLSX serialization + `errors`/`check_ecg_list` side files + `.anno` sidecar +
  `save_data`) and it carries a **new-golden dependency**: the existing
  `pipeline_example{1..4}.mat` carry the median beat + fiducials + 3 metric structs
  but **none** of the batchout scalars `AnnoResult` needs (`noise`, `hr_orig`,
  `NQRS_orig`, `correlation_test`, `beat_stats`, `quality.*`, `num_*_removed`,
  `lead_ispaced`). Split: **8a** = `batch_calc` orchestrator, validated raw→median→
  metrics against the *existing* pipeline goldens (no new MATLAB) — the true
  headless integration milestone; **8b** = batch runner + `AnnoResult` + CLI +
  serialization, gated on a new `gen_goldens_stage8.m` capture (batchout scalars +
  full `AnnoResult` row/header) to be authored early while the R2026a trial lasts.
  Mirrors the Stage-4/6/7 precedent (substage when new glue meets a new golden
  capture). Confirmed no algorithmic blocker: every `batch_calc` dependency is
  ported + green, the `.cells()`/`.labels()` export machinery already exists on all
  9 metric/core classes, and the io format→extension registry (Stage 7) is done.
- _(2026-07-05)_ **Stage 8a ✅** — `pipeline/batch_calc.py` orchestrator + 16 golden
  tests. Runs the full raw→median chain end-to-end from the raw MUSE-XML examples
  and reproduces `pipeline_example{1..4}.mat`: median beat 2.3e-13, fiducials exact,
  the 3 metric structs (via `module_output`) 8e-11/1.9e-10/3.5e-11 (all gate 1e-9).
  333 tests green, mypy strict clean. Two seams closed during wiring: `Beats.delete`
  takes indices not a boolean mask (convert with `np.flatnonzero`), and the
  Stage-6c-deferred endspikes 0↔1-based convention (`LeadMorphology.from_beat` now
  lifts the 0-based `VCG.endspikes` with `+1`; 6c/10b tests feed the 0-based value,
  goldens unchanged). Next: **Stage 8b** (batch runner + `AnnoResult` + CLI), gated
  on the new `gen_goldens_stage8.m` capture — author it while the R2026a trial lasts.
- _(2026-07-05)_ **Stage 8b ✅ → Stage 8 complete.** Batch runner (`pipeline/batch.py`
  `run_batch`), `AnnoResult` row/header assembler (`pipeline/annoresult.py`), CSV
  serialization (`pipeline/serialize.py`), and the `braveheart batch`/`analyze` CLI
  (`cli.py`). New golden `func_goldens_stage8.mat` (batchout scalars + 438-col
  header). 364 tests green, mypy strict, ruff clean. **Correction to the 8a-substage
  note above:** the `.cells()` export machinery was **not** already ported — only
  `labels()`+`values()` existed, so Stage 8b added MATLAB-faithful `cells()` to
  `VCGCalc`/`BeatStats`/`Beats`/`VCGMorphology`/`LeadMorphology` + a shared
  `format_cell_numeric` in `core/_export.py`. User-confirmed scope: **CSV-only**
  (XLSX deferred, `NotImplementedError`) and **numeric/structural parity** (not
  byte-exact `num2str` text). `parfor`→`ProcessPoolExecutor(spawn)` (ONNX/fork
  deadlock avoidance; serial default). The golden surfaced that **example4 exercises
  the legacy width-filter pacing branch** (`pacing_detected=1`) — previously assumed
  untested on the example corpus.
- _(2026-07-05)_ **Test-data consolidation.** Scattered test artifacts collapsed into
  a single self-contained `tests/data/` tree: `goldens/` (20 `.mat` — **moved** from
  `port_feasibility/reference/`, which is now removed), `ecg/muse/example{1..4}.xml`
  (**copied** from the read-only `original/` submodule), and `ecg/edf/` (the 4
  Stage-11 resilience EDFs — **copied** from `_temp_test_batch/`; the full 163 MB
  corpus stays untracked). Path constants centralized in `tests/golden.py`
  (`GOLDENS_DIR`/`MUSE_DIR`/`EDF_DIR`); consumers repointed (`conftest.py`, the 5 MUSE
  tests, `test_stage11.py`). Side effect: `test_stage11.py` now **runs** instead of
  skipping (its EDFs are vendored). Provenance moved to `tests/data/PROVENANCE.md`;
  `CLAUDE.md` updated. No behavior/parity change — all tolerances unchanged.
- _(2026-07-05)_ **CLI parameter customization + difference docs.** Added
  `--annoparams` / `--qualparams` (custom parameter CSVs) to both `analyze` and
  `batch` subcommands (`cli.py`), wiring the already-existing `Annoparams.from_csv` /
  `Qualparams.from_csv` / `run_batch(aps=, qps=)` into the CLI. Precedence: a
  co-located `<basename>.anno` sidecar **always overrides** `--annoparams` — the
  per-file sidecar logic was extracted into `resolve_file_annoparams` in
  `pipeline/batch.py` (behavior-preserving refactor of `_process_file`) and reused by
  `analyze`, which now also honors `.anno` sidecars (previously ignored). New
  `tests/test_cli.py` (8 tests: `--annoparams`/`--qualparams` effect, sidecar-wins
  precedence for both subcommands, bad-path exit 2). No numeric/parity change — all
  goldens unchanged. The `batch` CLI now defaults `--workers` to
  `detect_num_cores()` (all cores) instead of serial, matching MATLAB's
  `num_par_workers = Inf` (`run_batch`'s library default stays `workers=1`). Also
  added `doc/DIFFERENCES.md` (user-visible differences vs MATLAB — dropped NNet
  V1/FSST, the new CLI features, `Qualparams` `qt` quirk, CSV number formatting) and
  `doc/PARITY.md` (numeric-swap + tolerance + preserved-quirk ledger); scoped to real
  differences, excluding still-planned roadmap gaps.

- _(2026-07-05)_ **Short-signal wavelet-level auto-adjust (CLI robustness).**
  `ECG12.filter` (`core/ecg12.py`) no longer raises when `wavelet_level_highpass`
  exceeds the max feasible decomposition level for a short recording (e.g. a brief
  200 Hz EDF run with default level 10). It now clamps to the largest feasible
  level and emits a `FilterLevelAdjustedWarning`, letting the file process instead
  of erroring out. The binding ceiling is `wander_remove`'s mirrored
  `wmaxlev(3·L, name)` (leads are reflect-padded to 3× length), which is stricter
  than the old `floor(log2(L))` guard. For 200 Hz N≈2000 files this lands on level
  9 — exactly MATLAB's `findHighpassLvl(0.25, 200)` and the Stage 11 golden level —
  so the CLI-with-defaults path converges on the validated level. **Divergence from
  MATLAB**, which hard-errors here (logged in `doc/DIFFERENCES.md`); no golden
  change (the validated corpus/goldens run at feasible levels, never triggering the
  clamp). New `tests/core/test_ecg12_filter_autoadjust.py`; obsolete
  `test_filter_guard_raises` removed. 436 tests green.
