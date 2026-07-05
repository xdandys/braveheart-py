"""Round-trip tests for the generic CSV loader (Stage 7b).

No real public sample exists in-repo, so the loader is validated by writing a CSV
built from the golden lead set (``func_goldens_stage3`` ``raw_leads``) in the
default ``generic_csv_params.csv`` layout and loading it back at ``max|Δ| = 0``.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.core.ecg12 import LEAD_ORDER
from braveheart.io import load_generic_csv
from braveheart.io.loaders import generic_csv
from tests.golden import assert_close

# Default params lead_order is "I II III AVR AVL AVF V1..V6" (F and L swapped vs the
# ECG12 canonical avR,avF,avL order), so map golden rows into that column order.
_FILE_ORDER = [0, 1, 2, 3, 5, 4, 6, 7, 8, 9, 10, 11]


def _write_cols_csv(path: Any, raw: np.ndarray) -> None:
    cols = raw[_FILE_ORDER].T  # 5000 × 12 in file (AVR,AVL,AVF) order
    np.savetxt(str(path), cols, delimiter=",", fmt="%.18e")


@pytest.mark.golden
def test_generic_csv_roundtrip(
    func_goldens_stage3: dict[str, Any], tmp_path: Any
) -> None:
    raw = np.asarray(func_goldens_stage3["raw_leads"], dtype=float)  # 12 × 5000
    path = tmp_path / "ecg.csv"
    _write_cols_csv(path, raw)

    ecg = load_generic_csv(path)
    assert ecg.hz == 500
    assert ecg.units == "mV"
    assert ecg.length() == 5000
    for i, name in enumerate(LEAD_ORDER):
        assert_close(getattr(ecg, name), raw[i], 0.0, f"lead {name}")


@pytest.mark.golden
def test_generic_csv_reconstructs_limb_leads(
    func_goldens_stage3: dict[str, Any], tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An 8-lead file (I, II, V1..V6) reconstructs limb leads to match the golden."""
    raw = np.asarray(func_goldens_stage3["raw_leads"], dtype=float)
    eight = raw[[0, 1, 6, 7, 8, 9, 10, 11]].T  # I, II, V1..V6
    path = tmp_path / "ecg8.csv"
    np.savetxt(str(path), eight, delimiter=",", fmt="%.18e")

    params = generic_csv.read_generic_csv_params()
    params.lead_order = "I II V1 V2 V3 V4 V5 V6"
    monkeypatch.setattr(generic_csv, "read_generic_csv_params", lambda: params)

    ecg = load_generic_csv(path)
    for i, name in enumerate(LEAD_ORDER):
        assert_close(getattr(ecg, name), raw[i], 1e-12, f"lead {name}")


def test_generic_csv_missing_precordial_raises(tmp_path: Any) -> None:
    path = tmp_path / "short.csv"
    np.savetxt(str(path), np.zeros((10, 11)), delimiter=",")  # only 11 of 12 columns
    with pytest.raises(ValueError, match="missing precordial"):
        load_generic_csv(path)
