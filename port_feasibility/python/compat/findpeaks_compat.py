"""
findpeaks_compat.py -- Python replica of MATLAB Signal Toolbox findpeaks()
for the option sets used by the Braveheart ECG code.

Replicates the semantics of MATLAB's `findpeaks` as invoked in e.g.
    original/findpeaksecg.m:29   findpeaks(abs(VM), 'MinPeakDistance', round(freq*60/maxbpm), ...)
    original/findT.m:36          findpeaks(fsc, 'sortStr', 'descend')
    original/twave_values.m:126  findpeaks(sig, 'MinPeakDistance', ..., 'SortStr', 'descend')

Golden parameter sets validated here:
  * findpeaks(vm, 'MinPeakDistance', round(500*60/150))  -> mpd = 200
  * findpeaks(vm, 'SortStr', 'descend', 'NPeaks', 3)

Key MATLAB semantics replicated
-------------------------------
1. Local maxima are *interior* points only (endpoints are never peaks). A
   sample is a peak if the signal rises to it and then falls. Flat plateaus
   are handled by the same edge-transition logic MATLAB uses (transcribed
   from findpeaks.m::findLocalMaxima): the first difference sign is computed
   over runs of unequal values, and a peak is placed where the sign goes
   from + to -. For a run of equal values MATLAB places the peak at the
   leftmost index of the (collapsed) plateau; real ECG float data has no
   exact ties so this never affects the golden.
2. MinPeakDistance: MATLAB sorts the candidate peaks by *descending height*,
   walks that order keeping the tallest peak and DELETING every not-yet-kept
   peak whose index lies within MinPeakDistance of a kept peak. scipy's
   `find_peaks(distance=...)` uses a different (also height-priority but
   subtly different bookkeeping) removal; the greedy routine here reproduces
   MATLAB's exact surviving SET.
3. Output ordering: without SortStr the survivors are returned sorted by
   *location ascending*. With SortStr='descend' they are returned sorted by
   *height descending* (ties broken by ascending location, matching MATLAB's
   stable sort of an already location-ascending list).
4. NPeaks caps the count AFTER sorting.

MATLAB locations are 1-based; this module returns 1-based locations by
default (matching the golden vectors) via `one_based=True`.
"""

import numpy as np


def _find_local_maxima(y):
    """Return 0-based indices of interior local maxima, MATLAB findLocalMaxima.

    Transcribed from MATLAB Signal Toolbox findpeaks.m local function.
    Returns indices in ascending order.
    """
    y = np.asarray(y, dtype=float).ravel()
    # bookend with NaN (MATLAB uses NaN sentinels at both ends)
    yTemp = np.concatenate(([np.nan], y, [np.nan]))
    n = yTemp.size
    iTemp = np.arange(n)  # 0-based bookended indices

    yFinite = ~np.isnan(yTemp)
    # keep only the first of any run of adjacent equal values (incl. NaN runs)
    neq = (yTemp[:-1] != yTemp[1:]) & (yFinite[:-1] | yFinite[1:])
    iNeq = np.concatenate(([0], 1 + np.flatnonzero(neq)))
    iKept = iTemp[iNeq]

    # sign of first derivative over the collapsed sequence
    s = np.sign(np.diff(yTemp[iKept]))
    # local maxima: sign transitions from >0 to <0  (diff(s) < 0)
    ds = np.diff(s)
    iMax = 1 + np.flatnonzero(ds < 0)

    iPk = iKept[iMax] - 1  # remove front NaN bookend -> 0-based into original y
    return iPk


def _min_peak_distance_prune(locs, heights, mpd):
    """MATLAB greedy MinPeakDistance pruning.

    locs, heights: candidate peaks (any order). mpd in samples.
    Keep tallest peak, drop all remaining within mpd, repeat.
    Returns boolean keep-mask aligned to a *height-descending* processing but
    reported as a mask over the input arrays.
    """
    locs = np.asarray(locs)
    heights = np.asarray(heights)
    # process in order of descending height; stable tie-break by ascending loc
    order = np.lexsort((locs, -heights))  # primary -heights, secondary locs
    keep = np.ones(locs.size, dtype=bool)
    deleted = np.zeros(locs.size, dtype=bool)
    for idx in order:
        if deleted[idx]:
            continue
        # keep this peak; delete every not-yet-kept peak within mpd
        within = np.abs(locs - locs[idx]) <= mpd
        # do not delete already-kept peaks or itself
        to_del = within & (~deleted)
        to_del[idx] = False
        # only delete peaks not already kept (i.e. process order guarantees
        # kept peaks were handled earlier; MATLAB deletes lower/equal ones)
        deleted |= to_del
    keep = ~deleted
    return keep


