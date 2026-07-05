"""Auto-adjustment of an infeasible ``wavelet_level_highpass`` in ``ECG12.filter``.

Short recordings (e.g. brief 200 Hz EDF strips) can't support the default
level-10 baseline-wander decomposition. Rather than raise (as MATLAB does),
:meth:`ECG12.filter` reduces the level to the largest feasible one, warns via
:class:`~braveheart.core.ecg12.FilterLevelAdjustedWarning`, and continues. The
binding ceiling is the mirrored ``wmaxlev`` inside ``wander_remove`` (each lead
is reflected to 3x its length), not the looser ``floor(log2(L))`` guard.
"""

from __future__ import annotations

import warnings
from dataclasses import replace
from math import floor, log2
from typing import Any

import pytest

from braveheart.core import Annoparams
from braveheart.core.ecg12 import ECG12, FilterLevelAdjustedWarning
from braveheart.signal.wander import wmaxlev
from tests.core.conftest import LEAD_ORDER


def _truncate(ecg: ECG12, n: int) -> ECG12:
    """A copy of ``ecg`` with every lead cut to the first ``n`` samples."""
    return replace(ecg, **{name: ecg.lead(i)[:n] for i, name in enumerate(LEAD_ORDER)})


def _feasible_max(length: int, wavelet: str) -> int:
    return min(int(floor(log2(length))), wmaxlev(3 * length, wavelet))


@pytest.mark.parametrize("length", [400, 1024])
def test_filter_autoadjusts_short_signal(
    ecg: ECG12, aps: Annoparams, length: int
) -> None:
    """A too-short signal warns and filters at the feasible level, never raising.

    ``length=1024`` also pins the binding constraint: ``floor(log2(1024)) == 10``
    would admit the default level, but the mirrored ``wmaxlev`` caps it at 8.
    """
    short = _truncate(ecg, length)
    expected = _feasible_max(length, aps.wavelet_name_highpass)
    assert aps.wavelet_level_highpass > expected  # precondition: adjustment fires

    with pytest.warns(FilterLevelAdjustedWarning, match=f"auto-reducing to {expected}"):
        _filtered, lvl = short.filter(60, aps)
    assert lvl == expected


def test_filter_leaves_long_signal_untouched(g: dict[str, Any], ecg: ECG12) -> None:
    """A recording long enough for level 10 filters unchanged and does not warn."""
    aps = Annoparams()
    assert aps.wavelet_level_highpass <= _feasible_max(
        ecg.length(), aps.wavelet_name_highpass
    )
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # any warning becomes a test failure
        _filtered, lvl = ecg.filter(60, aps)
    assert lvl == aps.wavelet_level_highpass == int(g["filt_lvl"])
