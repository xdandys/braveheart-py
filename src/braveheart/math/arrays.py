"""Generic array helpers used for filtering edge effects (MATLAB parity).

Ports ``original/mirror.m`` and ``original/middlethird.m``. ``mirror`` reflect-
pads a vector to triple length for edge-effect-free filtering; ``middlethird``
extracts the central third back out (its inverse).
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt


def mirror(a: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """``[flip(A) A flip(A)]`` — reflect-pad a vector to 3x its length."""
    arr = np.asarray(a, dtype=float).ravel()
    return np.concatenate([arr[::-1], arr, arr[::-1]])


def middlethird(a: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """Return the central third of a vector (inverse of :func:`mirror`)."""
    arr = np.asarray(a).ravel()
    n = arr.size
    if n % 3 != 0:
        raise ValueError(f"middlethird on wrong size: {n}")
    return arr[n // 3 : 2 * n // 3].copy()
