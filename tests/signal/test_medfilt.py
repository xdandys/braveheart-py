"""Golden parity: MATLAB medfilt1 (odd + even windows)."""

from __future__ import annotations

from typing import Any

import pytest

from braveheart.signal.medfilt import medfilt1
from tests.golden import assert_close

TOL = 1e-12


@pytest.mark.golden
@pytest.mark.parametrize("n", [5, 6, 11])
def test_medfilt1(func_goldens_extra: dict[str, Any], n: int) -> None:
    got = medfilt1(func_goldens_extra["vm"], n)
    assert_close(got, func_goldens_extra[f"medfilt1_{n}"], TOL, f"medfilt1_{n}")
