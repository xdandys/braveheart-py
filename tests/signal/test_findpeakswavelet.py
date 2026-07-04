"""Golden parity: wavelet R-peak detector (bit-exact indices, R to ~1e-8).

This also confirms the single canonical MODWT in :mod:`braveheart.signal.modwt`
reproduces the ``findpeakswavelet`` golden (see PLAN.md risk #1).
"""

from __future__ import annotations

from typing import Any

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
