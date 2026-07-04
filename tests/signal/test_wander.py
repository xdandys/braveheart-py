"""Golden parity: baseline-wander removal (wavedec + wrcoef approximation)."""

from __future__ import annotations

from typing import Any

import pytest

from braveheart.signal.wander import wander_remove
from tests.golden import assert_close

TOL = 1e-10


@pytest.mark.golden
def test_wander_remove(func_goldens: dict[str, Any]) -> None:
    out, approx, max_lvl = wander_remove(
        func_goldens["wander_in"],
        str(func_goldens["wander_wavelet"]),
        int(func_goldens["wander_n"]),
    )
    assert max_lvl == int(func_goldens["wander_maxlvl"])
    assert_close(approx, func_goldens["wander_approx"], TOL, "wander_approx")
    assert_close(out, func_goldens["wander_out"], TOL, "wander_out")
