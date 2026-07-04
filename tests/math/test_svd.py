"""Golden parity: SVD with sign canonicalization.

The golden ``svd_U/S/V`` come straight from MATLAB ``svd`` — its arbitrary
per-column signs are canonicalized with the *same* rule applied to the Python
output, so the two agree column-for-column.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.math.svd import canonicalize_signs, svd_canon
from tests.golden import assert_close

TOL = 1e-9


@pytest.mark.golden
def test_svd_canon_matches_golden(func_goldens: dict[str, Any]) -> None:
    u, s, v = svd_canon(func_goldens["svd_XYZ"], full_matrices=False)
    gu, gs, gv = canonicalize_signs(
        func_goldens["svd_U"], func_goldens["svd_S"], func_goldens["svd_V"]
    )
    assert_close(s, gs, TOL, "svd_S")
    assert_close(u, gu, TOL, "svd_U")
    assert_close(v, gv, TOL, "svd_V")


@pytest.mark.golden
def test_svd_reconstruction(func_goldens: dict[str, Any]) -> None:
    xyz = np.asarray(func_goldens["svd_XYZ"], dtype=float)
    u, s, v = svd_canon(xyz, full_matrices=False)
    recon = u @ np.diag(s) @ v.T
    assert_close(recon, xyz, TOL, "svd_recon")


def test_canonicalize_recovers_flipped_signs(func_goldens: dict[str, Any]) -> None:
    # Flipping every column (simulating opposite-sign LAPACK) must be undone.
    u = np.asarray(func_goldens["svd_U"], dtype=float)
    v = np.asarray(func_goldens["svd_V"], dtype=float)
    s = np.asarray(func_goldens["svd_S"], dtype=float)
    base_u, _, base_v = canonicalize_signs(u, s, v)
    flip_u, _, flip_v = canonicalize_signs(-u, s, -v)
    assert_close(flip_u, base_u, 0.0, "flip_U")
    assert_close(flip_v, base_v, 0.0, "flip_V")