def findpeaks(y, min_peak_distance=None, sort_str=None, n_peaks=None,
              min_peak_height=None, one_based=True):
    """Replica of MATLAB findpeaks for the Braveheart option sets.

    Parameters
    ----------
    y : array_like
    min_peak_distance : int or None    ('MinPeakDistance')
    sort_str : {'ascend','descend'} or None   ('SortStr')
    n_peaks : int or None   ('NPeaks')  -- cap applied AFTER sorting
    min_peak_height : float or None   ('MinPeakHeight')
    one_based : bool  -- return MATLAB-style 1-based locations (default True)

    Returns
    -------
    pks : ndarray of peak heights
    locs : ndarray of peak locations
    """
    y = np.asarray(y, dtype=float).ravel()
    locs = _find_local_maxima(y)
    heights = y[locs]

    if min_peak_height is not None:
        m = heights >= min_peak_height
        locs, heights = locs[m], heights[m]

    if min_peak_distance is not None and locs.size:
        keep = _min_peak_distance_prune(locs, heights, min_peak_distance)
        locs, heights = locs[keep], heights[keep]
        # after pruning MATLAB returns survivors in ascending-location order
        o = np.argsort(locs, kind='stable')
        locs, heights = locs[o], heights[o]

    # sorting
    if sort_str is not None:
        s = str(sort_str).lower()
        if s == 'descend':
            o = np.lexsort((locs, -heights))
        elif s == 'ascend':
            o = np.lexsort((locs, heights))
        else:
            raise ValueError("sort_str must be 'ascend' or 'descend'")
        locs, heights = locs[o], heights[o]

    if n_peaks is not None:
        locs, heights = locs[:n_peaks], heights[:n_peaks]

    if one_based:
        locs = locs + 1
    return heights, locs


def validate():
    import scipy.io as sio
    g = sio.loadmat(
        '/media/nas/projekty/biopokusy/utils/braveheart_python/port_feasibility/reference/func_goldens.mat',
        squeeze_me=True)
    vm = g['vm']

    # Case 1: MinPeakDistance = round(500*60/150) = 200, no sort
    mpd = round(500 * 60 / 150)
    pk, loc = findpeaks(vm, min_peak_distance=mpd)
    gloc = np.asarray(g['findpeaks_mpd_loc']).astype(int)
    gpk = np.asarray(g['findpeaks_mpd_pk']).astype(float)
    e_loc = np.max(np.abs(loc.astype(int) - gloc)) if loc.size == gloc.size else np.inf
    e_pk = np.max(np.abs(pk - gpk)) if pk.size == gpk.size else np.inf
    print('mpd  loc golden=%s got=%s' % (gloc.tolist(), loc.tolist()))
    print('mpd  pk  max|Δ| = %g' % e_pk)
    print('mpd  loc max|Δ| = %g' % e_loc)

    # Case 2: SortStr descend, NPeaks 3
    pk2, loc2 = findpeaks(vm, sort_str='descend', n_peaks=3)
    gloc2 = np.asarray(g['findpeaks_sort_loc']).astype(int)
    gpk2 = np.asarray(g['findpeaks_sort_pk']).astype(float)
    e_loc2 = np.max(np.abs(loc2.astype(int) - gloc2)) if loc2.size == gloc2.size else np.inf
    e_pk2 = np.max(np.abs(pk2 - gpk2)) if pk2.size == gpk2.size else np.inf
    print('sort loc golden=%s got=%s' % (gloc2.tolist(), loc2.tolist()))
    print('sort pk  max|Δ| = %g' % e_pk2)
    print('sort loc max|Δ| = %g' % e_loc2)

    return max(e_loc, e_pk, e_loc2, e_pk2)


if __name__ == '__main__':
    validate()
