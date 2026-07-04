"""Loop-length, correlation, resampling-index and median-beat leaves (MATLAB parity).

Ports ``original/curve_length.m``, ``original/norm_corr.m``,
``original/resamp_loc.m`` and ``original/medianbeat.m``. Sample-index arguments
are 1-based, as in MATLAB.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

from braveheart.math.rounding import matlab_round


def curve_length(
    x: npt.ArrayLike,
    y: npt.ArrayLike,
    z: npt.ArrayLike,
    beg_pt: int,
    end_pt: int,
) -> float:
    """Arc length of a VCG loop between 1-based samples ``beg_pt..end_pt`` (inclusive).

    Sums the Euclidean distances between consecutive points (``curve_length.m``).
    """
    xa = np.asarray(x, dtype=float).ravel()[beg_pt - 1 : end_pt]
    ya = np.asarray(y, dtype=float).ravel()[beg_pt - 1 : end_pt]
    za = np.asarray(z, dtype=float).ravel()[beg_pt - 1 : end_pt]
    seg = np.sqrt(np.diff(xa) ** 2 + np.diff(ya) ** 2 + np.diff(za) ** 2)
    return float(np.sum(seg))


def norm_corr(a: npt.ArrayLike, b: npt.ArrayLike) -> float:
    """Normalized cross-correlation (cosine similarity) of two beats (``norm_corr.m``).

    Truncates the longer signal to the shorter, symmetrically strips leading/
    trailing NaNs from both, then ``sum(a*b) / sqrt(sum(a^2) * sum(b^2))``.
    Returns NaN if either input is empty or entirely NaN.
    """
    # MATLAB-parity: do not change without re-running the golden
    a_arr = np.asarray(a, dtype=float).ravel()
    b_arr = np.asarray(b, dtype=float).ravel()
    if a_arr.size == 0 or b_arr.size == 0:
        return float("nan")
    if np.all(np.isnan(a_arr)) or np.all(np.isnan(b_arr)):
        return float("nan")

    # truncate the longer signal to the shorter length (drop the tail)
    length = min(a_arr.size, b_arr.size)
    a_arr = a_arr[:length]
    b_arr = b_arr[:length]

    # cut out NaNs (only an issue for first/last beats), keeping lengths aligned
    if np.isnan(a_arr[0]):
        num = int(np.sum(np.isnan(a_arr)))
        a_arr, b_arr = a_arr[num:], b_arr[num:]
    if a_arr.size and np.isnan(a_arr[-1]):
        num = int(np.sum(np.isnan(a_arr)))
        a_arr, b_arr = a_arr[: a_arr.size - (num + 1)], b_arr[: b_arr.size - (num + 1)]
    if a_arr.size and np.isnan(b_arr[0]):
        num = int(np.sum(np.isnan(b_arr)))
        a_arr, b_arr = a_arr[num:], b_arr[num:]
    if b_arr.size and np.isnan(b_arr[-1]):
        num = int(np.sum(np.isnan(b_arr)))
        a_arr, b_arr = a_arr[: a_arr.size - (num + 1)], b_arr[: b_arr.size - (num + 1)]

    denom = np.sqrt(np.sum(a_arr**2) * np.sum(b_arr**2))
    return float(np.sum(a_arr * b_arr) / denom)


def resamp_loc(fa: float, f0: float, sa: float) -> float:
    """Map a 1-based fiducial index between sample rates (``resamp_loc.m``).

    ``fa`` = annotated rate (usually 500 Hz), ``f0`` = original rate, ``sa`` =
    1-based index in the annotated signal. Returns a 1-based index in the target
    signal, or NaN for NaN/empty input.
    """
    # MATLAB-parity: round-half-away-from-zero; do not change without golden
    sa_arr = np.asarray(sa, dtype=float).ravel()
    if sa_arr.size == 0 or np.isnan(sa_arr).any():
        return float("nan")
    da = (float(sa_arr[0]) - 1.0) / fa  # distance (s) to the point, 1-based
    return float(matlab_round(f0 * da) + 1)


def medianbeat(
    signal: npt.ArrayLike, startb: npt.ArrayLike, endb: npt.ArrayLike
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """Build the per-beat matrix and its omitnan median beat (``medianbeat.m``).

    ``startb``/``endb`` are 1-based start/end sample indices per beat. Beats that
    overrun the signal end are right-padded with NaN; beats starting before
    sample 1 are left-padded with NaN. Returns ``(medbeat, beatsig)`` where
    ``beatsig`` is the ``N x M`` stack and ``medbeat`` its column-wise
    ``median(..., 'omitnan')``.
    """
    sig = np.asarray(signal, dtype=float).ravel()
    length = sig.size
    start_arr = np.asarray(startb).ravel().astype(int)
    end_arr = np.asarray(endb).ravel().astype(int)
    m = int(np.max(end_arr - start_arr) + 1)
    n = start_arr.size
    beatsig = np.zeros((n, m), dtype=float)

    for i in range(n):
        sb = int(start_arr[i])
        eb = int(end_arr[i])
        if eb > length:
            siglen = length - sb + 1
            beatsig[i, :siglen] = sig[sb - 1 : length]
            beatsig[i, siglen:m] = np.nan
        elif sb < 1:
            siglen = 1 - sb
            beatsig[i, :siglen] = np.nan
            beatsig[i, siglen:m] = sig[0:eb]
        else:
            beatsig[i, :] = sig[sb - 1 : eb]

    if n > 1:
        medbeat = np.nanmedian(beatsig, axis=0)
    else:
        medbeat = beatsig[0].copy()
    return medbeat, beatsig
