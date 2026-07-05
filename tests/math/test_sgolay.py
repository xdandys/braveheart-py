"""Golden parity: Savitzky-Golay differentiation matrix/derivative + polyfit."""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.math.sgolay import (
    _conv_same_matlab,
    matlab_polyfit,
    matlab_sgolay,
    sgolay_deriv1,
)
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


# --- Stage 11 (FIXME Bug #1): conv 'same' with kernel longer than signal ------
# numpy's convolve(mode="same") returns max(len(x), len(k)) samples; MATLAB
# conv(...,'same') returns len(x). When baseline_shift_hfs' sgolay framelen
# exceeds the inter-QRS segment (low-rate / few-beat records like
# converted_20250831_133530.edf) the port must match MATLAB, not numpy.


@pytest.mark.golden
def test_conv_same_kernel_longer_than_signal(
    func_goldens_stage11: dict[str, Any],
) -> None:
    g = func_goldens_stage11["G"]
    x = np.asarray(g.convsame_x, dtype=float)
    k = np.asarray(g.convsame_k, dtype=float)
    got = _conv_same_matlab(x, k)
    assert got.shape == x.shape  # sized to the signal, not the kernel
    assert_close(got, g.convsame_out, TOL, "conv_same_long_kernel")


def test_conv_same_matches_numpy_when_kernel_shorter() -> None:
    """No-op vs numpy mode="same" when len(k) <= len(x) (existing goldens safe)."""
    rng = np.arange(1.0, 12.0)
    k = np.array([0.25, 0.5, 0.25])
    assert_close(_conv_same_matlab(rng, k), np.convolve(rng, k, mode="same"), 0.0)
