"""SVD with sign canonicalization -- Python stand-in for MATLAB's svd() as used
in the Braveheart ECG project.

Replicates the singular value decomposition used in:
  original/plane_svd.m:41   [U,S,V]=svd(XYZ);  s = svd(XYZ);
  original/svd_twave.m:41    [U,~,~]=svd(X);    s=svd(X);

PROBLEM
-------
MATLAB's ``[U,S,V] = svd(A)`` and numpy's ``numpy.linalg.svd`` both compute a
valid factorisation ``A = U * diag(s) * V.T``, but the *sign* of each singular
vector (a matched column pair (U[:,k], V[:,k])) is mathematically arbitrary.
LAPACK on the two platforms may return opposite signs for any column, and
numpy returns ``Vh = V.T`` rather than ``V``. The singular *values* ``s`` are
unique (up to ~1e-12 numerical error), so those always agree; only the vector
signs need canonicalising before U / V can be compared element-wise.

CANONICALIZATION RULE
---------------------
For each column k, find the entry of the *right* singular vector V[:,k] with the
largest magnitude and force its sign positive. Whatever scalar sign we apply to
V[:,k] we apply to the paired U[:,k] as well, so the product U*diag(s)*V.T -- and
therefore the reconstruction of A -- is exactly preserved. Applying the SAME
rule to MATLAB's output and to numpy's output makes the two agree column for
column, to singular-value precision.

Note: this canonicalization is a *comparison / reproducibility* device. It is
NOT the anterior/left/right-handed sign convention that plane_svd.m later imposes
on V for its geometric interpretation (that is a separate, domain-specific rule
on columns 1 and 3 only). This module reproduces the raw svd() call and gives a
deterministic sign so cross-platform validation is possible.
"""

import numpy as np


def _sign_of_dominant(col):
    """Sign (+1/-1) of the largest-magnitude entry of ``col``; +1 on ties/zero."""
    idx = int(np.argmax(np.abs(col)))
    s = np.sign(col[idx])
    return 1.0 if s == 0 else float(s)


def canonicalize_signs(U, s, V):
    """Apply the dominant-entry sign rule to a decomposition A = U*diag(s)*V.T.

    Parameters
    ----------
    U : (m, k) ndarray -- left singular vectors (columns)
    s : (k,) ndarray   -- singular values (unchanged, returned for convenience)
    V : (n, k) ndarray -- right singular vectors (columns), i.e. NOT V.T

    Returns
    -------
    U, s, V with each matched column pair sign-fixed so the dominant entry of
    each V column is positive. The reconstruction U*diag(s)*V.T is unchanged.
    """
    U = np.array(U, dtype=float, copy=True)
    V = np.array(V, dtype=float, copy=True)
    for k in range(V.shape[1]):
        sign = _sign_of_dominant(V[:, k])
        if sign < 0:
            V[:, k] *= -1.0
            U[:, k] *= -1.0
    return U, s, V


def svd_canon(A, full_matrices=False):
    """Economy SVD of ``A`` (like MATLAB ``svd(A,'econ')``) with canonical signs.

    Returns (U, s, V) such that ``A ~= U @ diag(s) @ V.T`` and the sign of each
    singular-vector pair is fixed by :func:`canonicalize_signs`.

    ``full_matrices=False`` mirrors the Braveheart usage: plane_svd only needs
    the first 3 right vectors, and the golden svd_U was stored as (n_samples, 3).
    """
    A = np.asarray(A, dtype=float)
    U, s, Vh = np.linalg.svd(A, full_matrices=full_matrices)
    return canonicalize_signs(U, s, Vh.T)


def validate():
    import scipy.io as sio

    gold = "/media/nas/projekty/biopokusy/utils/braveheart_python/port_feasibility/reference/func_goldens.mat"
    m = sio.loadmat(gold, squeeze_me=True)
    XYZ = np.asarray(m["svd_XYZ"], dtype=float)
    gU = np.asarray(m["svd_U"], dtype=float)
    gS = np.asarray(m["svd_S"], dtype=float).ravel()
    gV = np.asarray(m["svd_V"], dtype=float)

    # Canonicalize the MATLAB golden with the SAME rule.
    gU_c, gS_c, gV_c = canonicalize_signs(gU, gS, gV)
    # Python side.
    pU, pS, pV = svd_canon(XYZ, full_matrices=False)

    err_S = float(np.max(np.abs(gS_c - pS)))
    err_U = float(np.max(np.abs(gU_c - pU)))
    err_V = float(np.max(np.abs(gV_c - pV)))
    # Reconstruction sanity: both sides rebuild XYZ.
    recon = pU @ np.diag(pS) @ pV.T
    err_recon = float(np.max(np.abs(recon - XYZ)))

    print(f"singular values         max|Δ| = {err_S:.3e}")
    print(f"U (left vectors)  canon  max|Δ| = {err_U:.3e}")
    print(f"V (right vectors) canon  max|Δ| = {err_V:.3e}")
    print(f"reconstruction U S V.T  max|Δ| = {err_recon:.3e}")

    # Demonstrate the sign rule is what does the work: flip every column of the
    # golden (simulating an opposite-sign LAPACK) and show canonicalization
    # recovers agreement.
    flipU = gU.copy(); flipV = gV.copy()
    flipU[:, ::1] *= -1.0; flipV[:, ::1] *= -1.0  # flip all columns
    fU_c, _, fV_c = canonicalize_signs(flipU, gS, flipV)
    err_flipU = float(np.max(np.abs(fU_c - pU)))
    err_flipV = float(np.max(np.abs(fV_c - pV)))
    print(f"sign-flipped golden -> U max|Δ| = {err_flipU:.3e} (rule recovers)")
    print(f"sign-flipped golden -> V max|Δ| = {err_flipV:.3e} (rule recovers)")

    return max(err_S, err_U, err_V)


if __name__ == "__main__":
    validate()
