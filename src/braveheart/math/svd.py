"""SVD with sign canonicalization (MATLAB parity for cross-platform comparison).

Replicates the ``svd`` calls in ``original/plane_svd.m`` and
``original/svd_twave.m``. MATLAB's ``[U,S,V] = svd(A)`` and ``numpy.linalg.svd``
both compute a valid ``A = U diag(s) V.T``, but the sign of each matched
singular-vector pair ``(U[:,k], V[:,k])`` is mathematically arbitrary and LAPACK
may pick opposite signs on different platforms (numpy also returns ``Vh = V.T``).
The singular *values* are unique, so only the vector signs need canonicalising.

Canonicalization rule: for each column k, force the largest-magnitude entry of
the right singular vector ``V[:,k]`` positive, applying the same scalar sign to
the paired ``U[:,k]`` so the reconstruction is preserved. Applying the identical
rule to both MATLAB's and numpy's output makes them agree column-for-column.

This is a *comparison/reproducibility* device, distinct from the anterior/
handedness convention ``plane_svd.m`` later imposes on V columns 1 and 3.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt


def _sign_of_dominant(col: npt.NDArray[np.float64]) -> float:
    """Sign (+1/-1) of the largest-magnitude entry of ``col``; +1 on ties/zero."""
    idx = int(np.argmax(np.abs(col)))
    s = np.sign(col[idx])
    return 1.0 if s == 0 else float(s)


def canonicalize_signs(
    u: npt.ArrayLike, s: npt.ArrayLike, v: npt.ArrayLike
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """Apply the dominant-entry sign rule to ``A = U diag(s) V.T``.

    ``u`` is (m, k), ``v`` is (n, k) — i.e. V, *not* V.T. Each matched column
    pair is sign-fixed so the dominant entry of each V column is positive; the
    reconstruction ``U diag(s) V.T`` is unchanged.
    """
    # MATLAB-parity: do not change without re-running the golden
    u_arr = np.array(u, dtype=float, copy=True)
    s_arr = np.asarray(s, dtype=float)
    v_arr = np.array(v, dtype=float, copy=True)
    for k in range(v_arr.shape[1]):
        if _sign_of_dominant(v_arr[:, k]) < 0:
            v_arr[:, k] *= -1.0
            u_arr[:, k] *= -1.0
    return u_arr, s_arr, v_arr


def svd_canon(
    a: npt.ArrayLike, full_matrices: bool = False
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """Economy SVD (like MATLAB ``svd(A,'econ')``) with canonical signs.

    Returns ``(U, s, V)`` with ``A ~= U @ diag(s) @ V.T`` and the sign of each
    singular-vector pair fixed by :func:`canonicalize_signs`.
    """
    arr = np.asarray(a, dtype=float)
    u, s, vh = np.linalg.svd(arr, full_matrices=full_matrices)
    return canonicalize_signs(u, s, vh.T)
