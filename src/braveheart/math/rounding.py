"""MATLAB ``round`` — round half away from zero (MATLAB parity).

MATLAB ``round`` breaks ties away from zero (``round(2.5)=3``, ``round(-2.5)=-3``),
whereas NumPy / Python round half to even (banker's rounding). Several fiducial-
index computations (``center_of_mass``, ``resamp_loc``) depend on the MATLAB
behaviour, so they route through :func:`matlab_round`.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

import numpy as np
import numpy.typing as npt


def _round_decimals(value: float, decimals: int) -> float:
    """One MATLAB ``round(x, n)``, ``n != 0`` — see :func:`matlab_round`."""
    if not np.isfinite(value):
        return value
    # Quantize the *shortest decimal representation*, not the raw binary value. MATLAB
    # does the same: round(1.005, 2) is 1.01 even though 1.005 is stored as
    # 1.00499999999999989..., which a naive `floor(x*100 + 0.5)/100` would send to 1.00.
    quantum = Decimal(1).scaleb(-decimals)
    # repr(float(v)), not repr(v): a numpy scalar reprs as "np.float64(1.005)".
    shortest = Decimal(repr(float(value)))
    return float(shortest.quantize(quantum, rounding=ROUND_HALF_UP))


def matlab_round(x: npt.ArrayLike, decimals: int = 0) -> npt.NDArray[np.float64]:
    """Round half away from zero, elementwise (MATLAB ``round(x)`` / ``round(x, n)``).

    ``decimals`` is MATLAB's optional second argument, added for the GUI's measurement
    table (which rounds to 2/3/4 places). It defaults to ``0``, which keeps the original
    branch below **bit-for-bit** — every existing caller and golden is untouched.
    """
    arr = np.asarray(x, dtype=float)
    if decimals == 0:
        # MATLAB-parity: do not change without re-running the golden
        return np.sign(arr) * np.floor(np.abs(arr) + 0.5)
    rounded = [_round_decimals(v, decimals) for v in arr.ravel()]
    return np.asarray(rounded, dtype=float).reshape(arr.shape)
