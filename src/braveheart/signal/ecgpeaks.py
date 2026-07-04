"""R-peak detection and QRS-width estimation (MATLAB parity for
``findpeaksecg.m`` / ``qrs_width_est.m``).

All sample indices are **0-based** (Pythonic); the MATLAB goldens are 1-based, so
tests bridge with ``+1``. Index differences (widths) are base-independent.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

from braveheart.math.quantile import matlab_quantile
from braveheart.math.rounding import matlab_round
from braveheart.signal.findpeakswavelet import findpeakswavelet
from braveheart.signal.medfilt import medfilt1
from braveheart.signal.peaks import findpeaks


def findpeaksecg(
    vm: npt.ArrayLike,
    maxbpm: float,
    freq: float,
    pkthresh: int,
    filter: int,  # noqa: A002 - mirrors the MATLAB argument name
) -> npt.NDArray[np.intp]:
    """Detect R peaks on the VM lead; return 0-based sample indices.

    ``filter == 1`` uses the wavelet detector (``findpeakswavelet``, ``sym4``);
    otherwise ``findpeaks`` on ``|VM|`` with a min-height of the ``pkthresh``-th
    of 100 quantiles and a min-distance of one beat at ``maxbpm``.
    """
    vm = np.asarray(vm, dtype=float).ravel()
    if filter == 1:
        qrs, _qrs_wav, _r = findpeakswavelet(vm, maxbpm, freq, pkthresh, "sym4")
        return np.asarray(qrs, dtype=np.intp)

    q = matlab_quantile(np.abs(vm), 100)
    min_dist = int(matlab_round(freq * 60 / maxbpm))
    _pk, loc = findpeaks(
        np.abs(vm),
        min_peak_height=float(q[pkthresh - 1]),  # 1-based selector -> 0-based
        min_peak_distance=min_dist,
        one_based=False,
    )
    return np.asarray(loc, dtype=np.intp)


def qrs_width_est(
    signal: npt.ArrayLike,
    rpeaks: npt.ArrayLike,
    threshold: float,
    mf_length: int,
) -> tuple[
    npt.NDArray[np.float64],
    npt.NDArray[np.float64],
    npt.NDArray[np.float64],
    npt.NDArray[np.float64],
    npt.NDArray[np.float64],
    npt.NDArray[np.bool_],
]:
    """Estimate QRS width at ``threshold`` percent of each (median-filtered) peak.

    ``rpeaks`` are 0-based. Returns ``(width, qrwidth, rswidth, start_qrs,
    end_qrs, removed)`` with the first five over *kept* beats (those with a
    detected start and end) and ``removed`` a boolean mask over the original
    ordering. ``start_qrs``/``end_qrs`` are 0-based sample indices.
    """
    signal = np.asarray(signal, dtype=float).ravel()
    rpeaks = np.asarray(rpeaks).astype(int).ravel()
    filt = medfilt1(signal, mf_length)
    thr_frac = threshold / 100.0

    start_qrs = np.full(rpeaks.size, np.nan)
    end_qrs = np.full(rpeaks.size, np.nan)
    for i, mp in enumerate(rpeaks):
        thresh = thr_frac * filt[mp]
        above = filt > thresh
        d = np.diff(above.astype(np.int8))
        pos = np.flatnonzero(d == 1)  # rising crossings (0-based, sample below)
        neg = np.flatnonzero(d == -1)  # falling crossings
        before = pos[pos < mp]
        if before.size:
            start_qrs[i] = before.max()
        after = neg[neg > mp]
        if after.size:
            end_qrs[i] = after.min()

    width = end_qrs - start_qrs
    qrwidth = rpeaks - start_qrs
    rswidth = end_qrs - rpeaks
    removed = np.isnan(start_qrs) | np.isnan(end_qrs)
    keep = ~removed
    return (
        width[keep],
        qrwidth[keep],
        rswidth[keep],
        start_qrs[keep],
        end_qrs[keep],
        removed,
    )
