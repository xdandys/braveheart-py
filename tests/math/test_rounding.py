"""``matlab_round`` — MATLAB ``round(x)`` / ``round(x, n)``.

The ``decimals`` argument was added in D3 (the GUI's measurement table rounds to 2/3/4
places). It must leave the zero-decimal behaviour every golden depends on untouched.
"""

from __future__ import annotations

import numpy as np
import pytest

from braveheart.math import matlab_round


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (2.5, 3.0),  # MATLAB breaks ties AWAY from zero, unlike numpy's banker's round
        (-2.5, -3.0),
        (0.5, 1.0),
        (1.5, 2.0),  # numpy would give 2.0 here too, but 0.5 -> 0.0
        (8.5, 9.0),  # the IQR case that D1 hit in the Section-3 stats table
        (2.4, 2.0),
        (-2.4, -2.0),
        (0.0, 0.0),
    ],
)
def test_round_half_away_from_zero(value: float, expected: float) -> None:
    assert float(matlab_round(value)) == expected


def test_elementwise() -> None:
    got = matlab_round([2.5, -2.5, 0.4])
    np.testing.assert_array_equal(got, [3.0, -3.0, 0.0])


@pytest.mark.parametrize(
    ("value", "decimals", "expected"),
    [
        # Oracle: MATLAB R2026a `round(v, n)`. The first four are the cases a naive
        # floor(x*10^n + 0.5)/10^n gets WRONG — 1.005 is stored as 1.004999...9, so
        # scaling sends it below the tie, but MATLAB (like us) rounds the shortest
        # decimal representation and lands on 1.01.
        (1.005, 2, 1.01),
        (0.145, 2, 0.15),
        (-0.145, 2, -0.15),
        (1.115, 2, 1.12),
        (2.675, 2, 2.68),
        (0.615, 2, 0.62),
        (12345.675, 2, 12345.68),
        (1.0049999999, 2, 1.0),  # genuinely below the tie — stays down
        (1.2345, 2, 1.23),
        (8.835, 3, 8.835),
        (123.4567, 3, 123.457),
        (0.0001235, 4, 0.0001),
        (1e-9, 4, 0.0),
        (2.5, 0, 3.0),  # explicit decimals=0 == the default
    ],
)
def test_decimals(value: float, decimals: int, expected: float) -> None:
    assert float(matlab_round(value, decimals)) == pytest.approx(expected)


@pytest.mark.parametrize("value", [np.nan, np.inf, -np.inf])
def test_decimals_pass_through_non_finite(value: float) -> None:
    got = float(matlab_round(value, 2))
    assert (got != got) if value != value else (got == value)


def test_decimals_elementwise_keeps_shape() -> None:
    got = matlab_round([[1.005, 0.145], [2.675, 1.2345]], 2)
    np.testing.assert_allclose(got, [[1.01, 0.15], [2.68, 1.23]])


def test_default_decimals_is_exact() -> None:
    """decimals=0 scales by 1.0, so it must not perturb any existing caller."""
    x = np.linspace(-10, 10, 401)
    np.testing.assert_array_equal(matlab_round(x, 0), matlab_round(x))
