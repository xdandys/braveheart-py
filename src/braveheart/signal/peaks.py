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

MATLAB locations are 1-based; ``one_based=True`` (default) returns 1-based
locations matching the golden vectors.
"""

from __future__ import annotations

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


def findpeaks(
    y: npt.ArrayLike,
    min_peak_distance: float | None = None,
    sort_str: str | None = None,
    n_peaks: int | None = None,
    min_peak_height: float | None = None,
    one_based: bool = True,
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.intp]]:
    """MATLAB ``findpeaks`` replica; returns ``(pks, locs)``.

    ``one_based`` (default True) returns MATLAB-style 1-based locations.
    """
    sig = np.asarray(y, dtype=float).ravel()
    locs = _find_local_maxima(sig)
    heights = sig[locs]

    if min_peak_height is not None:
        m = heights >= min_peak_height
        locs, heights = locs[m], heights[m]

    if min_peak_distance is not None and locs.size:
        keep = _min_peak_distance_prune(locs, heights, min_peak_distance)
        locs, heights = locs[keep], heights[keep]
        # after pruning MATLAB returns survivors in ascending-location order
        o = np.argsort(locs, kind="stable")
        locs, heights = locs[o], heights[o]

    if sort_str is not None:
        s = str(sort_str).lower()
        if s == "descend":
            o = np.lexsort((locs, -heights))
        elif s == "ascend":
            o = np.lexsort((locs, heights))
        else:
            raise ValueError("sort_str must be 'ascend' or 'descend'")
        locs, heights = locs[o], heights[o]

    if n_peaks is not None:
        locs, heights = locs[:n_peaks], heights[:n_peaks]

    if one_based:
        locs = locs + 1
    return heights, locs
