"""Reusable golden-parity helpers shared across the test suite.

The MATLAB golden vectors live in ``port_feasibility/reference/*.mat`` and are
referenced in place (single source of truth) rather than copied into the test
tree. ``REFERENCE_DIR`` is resolved from this file's location so tests run from
any working directory.

Import these directly in tests, e.g. ``from tests.golden import assert_close``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from scipy.io import loadmat

# tests/golden.py -> repo root is one level up.
REPO_ROOT = Path(__file__).resolve().parent.parent
REFERENCE_DIR = REPO_ROOT / "port_feasibility" / "reference"


def load_golden(name: str) -> dict[str, Any]:
    """Load a golden ``.mat`` file from the reference directory.

    ``squeeze_me`` + ``struct_as_record=False`` gives the ergonomic MATLAB-ish
    layout (scalars unwrapped, structs as attribute objects) the ported units
    are validated against.
    """
    path = REFERENCE_DIR / name
    if not path.is_file():
        raise FileNotFoundError(f"golden not found: {path}")
    return loadmat(path, squeeze_me=True, struct_as_record=False)


def assert_close(
    actual: Any,
    expected: Any,
    tol: float,
    name: str = "",
) -> float:
    """Assert ``max|actual - expected| <= tol`` and return the achieved max|Δ|.

    This is the parity-discipline helper every Stage-2+ golden test calls: it
    reports the observed worst-case error in the failure message so the actual
    tolerance is always visible. Matching NaN positions count as equal (MATLAB
    NaN fallbacks are meaningful).
    """
    a = np.asarray(actual, dtype=float)
    e = np.asarray(expected, dtype=float)
    if a.shape != e.shape:
        raise AssertionError(
            f"{name or 'array'}: shape mismatch actual{a.shape} vs expected{e.shape}"
        )
    diff = np.abs(a - e)
    both_nan = np.isnan(a) & np.isnan(e)
    diff = np.where(both_nan, 0.0, diff)
    max_delta = float(np.nanmax(diff)) if diff.size else 0.0
    if not (max_delta <= tol):
        raise AssertionError(
            f"{name or 'array'}: max|Δ| = {max_delta:.3e} exceeds tol {tol:.3e}"
        )
    return max_delta
