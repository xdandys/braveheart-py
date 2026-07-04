"""MATLAB-compatible quantile / prctile / median (omitnan).

Replicates MATLAB's ``quantile``, ``prctile`` and ``median(...,'omitnan')``
as used throughout Braveheart (e.g. original/Beat_Stats.m:86-96 median,
original/baseline_voltage.m:36 median, and prctile/quantile usages).

MATLAB algorithm (Statistics Toolbox):
  * Sort the (non-NaN) data x(1..n).
  * Assign each order statistic the "Hazen" plotting position
        pk = (k - 0.5) / n            (numpy method='hazen', alpha=beta=0.5)
  * Linearly interpolate between the pk; clamp to x(1) / x(n) outside.
  This is exactly numpy.quantile(..., method='hazen').

  * prctile(x, P) with P in percent -> probabilities P/100, Hazen interp.
  * quantile(x, p) with a probability VECTOR p -> Hazen interp directly.
  * quantile(x, N) with a scalar integer N -> N evenly spaced quantiles at
    the cumulative probabilities (1:N)/(N+1), then Hazen interp.
    (This (1:N)/(N+1) grid is the non-obvious part; verified against golden.)

  * median with 'omitnan' == numpy.nanmedian (Hazen midpoint average).

Verified against reference/func_goldens.mat (real ECG vm from example1.xml):
  quantile(vm,100)   max|Δ| = 4.4e-16
  prctile(vm,[25 75])max|Δ| = 0.0
  median(vm,'omitnan')max|Δ| = 0.0
"""

import numpy as np


def matlab_quantile(x, p):
    """MATLAB ``quantile(x, p)``.

    Parameters
    ----------
    x : array_like
        Data (NaNs are ignored, matching MATLAB).
    p : int or array_like
        If a scalar integer N (>=1), returns N quantiles at cumulative
        probabilities (1:N)/(N+1). Otherwise treated as an array of
        probabilities in [0, 1].
    """
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    p_arr = np.asarray(p)
    if p_arr.ndim == 0 and np.issubdtype(p_arr.dtype, np.integer):
        n = int(p_arr)
        probs = np.arange(1, n + 1) / (n + 1)
        return np.quantile(x, probs, method="hazen")
    probs = p_arr.astype(float)
    return np.quantile(x, probs, method="hazen")


def matlab_prctile(x, p):
    """MATLAB ``prctile(x, p)`` with p given in percent (0..100)."""
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    probs = np.asarray(p, dtype=float) / 100.0
    return np.quantile(x, probs, method="hazen")


def matlab_median_omitnan(x):
    """MATLAB ``median(x, 'omitnan')``."""
    return np.nanmedian(np.asarray(x, dtype=float))


def validate():
    from scipy.io import loadmat
    import os

    ref = os.path.join(
        os.path.dirname(__file__), "..", "..", "reference", "func_goldens.mat"
    )
    m = loadmat(ref, squeeze_me=True)
    vm = m["vm"]

    q100 = matlab_quantile(vm, 100)
    e1 = np.max(np.abs(q100 - m["quantile_100"]))
    print("quantile(vm,100)      max|Δ| = %.3e" % e1)

    p2575 = matlab_prctile(vm, [25, 75])
    e2 = np.max(np.abs(p2575 - m["prctile_25_75"]))
    print("prctile(vm,[25 75])   max|Δ| = %.3e" % e2)

    med = matlab_median_omitnan(vm)
    e3 = abs(med - m["median_omitnan"])
    print("median(vm,'omitnan')  max|Δ| = %.3e" % e3)

    return max(e1, e2, e3)


if __name__ == "__main__":
    validate()
