"""Golden parity: MODWT wavelet denoising (wden modwtsqtwolog/s/mln)."""

from __future__ import annotations

from typing import Any

import pytest

from braveheart.signal.wden import wden
from tests.golden import assert_close

TOL = 1e-8


@pytest.mark.golden
def test_wden_out(func_goldens: dict[str, Any]) -> None:
    got = wden(func_goldens["wden_in"], level=10, wname="db4")
    assert_close(got, func_goldens["wden_out"], TOL, "wden_out")


def test_wden_rejects_unported_options() -> None:
    with pytest.raises(NotImplementedError):
        wden([1.0, 2.0, 3.0], tptr="sqtwolog")
