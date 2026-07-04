"""Golden parity: not-a-knot cubic spline (interp1_spline) + colon query."""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.math.interpolate import interp1_spline, stretch_x_query
from tests.golden import assert_close

TOL = 1e-10


@pytest.mark.golden
def test_interp1_spline_x(func_goldens: dict[str, Any]) -> None:
    got = interp1_spline(func_goldens["X"], func_goldens["interp_t"])
    assert_close(got, func_goldens["interp1_spline_X"], TOL, "interp1_spline_X")


@pytest.mark.golden
def test_interp1_spline_vm(func_goldens: dict[str, Any]) -> None:
    got = interp1_spline(func_goldens["vm"], func_goldens["interp_t"])
    assert_close(got, func_goldens["interp1_spline_VM"], TOL, "interp1_spline_VM")


@pytest.mark.golden
def test_stretch_x_query_matches_matlab_colon(func_goldens: dict[str, Any]) -> None:
    # interp_t = 1:0.5:N was generated with stretch factor 2.
    n = int(np.asarray(func_goldens["X"]).size)
    got = stretch_x_query(n, 2)
    assert_close(got, func_goldens["interp_t"], 0.0, "interp_t")
