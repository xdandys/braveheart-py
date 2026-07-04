"""Golden parity: curve_length, norm_corr, resamp_loc, medianbeat."""

from __future__ import annotations

from typing import Any

import pytest

from braveheart.math.curves import curve_length, medianbeat, norm_corr, resamp_loc
from tests.golden import assert_close

TOL = 1e-9


@pytest.mark.golden
def test_curve_length_full(func_goldens_layer0: dict[str, Any]) -> None:
    g = func_goldens_layer0
    got = curve_length(g["X"], g["Y"], g["Z"], 1, int(g["N"]))
    assert_close(got, g["curve_length_all"], TOL, "curve_length_all")


@pytest.mark.golden
def test_curve_length_window(func_goldens_layer0: dict[str, Any]) -> None:
    g = func_goldens_layer0
    got = curve_length(g["X"], g["Y"], g["Z"], int(g["q"]), int(g["tend"]))
    assert_close(got, g["curve_length_qt"], TOL, "curve_length_qt")


@pytest.mark.golden
def test_norm_corr(func_goldens_layer0: dict[str, Any]) -> None:
    g = func_goldens_layer0
    got = norm_corr(g["norm_corr_a"], g["norm_corr_b"])
    assert_close(got, g["norm_corr"], TOL, "norm_corr")


@pytest.mark.golden
@pytest.mark.parametrize(
    ("f0", "sa", "key"),
    [
        (250, 100, "resamp_loc_250"),
        (997, 100, "resamp_loc_997"),
        (500, 137, "resamp_loc_same"),
    ],
)
def test_resamp_loc(
    func_goldens_layer0: dict[str, Any], f0: int, sa: int, key: str
) -> None:
    got = resamp_loc(500, f0, sa)
    assert_close(got, func_goldens_layer0[key], 0.0, key)


@pytest.mark.golden
def test_medianbeat(func_goldens_layer0: dict[str, Any]) -> None:
    g = func_goldens_layer0
    medbeat, beatsig = medianbeat(
        g["medianbeat_signal"], g["medianbeat_startb"], g["medianbeat_endb"]
    )
    assert_close(medbeat, g["medianbeat_medbeat"], TOL, "medbeat")
    assert_close(beatsig, g["medianbeat_beatsig"], TOL, "beatsig")


def test_norm_corr_guards_empty_and_all_nan() -> None:
    import math

    assert math.isnan(norm_corr([], [1.0, 2.0]))
    assert math.isnan(norm_corr([float("nan")], [float("nan")]))
