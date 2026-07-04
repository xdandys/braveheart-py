"""MATLAB-compatible ``quantile`` / ``prctile`` / ``median(...,'omitnan')``.

Replicates the Statistics-Toolbox quantile family used throughout BraveHeart
(e.g. ``original/Beat_Stats.m``, ``original/baseline_voltage.m``).

MATLAB algorithm: sort the non-NaN data, assign each order statistic the
**Hazen** plotting position ``pk = (k - 0.5) / n`` (``numpy`` ``method='hazen'``,
alpha=beta=0.5), linearly interpolate, and clamp outside the data range. The one
non-obvious case is ``quantile(x, N)`` with a *scalar integer* N: it returns N
quantiles at the cumulative probabilities ``(1:N)/(N+1)`` (verified against the
golden).
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt


def matlab_quantile(x: npt.ArrayLike, p: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """MATLAB ``quantile(x, p)`` (NaNs ignored).

    If ``p`` is a scalar integer ``N >= 1``, returns N quantiles at cumulative
    probabilities ``(1:N)/(N+1)``. Otherwise ``p`` is treated as an array of
    probabilities in ``[0, 1]``.
    """
    # MATLAB-parity: do not change without re-running the golden
    data = np.asarray(x, dtype=float)
    data = data[~np.isnan(data)]
    p_arr = np.asarray(p)
    if p_arr.ndim == 0 and np.issubdtype(p_arr.dtype, np.integer):
        n = int(p_arr)
        probs = np.arange(1, n + 1) / (n + 1)
        return np.asarray(np.quantile(data, probs, method="hazen"), dtype=np.float64)
    probs = p_arr.astype(float)
    return np.asarray(np.quantile(data, probs, method="hazen"), dtype=np.float64)


def matlab_prctile(x: npt.ArrayLike, p: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """MATLAB ``prctile(x, p)`` with ``p`` given in percent (0..100)."""
    data = np.asarray(x, dtype=float)
    data = data[~np.isnan(data)]
    probs = np.asarray(p, dtype=float) / 100.0
    return np.asarray(np.quantile(data, probs, method="hazen"), dtype=np.float64)


def matlab_median_omitnan(x: npt.ArrayLike) -> float:
    """MATLAB ``median(x, 'omitnan')``."""
    return float(np.nanmedian(np.asarray(x, dtype=float)))
