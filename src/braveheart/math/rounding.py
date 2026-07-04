"""MATLAB ``round`` — round half away from zero (MATLAB parity).

MATLAB ``round`` breaks ties away from zero (``round(2.5)=3``, ``round(-2.5)=-3``),
whereas NumPy / Python round half to even (banker's rounding). Several fiducial-
index computations (``center_of_mass``, ``resamp_loc``) depend on the MATLAB
behaviour, so they route through :func:`matlab_round`.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt


def matlab_round(x: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """Round half away from zero, elementwise (MATLAB ``round``)."""
    # MATLAB-parity: do not change without re-running the golden
    arr = np.asarray(x, dtype=float)
    return np.sign(arr) * np.floor(np.abs(arr) + 0.5)
