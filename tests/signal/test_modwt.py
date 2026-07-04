"""Golden parity: canonical MODWT / inverse MODWT band reconstruction."""

from __future__ import annotations

from typing import Any

import pytest

from braveheart.signal.modwt import imodwt_bands, modwt
from tests.golden import assert_close

TOL = 1e-12


@pytest.mark.golden
def test_modwt_matrix(func_goldens: dict[str, Any]) -> None:
    got = modwt(
        func_goldens["modwt_in"],
        int(func_goldens["modwt_maxlvl"]),
        str(func_goldens["modwt_wavelet"]),
    )
    assert_close(got, func_goldens["modwt_M"], TOL, "modwt_M")


@pytest.mark.golden
def test_imodwt_band234(func_goldens: dict[str, Any]) -> None:
    # Keep only MATLAB 1-indexed rows 2..4 (wavelet levels 2,3,4).
    got = imodwt_bands(
        func_goldens["modwt_M"], [2, 3, 4], str(func_goldens["modwt_wavelet"])
    )
    assert_close(got, func_goldens["imodwt_band234"], TOL, "imodwt_band234")
