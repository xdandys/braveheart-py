"""Golden parity: MATLAB findpeaks option-set replica (indices are exact)."""

from __future__ import annotations

from typing import Any

import pytest

from braveheart.signal.peaks import findpeaks
from tests.golden import assert_close


@pytest.mark.golden
def test_findpeaks_min_peak_distance(func_goldens: dict[str, Any]) -> None:
    # MinPeakDistance = round(500*60/150) = 200, no sort.
    pk, loc = findpeaks(func_goldens["vm"], min_peak_distance=200)
    assert_close(loc, func_goldens["findpeaks_mpd_loc"], 0.0, "findpeaks_mpd_loc")
    assert_close(pk, func_goldens["findpeaks_mpd_pk"], 1e-12, "findpeaks_mpd_pk")


@pytest.mark.golden
def test_findpeaks_sort_descend_npeaks(func_goldens: dict[str, Any]) -> None:
    pk, loc = findpeaks(func_goldens["vm"], sort_str="descend", n_peaks=3)
    assert_close(loc, func_goldens["findpeaks_sort_loc"], 0.0, "findpeaks_sort_loc")
    assert_close(pk, func_goldens["findpeaks_sort_pk"], 1e-12, "findpeaks_sort_pk")
