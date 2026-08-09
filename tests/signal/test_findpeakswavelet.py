"""Golden parity: wavelet R-peak detector (bit-exact indices, R to ~1e-8).

This also confirms the single canonical MODWT in :mod:`braveheart.signal.modwt`
reproduces the ``findpeakswavelet`` golden.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.signal.findpeakswavelet import findpeakswavelet
from tests.golden import assert_close


@pytest.mark.golden
def test_findpeakswavelet(func_goldens: dict[str, Any]) -> None:
    qrs, qrs_wavelet, r = findpeakswavelet(func_goldens["raw_vm"])
    # Ported indices are 0-based; MATLAB golden indices are 1-based.
    assert_close(qrs + 1, func_goldens["findpeakswavelet_QRS"], 0.0, "QRS")
    assert_close(
        qrs_wavelet + 1, func_goldens["findpeakswavelet_QRSwav"], 0.0, "QRS_wavelet"
    )
    assert_close(r, func_goldens["findpeakswavelet_R"], 1e-8, "R")


def test_refine_window_clamped_at_signal_start() -> None:
    """A beat within 100 ms of sample 0 refines cleanly (no negative wraparound).

    Pins the boundary semantics MATLAB fixed in 1.8.2 (``ll(ll<0)`` →
    ``ll(ll<=0)``, a hard crash there): the port's 0-based ``max(0, pk - w)``
    clamp has always been the fixed behavior.
    """
    hz = 500.0
    n = 2000
    t = np.arange(n, dtype=float)
    sig = 0.02 * np.sin(2 * np.pi * t / 350.0)  # low-frequency floor
    for center in (30, 430, 830, 1230, 1630):  # first beat < 100 ms from start
        sig += 1.5 * np.exp(-0.5 * ((t - center) / 4.0) ** 2)  # narrow QRS-like spike

    qrs, qrs_wavelet, _ = findpeakswavelet(sig, freq=hz)
    assert qrs.size == qrs_wavelet.size == 5
    assert np.all(qrs >= 0) and np.all(qrs < n)
    # The first refined peak is the true first spike apex despite the clamped
    # left window edge.
    assert qrs[0] == 30
