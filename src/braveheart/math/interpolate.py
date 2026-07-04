"""MATLAB ``interp1(V, Xq, 'spline')`` not-a-knot cubic spline (MATLAB parity).

Ports the 2-argument spline interpolation in ``original/VCG.m:151`` (``stretch_x``)::

    interp_t     = 1:delta:length(obj.X);
    stretched_X  = interp1(obj.X, interp_t, 'spline');

In the 2-argument form ``interp1(V, Xq, 'spline')`` the sample points are
implicitly ``1:length(V)`` (1-based) and ``Xq`` are fractional 1-based indices.
MATLAB's ``'spline'`` is a **not-a-knot** cubic spline, which is exactly
``scipy.interpolate.CubicSpline(bc_type='not-a-knot')`` — *not* ``'natural'``.
"""

from __future__ import annotations

from typing import cast

import numpy as np
import numpy.typing as npt
from scipy.interpolate import CubicSpline


def interp1_spline(v: npt.ArrayLike, xq: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """MATLAB ``interp1(V, Xq, 'spline')``, 2-argument form.

    ``v`` are sample values on the implicit grid ``1..len(v)`` (1-based); ``xq``
    are query points as fractional 1-based indices.
    """
    # MATLAB-parity: do not change without re-running the golden
    values = np.asarray(v, dtype=float)
    query = np.asarray(xq, dtype=float)
    n = values.shape[0]
    grid = np.arange(1, n + 1, dtype=float)  # 1-based sample points
    spline = CubicSpline(grid, values, bc_type="not-a-knot")
    return cast("npt.NDArray[np.float64]", np.asarray(spline(query), dtype=np.float64))


def stretch_x_query(n: int, stretch_factor: float) -> npt.NDArray[np.float64]:
    """Build ``interp_t = 1:1/stretch_factor:n`` with MATLAB colon semantics."""
    delta = 1.0 / stretch_factor
    # MATLAB 1:delta:n — inclusive endpoint governed by floating steps.
    count = int(np.floor((n - 1) / delta + 1e-10))
    return np.asarray(1.0 + delta * np.arange(count + 1), dtype=np.float64)
