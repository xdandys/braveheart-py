"""Golden parity: 5-point-stencil derivatives (deriv5, deriv2nd5)."""

from __future__ import annotations

from typing import Any

import numpy as np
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


# --- Stage 11 (FIXME Bug #3): short-window guard -----------------------------
# deriv5.m/deriv2nd5.m write only the interior `der(3:end-2)`, which is empty for
# N < 5, so short inputs come back all-NaN. Regression for the batch crash on
# converted_20250831_200030.edf (energyoff -> deriv5 on a ~4-sample T window).


@pytest.mark.golden
@pytest.mark.parametrize("n", [3, 4])
@pytest.mark.parametrize("fam", ["t", "p"])
def test_deriv5_short_window_all_nan(
    func_goldens_stage11: dict[str, Any], n: int, fam: str
) -> None:
    g = func_goldens_stage11["G"]
    x = getattr(g, f"deriv5_n{n}_in")
    got = deriv5(x, fam)
    assert got.shape == np.asarray(x, dtype=float).shape
    assert np.isnan(got).all()  # MATLAB-parity: all-NaN for N<5
    assert_close(got, getattr(g, f"deriv5_n{n}_{fam}"), TOL, f"deriv5_n{n}_{fam}")


@pytest.mark.golden
@pytest.mark.parametrize("n", [3, 4])
@pytest.mark.parametrize("fam", ["t", "p"])
def test_deriv2nd5_short_window_all_nan(
    func_goldens_stage11: dict[str, Any], n: int, fam: str
) -> None:
    g = func_goldens_stage11["G"]
    x = getattr(g, f"deriv5_n{n}_in")
    got = deriv2nd5(x, fam)
    assert got.shape == np.asarray(x, dtype=float).shape
    assert np.isnan(got).all()
    assert_close(got, getattr(g, f"deriv2nd5_n{n}_{fam}"), TOL, f"deriv2nd5_n{n}_{fam}")


@pytest.mark.parametrize("n", [0, 1, 2, 3, 4])
@pytest.mark.parametrize("fam", ["t", "p"])
def test_derivatives_short_no_raise(n: int, fam: str) -> None:
    """N<5 (incl. the n<4 negative-slice regime) must not raise; returns all-NaN."""
    x = list(range(n))
    for got in (deriv5(x, fam), deriv2nd5(x, fam)):
        assert got.shape == (n,)
        assert np.isnan(got).all()
