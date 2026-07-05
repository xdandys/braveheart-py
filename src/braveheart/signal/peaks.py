"""MATLAB Signal-Toolbox ``findpeaks`` replica for the BraveHeart option sets.

Replicates the semantics of ``findpeaks`` as invoked in ``original/findpeaksecg.m``,
``original/findT.m`` and ``original/twave_values.m``.

Key MATLAB semantics reproduced:
  1. Peaks are *interior* local maxima only (endpoints never qualify). Plateaus
     are handled by the same edge-transition logic MATLAB uses (transcribed from
     ``findpeaks.m::findLocalMaxima``): a peak is placed where the sign of the
     first difference over runs of unequal values goes + to -. Real ECG float
     data has no exact ties, so plateau tie-breaking never affects the golden.
  2. ``MinPeakDistance``: MATLAB sorts candidates by *descending height*, keeps
     the tallest, and DELETES every not-yet-kept peak within the distance of a
     kept peak. This greedy routine reproduces MATLAB's surviving set exactly
     (scipy's ``find_peaks(distance=...)`` uses subtly different bookkeeping).
  3. Ordering: without ``SortStr`` survivors are returned location-ascending;
     with ``SortStr='descend'`` they are height-descending (ties -> ascending
     location).
  4. ``NPeaks`` caps the count AFTER sorting.
  5. ``MinPeakProminence`` + width/prominence outputs (used by
     ``twave_values.m``): the topographic prominence base and the
     half-prominence width are ported from ``findpeaks.m`` /
     ``+signal/+internal/+findpeaks/findExtents.m``. Prominence + the
     ``MinPeakProminence`` filter are applied BEFORE the ``MinPeakDistance``
     prune (MATLAB's pipeline order). Width uses the default
     ``WidthReference='halfprom'`` (reference level = peak - prominence/2) with
     linear interpolation of the crossing points, clamped at the prominence-base
     saddles.

MATLAB locations are 1-based; ``one_based=True`` (default) returns 1-based
locations matching the golden vectors.
"""

from __future__ import annotations

from typing import Any, Literal, overload

import numpy as np
import numpy.typing as npt


def _find_local_maxima(y: npt.NDArray[np.float64]) -> npt.NDArray[np.intp]:
    """0-based indices of interior local maxima (MATLAB ``findLocalMaxima``)."""
    # MATLAB-parity: do not change without re-running the golden
    y_temp = np.concatenate(([np.nan], y, [np.nan]))  # NaN sentinels at both ends
    n = y_temp.size
    i_temp = np.arange(n)

    finite = ~np.isnan(y_temp)
    # keep only the first of any run of adjacent equal values (incl. NaN runs)
    neq = (y_temp[:-1] != y_temp[1:]) & (finite[:-1] | finite[1:])
    i_neq = np.concatenate(([0], 1 + np.flatnonzero(neq)))
    i_kept = i_temp[i_neq]

    s = np.sign(np.diff(y_temp[i_kept]))  # sign of first derivative
    i_max = 1 + np.flatnonzero(np.diff(s) < 0)  # transitions >0 -> <0

    return i_kept[i_max] - 1  # remove front NaN bookend -> 0-based into y


def _peak_prominence(
    sig: npt.NDArray[np.float64], locs: npt.NDArray[np.intp]
) -> tuple[
    npt.NDArray[np.float64],
    npt.NDArray[np.float64],
    npt.NDArray[np.intp],
    npt.NDArray[np.intp],
]:
    """Topographic prominence base of each peak (``findExtents.m::getPeakBase``).

    Returns ``(prominence, base_value, iLB, iRB)`` where ``iLB``/``iRB`` are the
    0-based indices of the left/right prominence-base valleys (used as the width
    search borders). Ported as the straightforward per-peak scan, which equals
    MATLAB's stack machine on tie-free float data.
    """
    # MATLAB-parity: do not change without re-running the golden
    n = sig.size
    prom = np.empty(locs.size, dtype=float)
    base = np.empty(locs.size, dtype=float)
    ilb = np.empty(locs.size, dtype=np.intp)
    irb = np.empty(locs.size, dtype=np.intp)
    for k, p in enumerate(locs):
        yp = sig[p]
        # left base: minimum between the peak and the nearest higher sample (or start)
        lmin, lmin_i = yp, p
        j = p - 1
        while j >= 0 and sig[j] < yp:
            if sig[j] < lmin:
                lmin, lmin_i = sig[j], j
            j -= 1
        # right base: minimum between the peak and the nearest higher sample (or end)
        rmin, rmin_i = yp, p
        j = p + 1
        while j < n and sig[j] < yp:
            if sig[j] < rmin:
                rmin, rmin_i = sig[j], j
            j += 1
        b = max(lmin, rmin)  # higher of the two valley floors = prominence base
        prom[k] = yp - b
        base[k] = b
        ilb[k] = lmin_i
        irb[k] = rmin_i
    return prom, base, ilb, irb


def _linterp(xa: float, xb: float, ya: float, yb: float, yc: float, bc: float) -> float:
    """Linear interpolation to the half-height crossing (``findExtents.m::linterp``)."""
    # MATLAB-parity: do not change without re-running the golden
    return xa + (xb - xa) * (0.5 * (yc + bc) - ya) / (yb - ya)


