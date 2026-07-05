"""Golden parity: MATLAB findpeaks option-set replica (indices are exact)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.signal.peaks import findpeaks
from tests.golden import assert_close


@pytest.mark.golden
@pytest.mark.parametrize("lead", ["II", "VM"])
def test_findpeaks_width_prominence(
    func_goldens_stage6c: dict[str, Any], lead: str
) -> None:
    # Direct [~,locs,w,p] = findpeaks(sig,'MinPeakProminence',0.01) golden on the
    # J-point-shifted median lead II / VM of example 1 -- validates the ported
    # topographic prominence + half-prominence width (used by twave_values.m).
    e = func_goldens_stage6c["data"][0]
    sig = np.asarray(getattr(e, f"fp_sig_{lead}"), dtype=float)
    _, locs, widths, proms = findpeaks(
        sig, min_peak_prominence=0.01, return_width_prominence=True
    )
    assert_close(
        locs, np.atleast_1d(getattr(e, f"fp_locs_{lead}")), 0.0, f"fp_locs_{lead}"
    )
    assert_close(
        widths, np.atleast_1d(getattr(e, f"fp_w_{lead}")), 1e-9, f"fp_w_{lead}"
    )
    assert_close(
        proms, np.atleast_1d(getattr(e, f"fp_p_{lead}")), 1e-12, f"fp_p_{lead}"
    )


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
