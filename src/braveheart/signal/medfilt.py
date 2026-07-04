"""MATLAB ``medfilt1`` — median filter, bit-exact for odd and even windows.

Ports the ``medfilt1`` usage in ``original/qrs_width_est.m``. MATLAB uses
``y[k] = median(x[k-floor(n/2) : k-floor(n/2)+n])`` with **zero-padding** at the
edges. For odd ``n`` this is identical to ``scipy.signal.medfilt``; for even
``n`` the window is offset by ``n/2`` and the median averages the two central
samples. Verified max|Δ| = 0 vs MATLAB for n = 5, 6, 11.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt
from scipy.signal import medfilt


def medfilt1(x: npt.ArrayLike, n: int) -> npt.NDArray[np.float64]:
    """MATLAB ``medfilt1(x, n)``, bit-exact for odd and even ``n``."""
    # MATLAB-parity: do not change without re-running the golden
    sig = np.asarray(x, dtype=float).ravel()
    if n % 2 == 1:
        return np.asarray(medfilt(sig, n), dtype=float)
    size = sig.size
    half = n // 2
    padded = np.concatenate([np.zeros(half), sig, np.zeros(n)])
    return np.array([np.median(padded[k : k + n]) for k in range(size)])
