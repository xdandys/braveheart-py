"""Golden parity: MATLAB quantile / prctile / median(omitnan)."""

from __future__ import annotations

from typing import Any

import pytest

from braveheart.math.quantile import (
    matlab_median_omitnan,
    matlab_prctile,
    matlab_quantile,
)
from tests.golden import assert_close

TOL = 1e-10


@pytest.mark.golden
def test_quantile_scalar_n(func_goldens: dict[str, Any]) -> None:
    got = matlab_quantile(func_goldens["vm"], 100)
    assert_close(got, func_goldens["quantile_100"], TOL, "quantile_100")


@pytest.mark.golden
def test_prctile_vector(func_goldens: dict[str, Any]) -> None:
    got = matlab_prctile(func_goldens["vm"], [25, 75])
    assert_close(got, func_goldens["prctile_25_75"], TOL, "prctile_25_75")


@pytest.mark.golden
def test_median_omitnan(func_goldens: dict[str, Any]) -> None:
    got = matlab_median_omitnan(func_goldens["vm"])
    assert_close(got, func_goldens["median_omitnan"], TOL, "median_omitnan")
