"""Golden parity: VCG vector/integration leaf functions."""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.math.derivatives import deriv5
from braveheart.math.vectors import (
    max_vector,
    mean_vector,
    mean_vector_leadmorph,
    min_max_locs,
    saiqrst,
    shift_xyz,
    vm_integral,
)
from tests.golden import assert_close

TOL = 1e-9
BASELINES = ["zero_baseline", "Avg"]


@pytest.mark.golden
def test_max_vector(func_goldens_layer0: dict[str, Any]) -> None:
    g = func_goldens_layer0
    got = max_vector(
        g["X"], g["Y"], g["Z"], 0, 0, 0, float(g["sample_time"]), int(g["qend"])
    )
    assert_close(got, g["max_vector"], TOL, "max_vector")


@pytest.mark.golden
@pytest.mark.parametrize("bf", BASELINES)
def test_mean_vector(func_goldens_layer0: dict[str, Any], bf: str) -> None:
    g = func_goldens_layer0
    got = mean_vector(
        g["X"], g["Y"], g["Z"], float(g["sample_time"]), int(g["qend"]), bf
    )
    assert_close(got, g[f"mean_vector_{bf}"], TOL, f"mean_vector_{bf}")


@pytest.mark.golden
@pytest.mark.parametrize("bf", BASELINES)
def test_mean_vector_leadmorph(func_goldens_layer0: dict[str, Any], bf: str) -> None:
    g = func_goldens_layer0
    got = mean_vector_leadmorph(g["X"], float(g["sample_time"]), g["fidpts"], bf)
    assert_close(got, g[f"mean_vector_leadmorph_{bf}"], TOL, f"mvlm_{bf}")


@pytest.mark.golden
@pytest.mark.parametrize("bf", BASELINES)
def test_saiqrst(func_goldens_layer0: dict[str, Any], bf: str) -> None:
    g = func_goldens_layer0
    got = saiqrst(g["X"], g["Y"], g["Z"], g["VM"], float(g["sample_time"]), bf)
    assert_close(got, g[f"saiqrst_{bf}"], TOL, f"saiqrst_{bf}")


@pytest.mark.golden
@pytest.mark.parametrize("bf", BASELINES)
def test_vm_integral(func_goldens_layer0: dict[str, Any], bf: str) -> None:
    g = func_goldens_layer0
    got = vm_integral(g["VM"], int(g["qend"]), float(g["sample_time"]), bf)
    assert_close(got, g[f"vm_integral_{bf}"], TOL, f"vm_integral_{bf}")


@pytest.mark.golden
def test_min_max_locs(func_goldens_layer0: dict[str, Any]) -> None:
    g = func_goldens_layer0
    speed = deriv5(g["VM"], "t")
    speed[np.isnan(speed)] = 0.0
    max_ext, min_ext, median_val = min_max_locs(
        speed,
        int(g["min_max_locs_start"]),
        int(g["min_max_locs_stop"]),
        int(g["min_max_locs_B"]),
        float(g["hz"]),
    )
    assert_close(list(max_ext), g["min_max_max"], TOL, "min_max_max")
    assert_close(list(min_ext), g["min_max_min"], TOL, "min_max_min")
    assert_close(median_val, g["min_max_median"], TOL, "min_max_median")


# Stage 11 tranche 2 (FIXME Gap B): MATLAB max/min skip NaN, but on an all-NaN
# window MATLAB returns (NaN, index 1) instead of erroring. The port used
# np.nanargmax, which raises "All-NaN slice" -- on a degenerate median beat
# (qend == 1) that error propagated into a fully-NaN VCGCalc for 133720. The
# extremum value must be NaN, the location local, and no exception raised.
def test_min_max_locs_all_nan_window_no_raise() -> None:
    seg = np.array([np.nan, 1.0, 2.0, 3.0], dtype=float)
    # window S(start+B : stop) = S(1:1) -> just the NaN sample-1 placeholder
    max_ext, min_ext, median_val = min_max_locs(seg, 1, 1, 0, 200.0)
    assert np.isnan(max_ext.val) and np.isnan(min_ext.val)
    assert np.isnan(median_val)
    assert max_ext.loc_samp == 1 and min_ext.loc_samp == 1  # MATLAB index 1


@pytest.mark.golden
@pytest.mark.parametrize("flag", ["Avg", "Tend", "zero_origin"])
def test_shift_xyz(func_goldens_layer0: dict[str, Any], flag: str) -> None:
    g = func_goldens_layer0
    r = shift_xyz(g["X"], g["Y"], g["Z"], flag)
    assert_close([r.x_mid, r.y_mid, r.z_mid], g[f"shift_xyz_{flag}_mid"], TOL, "mid")
    assert_close(r.x, g[f"shift_xyz_{flag}_x"], TOL, "x")
    assert_close(
        [r.x_shift, r.y_shift, r.z_shift], g[f"shift_xyz_{flag}_shift"], TOL, "shift"
    )
