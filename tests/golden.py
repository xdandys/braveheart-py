"""Reusable golden-parity helpers shared across the test suite.

All on-disk test data lives under ``tests/data/`` so the suite is self-contained
and anchored to this file's location (works from any working directory):

* ``goldens/`` — the MATLAB golden ``.mat`` vectors (the regression oracle).
* ``ecg/muse/`` — the vendored GE MUSE ``example{1..4}.xml`` inputs.
* ``ecg/edf/`` — the 4 pathological 200 Hz EDF resilience fixtures.

Import these directly in tests, e.g. ``from tests.golden import assert_close``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from scipy.io import loadmat

# tests/golden.py -> repo root is one level up.
REPO_ROOT = Path(__file__).resolve().parent.parent

# Consolidated test-data tree (anchored to tests/, not the repo root).
DATA_DIR = Path(__file__).resolve().parent / "data"
GOLDENS_DIR = DATA_DIR / "goldens"
MUSE_DIR = DATA_DIR / "ecg" / "muse"
EDF_DIR = DATA_DIR / "ecg" / "edf"
# Synthetic MUSE XML carrying a <PatientDemographics> block (the bundled MUSE
# examples are de-identified). Kept out of MUSE_DIR so the corpus-iterating tests
# still see exactly the four example{1..4}.xml files. See data/PROVENANCE.md.
DEMO_DIR = DATA_DIR / "ecg" / "demographics"


def load_golden(name: str) -> dict[str, Any]:
    """Load a golden ``.mat`` file from ``tests/data/goldens/``.

    ``squeeze_me`` + ``struct_as_record=False`` gives the ergonomic MATLAB-ish
    layout (scalars unwrapped, structs as attribute objects) the ported units
    are validated against.
    """
    path = GOLDENS_DIR / name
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
