# Numerical parity ledger

> **Upstream parity: MATLAB BraveHeart v1.8.2.** This is the release the port is
> validated against; it is exposed as `braveheart.__upstream_version__` and stamped
> into every result's `version` column. Parity is inherently version-specific — when
> this pointer moves, this ledger is re-verified. See the "Versioning" section in
> [`README.md`](../README.md) for how the port and upstream version axes relate.
> The golden vectors themselves were generated with MATLAB **1.8.1** — see the
> "Upstream 1.8.1 → 1.8.2 delta" section for why they remain exact oracles.

This document records the **numeric machinery** that keeps the port's outputs equal
to MATLAB BraveHeart: MATLAB/toolbox functions swapped for Python equivalents, the
tolerances achieved against the MATLAB goldens, and the low-level MATLAB quirks
reproduced on purpose.

The source of truth is the golden regression suite (`tests/`, oracle vectors under
`tests/data/goldens/`, regenerable from MATLAB only). Every ported unit carries a
test comparing it to its MATLAB golden at a documented `max|Δ|`. For the *behavioral*
differences (features, design, dropped support), see [`DIFFERENCES.md`](DIFFERENCES.md).

---

## Library swaps (verified equivalent)

Each MATLAB/toolbox call was replaced by a pure numpy/scipy/pywt implementation and
validated against a golden:

| MATLAB | Port | Notes |
|---|---|---|
| `polyshape` area/perimeter | shapely `make_valid` | VCG-loop self-intersection repair; equals shoelace on clean loops (~1e-15) |
| `fminsearch` | `scipy.optimize.fmin` (Nelder–Mead) | Tangent/Baseline Tend Gaussian fit; replicates the Lagarias initial simplex + tolerances (bit-exact after `round`) |
| `modwt` (Wavelet TB) | pywt reconstruction filters, reversed & scaled `1/√2` | pywt has no MODWT; wrong scaling → error ~11 vs ~4e-16 |
| `wden('mln', …)` | numpy + undocumented MODWT→DWT rescale `2^-(j-1)/2` | derived from the golden (corr 1.0) |
| `resample` | Kaiser-FIR / `resample_poly` | one flagged caveat: NNetV2 resampling for `hz != 500` is untested by the 500 Hz golden |
| VCG↔ECG inverse | `numpy.linalg.pinv(M)` | `# MATLAB-parity: pinv, not a linear solve` (`core/vcg.py`) |
| `trapz` | `numpy.trapezoid` | numpy 2.5 removed `trapz` |
| loop-plane SVD | raw `numpy.linalg.svd` + explicit sign/handedness rules | `plane_svd`/`svd_8lead`/`svd_twave` use MATLAB's sign conventions, not the shared `svd_canon` |

## Tolerances achieved

- **Bit-exact (`max|Δ| = 0`):** `deriv5`/`deriv2nd5`, `medfilt1`, `findpeaks` index
  set, `findpeakswavelet` QRS, MUSE `example1` decode, most fiducial indices,
  Beat_Stats & Quality fields, Tangent/Baseline Tend, `median_reanno='Std'` and
  `align_flag='Rpeak'` indices.
- **Machine precision (2e-16 – 3e-15):** spline interpolation, Kors/Dower transform,
  `matlab_quantile`, `pinv` inverse, `svd_canon`.
- **FFT round-off (~1e-12 – 1e-13):** `wden`, `ecgfilter`, spline stretch.
- **Metric modules:** ~1e-14 fed the golden median; **~1e-10 when the median is
  produced end-to-end** through the full filter/annotate chain (expected drift,
  documented).
- **float32 ONNX net:** scores/`sum_se` ~1e-6 (the net emits float32).
- **Full 3198-file real EDF corpus:** scalar `max|Δ| = 1.6e-8`; loop-normal vectors
  ≤ 1.7e-10; 0 NaN-position and 0 string mismatches ("CLEAN — full parity").
- **Full 200-record LUDB corpus (WFDB, 500 Hz):** fed byte-identical signals to
  both engines via the shared `braveheart_mat` format; identical 437-column header,
  identical processed/flagged/error counts (200 / 44 / 1, same failing record).
  Of 416 numeric columns: 140 bit-exact, 274 ≤ ~1e-10 (end-to-end fp drift), 2 in
  the float32-net band (`sum_se` `max|Δ| = 1.8e-5`); **0 large divergences**, worst
  numeric `max|Δ| = 4.2e-9` (an angle in degrees). Loop-normal vectors ≤ 1e-13.
- **Lossy by construction:** the EDF loader round-trips through 16-bit digital
  quantization (compared within one quantization step, not `max|Δ| = 0`);
  `physionet_csv` fixtures ≤ 1e-6 (10 significant figures stored).

## MATLAB quirks preserved on purpose

Reproduced deliberately so the numbers match; all flagged in-code with
`# MATLAB-parity`:

- **Rounding:** round-half-away-from-zero (`matlab_round`) at every fiducial
  sample-conversion and tie/baseline index — **not** Python banker's rounding.
