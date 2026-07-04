"""Golden parity: 5-point-stencil derivatives (deriv5, deriv2nd5)."""

from __future__ import annotations

from typing import Any

import pytest

from braveheart.math.derivatives import deriv2nd5, deriv5
from tests.golden import assert_close

TOL = 1e-12


@pytest.mark.golden
def test_deriv5_taylor(func_goldens: dict[str, Any]) -> None:
    got = deriv5(func_goldens["deriv5_in"], "t")
    assert_close(got, func_goldens["deriv5_out_t"], TOL, "deriv5_t")


@pytest.mark.golden
def test_deriv5_parabolic(func_goldens: dict[str, Any]) -> None:
    got = deriv5(func_goldens["deriv5_in"], "p")
    assert_close(got, func_goldens["deriv5_out_p"], TOL, "deriv5_p")


@pytest.mark.golden
def test_deriv2nd5_taylor(func_goldens: dict[str, Any]) -> None:
    got = deriv2nd5(func_goldens["deriv5_in"], "t")
    assert_close(got, func_goldens["deriv2nd5_out_t"], TOL, "deriv2nd5_t")


@pytest.mark.golden
def test_deriv2nd5_parabolic(func_goldens: dict[str, Any]) -> None:
    got = deriv2nd5(func_goldens["deriv5_in"], "p")
    assert_close(got, func_goldens["deriv2nd5_out_p"], TOL, "deriv2nd5_p")


def test_deriv5_rejects_bad_mode() -> None:
    with pytest.raises(ValueError, match='"t" or "p"'):
        deriv5([1.0, 2.0, 3.0, 4.0, 5.0], "x")
