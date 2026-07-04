"""R-peak detector using MODWT wavelet filtering (MATLAB parity).

Ports ``original/findpeakswavelet.m``:
  - ``max_lvl = floor(log2(length(VM)))``
  - build per-level frequency bands, pick ``idxU`` (~40 Hz upper) / ``idxL``
    (~10 Hz lower)
  - ``M = modwt(mirror(VM), max_lvl, wavelet)``; keep only rows idxU:idxL,
    ``imodwt``, square, ``middlethird``
  - ``q = quantile(R, 100)``; ``findpeaks(R, 'MinPeakHeight', q(pkthresh),
    'MinPeakDistance', round(freq*60/maxbpm))``
  - refine each wavelet peak to the max of VM in a +/-100 ms window.

The MODWT/inverse-MODWT come from :mod:`braveheart.signal.modwt` (the single
canonical implementation) and the Hazen quantile from
:func:`braveheart.math.quantile.matlab_quantile`. This module's ``findpeaks`` is
the *simple* strict-local-maxima variant the MATLAB source uses here (distinct
from the full option-set replica in :mod:`braveheart.signal.peaks`).

Returns 0-based sample indices (MATLAB is 1-based; add 1 to compare to goldens).
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

from braveheart.math.arrays import middlethird, mirror
from braveheart.math.quantile import matlab_quantile
from braveheart.signal.modwt import imodwt, modwt


def _findpeaks(
    x: npt.NDArray[np.float64],
    min_peak_height: float | None = None,
    min_peak_distance: int | None = None,
) -> npt.NDArray[np.intp]:
    """Strict local maxima, then MinPeakHeight (``>``), then greedy MinPeakDistance.

    Returns 0-based peak indices. Matches the local ``findpeaks`` in
    ``findpeakswavelet.m``.
    """
    # MATLAB-parity: do not change without re-running the golden
    left = x[1:-1] > x[:-2]
    right = x[1:-1] > x[2:]
    idx = np.where(left & right)[0] + 1

    if min_peak_height is not None:
        idx = idx[x[idx] > min_peak_height]

    if min_peak_distance is not None and idx.size > 0:
        d = int(min_peak_distance)
        order = idx[np.argsort(x[idx])[::-1]]  # tallest first
        keep: list[int] = []
        removed = np.zeros(x.size, dtype=bool)
        for p in order:
            if removed[p]:
                continue
            keep.append(int(p))
            lo = max(0, p - d)
            hi = min(x.size, p + d + 1)
            removed[lo:hi] = True
            removed[p] = False
        idx = np.array(sorted(keep), dtype=np.intp)
    return idx


def findpeakswavelet(
    vm: npt.ArrayLike,
    maxbpm: float = 150,
    freq: float = 500,
    pkthresh: int = 95,
    wavelet: str = "sym4",
) -> tuple[npt.NDArray[np.intp], npt.NDArray[np.intp], npt.NDArray[np.float64]]:
    """Port of ``findpeakswavelet.m``.

    Returns ``(QRS, QRS_wavelet, R)`` with QRS and QRS_wavelet as 0-based sample
    indices and R the squared wavelet reconstruction (central third).
    """
    sig = np.asarray(vm, dtype=float).ravel()
    n = sig.size

    max_lvl = int(np.floor(np.log2(n)))

    # per-level frequency bands
    fc = np.zeros((max_lvl, 2))
    for i in range(1, max_lvl + 1):
        fc[i - 1, 1] = freq / (2.0**i)
        fc[i - 1, 0] = freq / (2.0 ** (i + 1))
    fc[max_lvl - 1, 0] = 0.0

    upper = np.where(fc[:, 1] - 40.0 < 0, np.nan, fc[:, 1] - 40.0)
    idx_u = int(np.nanargmin(upper))  # 0-based
    lower = np.where(fc[:, 0] - 10.0 < 0, np.nan, fc[:, 0] - 10.0)
    idx_l = int(np.nanargmin(lower))  # 0-based

    # MODWT of mirrored signal, keep only detail rows idx_u..idx_l
    m = modwt(mirror(sig), max_lvl, wavelet)
    m_recon = np.zeros_like(m)
    m_recon[idx_u : idx_l + 1, :] = m[idx_u : idx_l + 1, :]
    r = imodwt(m_recon, wavelet)
    r = np.abs(r) ** 2
    r = middlethird(r)

    # peak detection on the reconstructed signal
    q = matlab_quantile(r, 100)
    thresh = float(q[pkthresh - 1])  # q(pkthresh), 1-based -> 0-based
    mpd = round(freq * 60.0 / maxbpm)
    qrs_wavelet = _findpeaks(r, min_peak_height=thresh, min_peak_distance=mpd)

    # refine to VM maxima within +/-100 ms windows
    w = round(100.0 * freq / 1000.0)
    qrs = np.zeros(qrs_wavelet.size, dtype=np.intp)
    for i, pk in enumerate(qrs_wavelet):
        lo = max(0, pk - w)
        hi = min(n - 1, pk + w)
        qrs[i] = int(np.argmax(sig[lo : hi + 1])) + lo
    return qrs, qrs_wavelet, r
