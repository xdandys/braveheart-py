# Numerical parity ledger

> **Upstream parity: MATLAB BraveHeart v1.8.1.** This is the release the port is
> validated against; it is exposed as `braveheart.__upstream_version__` and stamped
> into every result's `version` column. Parity is inherently version-specific — when
> this pointer moves, this ledger is re-verified. See the "Versioning" section in
> [`README.md`](../README.md) for how the port and upstream version axes relate.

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
