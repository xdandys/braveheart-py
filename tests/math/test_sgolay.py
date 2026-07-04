"""Golden parity: Savitzky-Golay differentiation matrix/derivative + polyfit."""

from __future__ import annotations

from typing import Any

import pytest

from braveheart.math.sgolay import matlab_polyfit, matlab_sgolay, sgolay_deriv1
from tests.golden import assert_close

TOL = 1e-9


@pytest.mark.golden
@pytest.mark.parametrize("framelen", [11, 21])
def test_sgolay_matrix(func_goldens_extra: dict[str, Any], framelen: int) -> None:
    got = matlab_sgolay(4, framelen)
    assert_close(
        got, func_goldens_extra[f"sgolay_g_{framelen}"], TOL, f"sgolay_g_{framelen}"
    )


@pytest.mark.golden
@pytest.mark.parametrize("framelen", [11, 21])
def test_sgolay_deriv1(func_goldens_extra: dict[str, Any], framelen: int) -> None:
    got = sgolay_deriv1(func_goldens_extra["vm"], 4, framelen)
    assert_close(
        got,
        func_goldens_extra[f"sgolay_deriv1_{framelen}"],
        TOL,
        f"sgolay_deriv1_{framelen}",
    )


@pytest.mark.golden
@pytest.mark.parametrize("deg", [1, 3])
def test_polyfit(func_goldens_extra: dict[str, Any], deg: int) -> None:
    got = matlab_polyfit(func_goldens_extra["polyfit_x"], func_goldens_extra["vm"], deg)
    assert_close(got, func_goldens_extra[f"polyfit_p{deg}"], TOL, f"polyfit_p{deg}")