def _peak_widths(
    sig: npt.NDArray[np.float64],
    locs: npt.NDArray[np.intp],
    base: npt.NDArray[np.float64],
    ilb: npt.NDArray[np.intp],
    irb: npt.NDArray[np.intp],
) -> npt.NDArray[np.float64]:
    """Half-prominence width of each peak (``findExtents.m::getHalfMaxBounds``).

    Reference level = peak - prominence/2 = ``(y[peak] + base)/2``; the left/right
    crossings are linearly interpolated and clamped at the prominence-base
    saddles ``iLB``/``iRB``. X-coordinates are unit sample spacing (``arange``),
    so the returned widths are in samples.
    """
    # MATLAB-parity: do not change without re-running the golden
    x = np.arange(sig.size, dtype=float)  # differences => 0/1-based offset cancels
    widths = np.empty(locs.size, dtype=float)
    for k, p in enumerate(locs):
        ref = 0.5 * (sig[p] + base[k])
        lo, hi = int(ilb[k]), int(irb[k])
        # left crossing
        idx = p
        while idx >= lo and sig[idx] > ref:
            idx -= 1
        if idx < lo:
            left = x[lo]
        else:
            left = _linterp(x[idx], x[idx + 1], sig[idx], sig[idx + 1], sig[p], base[k])
        # right crossing
        idx = p
        while idx <= hi and sig[idx] > ref:
            idx += 1
        if idx > hi:
            right = x[hi]
        else:
            right = _linterp(
                x[idx], x[idx - 1], sig[idx], sig[idx - 1], sig[p], base[k]
            )
        widths[k] = right - left
    return widths


def _min_peak_distance_prune(
    locs: npt.NDArray[np.intp], heights: npt.NDArray[np.float64], mpd: float
) -> npt.NDArray[np.bool_]:
    """MATLAB greedy ``MinPeakDistance`` pruning; returns a keep-mask over inputs."""
    # process in order of descending height; stable tie-break by ascending loc
    order = np.lexsort((locs, -heights))
    deleted = np.zeros(locs.size, dtype=bool)
    for idx in order:
        if deleted[idx]:
            continue
        within = np.abs(locs - locs[idx]) <= mpd
        to_del = within & (~deleted)
        to_del[idx] = False
        deleted |= to_del
    return ~deleted


@overload
def findpeaks(
    y: npt.ArrayLike,
    min_peak_distance: float | None = ...,
    sort_str: str | None = ...,
    n_peaks: int | None = ...,
    min_peak_height: float | None = ...,
    min_peak_prominence: float | None = ...,
    one_based: bool = ...,
    return_width_prominence: Literal[False] = ...,
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.intp]]: ...


@overload
def findpeaks(
    y: npt.ArrayLike,
    min_peak_distance: float | None = ...,
    sort_str: str | None = ...,
    n_peaks: int | None = ...,
    min_peak_height: float | None = ...,
    min_peak_prominence: float | None = ...,
    one_based: bool = ...,
    *,
    return_width_prominence: Literal[True],
) -> tuple[
    npt.NDArray[np.float64],
    npt.NDArray[np.intp],
    npt.NDArray[np.float64],
    npt.NDArray[np.float64],
]: ...


def findpeaks(
    y: npt.ArrayLike,
    min_peak_distance: float | None = None,
    sort_str: str | None = None,
    n_peaks: int | None = None,
    min_peak_height: float | None = None,
    min_peak_prominence: float | None = None,
    one_based: bool = True,
    return_width_prominence: bool = False,
) -> tuple[npt.NDArray[Any], ...]:
    """MATLAB ``findpeaks`` replica; returns ``(pks, locs)``.

    With ``return_width_prominence=True`` returns ``(pks, locs, widths, proms)``
    where ``widths`` are half-prominence widths in samples and ``proms`` the
    topographic prominences (matching ``[~,locs,w,p] = findpeaks(...)``).

    ``one_based`` (default True) returns MATLAB-style 1-based locations. The
    pipeline order matches MATLAB: local maxima -> MinPeakHeight ->
    prominence + MinPeakProminence -> width -> MinPeakDistance -> sort -> NPeaks.
    """
    sig = np.asarray(y, dtype=float).ravel()
    locs = _find_local_maxima(sig)
    heights = sig[locs]

    if min_peak_height is not None:
        m = heights >= min_peak_height
        locs, heights = locs[m], heights[m]

    need_extents = return_width_prominence or (min_peak_prominence is not None)
    if need_extents:
        proms, base, ilb, irb = _peak_prominence(sig, locs)
        widths = _peak_widths(sig, locs, base, ilb, irb)
        if min_peak_prominence is not None and locs.size:
            m = proms >= min_peak_prominence
            locs, heights, proms, widths = locs[m], heights[m], proms[m], widths[m]
    else:
        proms = np.empty(0, dtype=float)
        widths = np.empty(0, dtype=float)

    if min_peak_distance is not None and locs.size:
        keep = _min_peak_distance_prune(locs, heights, min_peak_distance)
        locs, heights = locs[keep], heights[keep]
        if need_extents:
            proms, widths = proms[keep], widths[keep]
        # after pruning MATLAB returns survivors in ascending-location order
        o = np.argsort(locs, kind="stable")
        locs, heights = locs[o], heights[o]
        if need_extents:
            proms, widths = proms[o], widths[o]

    if sort_str is not None:
        s = str(sort_str).lower()
        if s == "descend":
            o = np.lexsort((locs, -heights))
        elif s == "ascend":
            o = np.lexsort((locs, heights))
        else:
            raise ValueError("sort_str must be 'ascend' or 'descend'")
        locs, heights = locs[o], heights[o]
        if need_extents:
            proms, widths = proms[o], widths[o]

    if n_peaks is not None:
        locs, heights = locs[:n_peaks], heights[:n_peaks]
        if need_extents:
            proms, widths = proms[:n_peaks], widths[:n_peaks]

    if one_based:
        locs = locs + 1
    if return_width_prominence:
        return heights, locs, widths, proms
    return heights, locs
