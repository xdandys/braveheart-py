"""ECG->VCG transform matrices and application (MATLAB parity).

Ports ``original/korsmatrix.m``, ``original/dowermatrix.m`` and
``original/ecgtransform.m``. Both matrices map the eight measured leads
``[V1 V2 V3 V4 V5 V6 I II]`` to the ``[X; Y; Z]`` VCG. The constants are
transcribed verbatim from the MATLAB source (the packaged ``transform_mats.csv``
is an empty stub).
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

# Kors regression matrix (original/korsmatrix.m), leads [V1..V6, I, II] -> [X;Y;Z].
_KORS = np.array(
    [
        [-0.13, 0.05, -0.01, 0.14, 0.06, 0.54, 0.38, -0.07],
        [0.06, -0.02, -0.05, 0.06, -0.17, 0.13, -0.07, 0.93],
        [-0.43, -0.06, -0.14, -0.20, -0.11, 0.31, 0.11, -0.23],
    ],
    dtype=float,
)

# Inverse Dower matrix (original/dowermatrix.m), same lead order.
_DOWER = np.array(
    [
        [-0.172, -0.074, 0.122, 0.231, 0.239, 0.194, 0.156, -0.010],
        [0.057, -0.019, -0.106, -0.022, 0.041, 0.048, -0.227, 0.887],
        [-0.229, -0.310, -0.246, -0.063, 0.055, 0.108, 0.022, 0.102],
    ],
    dtype=float,
)


def korsmatrix() -> npt.NDArray[np.float64]:
    """Return the 3x8 Kors matrix (leads [V1..V6, I, II] -> [X;Y;Z])."""
    return _KORS.copy()


def dowermatrix() -> npt.NDArray[np.float64]:
    """Return the 3x8 inverse Dower matrix (leads [V1..V6, I, II] -> [X;Y;Z])."""
    return _DOWER.copy()


def ecgtransform(
    l1: npt.ArrayLike,
    l2: npt.ArrayLike,
    v1: npt.ArrayLike,
    v2: npt.ArrayLike,
    v3: npt.ArrayLike,
    v4: npt.ArrayLike,
    v5: npt.ArrayLike,
    v6: npt.ArrayLike,
    transform_matrix: str,
) -> tuple[
    npt.NDArray[np.float64],
    npt.NDArray[np.float64],
    npt.NDArray[np.float64],
    npt.NDArray[np.float64],
]:
    """Transform 8 measured leads to VCG ``(X, Y, Z, VM)`` (``ecgtransform.m``).

    ``l1``/``l2`` are leads I and II; ``v1``..``v6`` the precordial leads. Column
    order of the assembled matrix ``E = [V1..V6, I, II]`` must match the transform
    matrices. ``transform_matrix`` is ``'Kors'`` or ``'Dower'``.
    """
    e = np.column_stack(
        [
            np.asarray(v1, dtype=float).ravel(),
            np.asarray(v2, dtype=float).ravel(),
            np.asarray(v3, dtype=float).ravel(),
            np.asarray(v4, dtype=float).ravel(),
            np.asarray(v5, dtype=float).ravel(),
            np.asarray(v6, dtype=float).ravel(),
            np.asarray(l1, dtype=float).ravel(),
            np.asarray(l2, dtype=float).ravel(),
        ]
    )
    if transform_matrix == "Dower":
        m = _DOWER
    elif transform_matrix == "Kors":
        m = _KORS
    else:
        raise ValueError(f"Unknown transform_matrix: {transform_matrix}")

    vcg = m @ e.T  # (3, n_samples)
    x = vcg[0, :].copy()
    y = vcg[1, :].copy()
    z = vcg[2, :].copy()
    vm = np.sqrt(x**2 + y**2 + z**2)
    return x, y, z, vm