- **1-based fiducial seams:** center-of-mass R-peak (`com − 1 + start`), NNet
  fiducial `+1` offsets, `mean_vector`/`medianbeat` `+start-1+B`, TCRT/`svd_8lead`
  kept 1-based internally, `energyoff` window convention, `Beats.cells()` lifting
  index fields 0→1-based on export.
- **`fidpts(4) = Tend`, not the T peak** — the T-loop / `svd_twave` window / TCRT
  Toff all use Tend; `beats.T` (T peak) is unused by VCG morphology.
- **`findpeaks` semantics:** greedy-by-height removal, topographic prominence,
  half-prominence width, and `MinPeakProminence`-before-`MinPeakDistance` ordering.
- **NaN-aware extrema:** `argmax`/`argmin` → `nanargmax`/`nanargmin` so GEH skips a
  leading `NaN` speed sample like MATLAB `max`/`min`.
- **Statistical quirks:** Hazen quantile / `prctile`; `quantile(x,100)` evaluated at
  `(1:N)/(N+1)`; not-a-knot spline BC; `filtfilt` `padlen=3*(nfilt-1)`,
  `padtype='odd'`; `std` of one observation = 0 (not NaN).
- **Resilience on degenerate input** (return finite/NaN instead of raising, matching
  MATLAB): `conv 'same'` length, `deriv5` on `N<5` → all-NaN, all-NaN argmax → index
  0, empty-slice `max([])` → NaN, flat-QRS `0/0` → NaN via numpy, HRV on ≤1 RR →
  empty cell (`''`) kept distinct from a real NaN.

See the in-code `# MATLAB-parity` markers for the exhaustive, file-and-line-referenced
list.

## Upstream 1.8.1 → 1.8.2 delta

The port adopted MATLAB BraveHeart **1.8.2** (upstream tag `v1.8.2`, one commit
over `v1.8.1`) by code review of the upstream diff. The MATLAB trial license
expired before the release, so **all goldens remain the 1.8.1-generated set and
cannot be regenerated**. Each 1.8.2 change is therefore either proven a no-op on
the golden inputs or bridged in the tests so every golden comparison keeps its
original tolerance and stays anchored to MATLAB truth:

- **`viterbiDecode.m` 3-state → 4-state** (`annotate/nnet.py:viterbi_decode`).
  The expanded pre/QRS/T/post state machine is non-cyclic: at most one QRS→T pass,
  everything after the T wave decodes as baseline. Verified **bit-identical** path
  and flag on the `nn_v2_example1.mat` golden scores (clean signals decode the
  same); the behavioral delta on noisy signals is pinned by first-principles unit
  tests (`tests/annotate/test_nnet.py`). On the two abnormal-EDF integration
  records the new decoder *rescues* the median-beat annotation that 1.8.1 NaN'd;
  those parity tests run with the reference 1.8.1 decoder injected
  (`tests/pipeline/anchor_bridge.viterbi_decode_3state_181`) and the production
  1.8.2 outcome is pinned port-side in
  `tests/pipeline/test_stage11_abnormal.py::test_v182_median_annotation_pin`.

- **`batch_calc.m` baseline-anchor swap** (`pipeline/batch_calc.py`): the 12-lead
  `baseline_shift_hfs` now anchors on the filtered-VCG R peaks (`qrs2`); upstream
  deleted the legacy raw-signal peak pass. The swap changes each 12-lead by an
  *exact per-lead constant* (the difference of the two shift estimates), which
  passes through the median-beat construction unchanged — the tests add it back
  (`tests/pipeline/anchor_bridge.median_12l_as_181`) and keep their 1e-9 gates.
  Measured anchor deltas: **0** on examples 1/3/4, **≤ 9.2e-4 mV** on example 2
  (last raw R peak 1 sample earlier), **up to 2.35 mV** on the pathological
  133530 EDF — whose raw-signal detection found only 2 of 8 beats, i.e. exactly
  the broken-baseline failure mode upstream fixed. Only the CSV plumbing smoke
  test (`tests/pipeline/test_batch.py`) uses a measured 1e-3 bound for three
  12L-derived columns instead of the bridge.

- **`find_outliers.m` second output `modz_matrix`** (`annotate/outliers.py`):
  purely additive (the raw modified Z scores next to the thresholded flags); the
  flag matrix and all 1.8.1 goldens are untouched. The NaN-column forcing loop
  touches only the flag matrix, and a NaN feature (or a constant one — MAD 0,
  `0/0 = NaN`, matching MATLAB) yields an all-NaN mod-Z row.

- **`findpeakswavelet.m` `ll(ll<0)` → `ll(ll<=0)`** (crash fix for a peak within
  100 ms of the signal start): **no-op for the port** — `signal/findpeakswavelet.py`
  already clamps with 0-based `max(0, pk - w)`, which is the fixed semantics. The
  boundary behavior is pinned by a unit test.

- **GUI / cosmetic**: the outlier-figure mod-Z toggle is ported as a right-click
  action (`gui/plots/outlier_diag.py`); the MATLAB debug-scores figure
  (`plot_scores`) remains unported (see `DIFFERENCES.md`); upstream's error-message
  and waitbar text tweaks have no port counterpart (the port's loader raises its
  own richer messages).
