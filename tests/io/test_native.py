"""Round-trip tests for the native/text loaders (Stage 7a).

No real public sample exists in-repo for these two formats, so each is validated by
writing a fixture built from the golden lead set (``func_goldens_stage3`` ``raw_leads``)
and loading it back — a self-validating round-trip at ``max|Δ| = 0``.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest
from scipy.io import savemat

from braveheart.core.ecg12 import LEAD_ORDER
from braveheart.io import load_braveheart_mat, load_unformatted
from tests.golden import assert_close


@pytest.mark.golden
def test_braveheart_mat_roundtrip(
    func_goldens_stage3: dict[str, Any], tmp_path: Any
) -> None:
    raw = np.asarray(func_goldens_stage3["raw_leads"], dtype=float)  # 12 × 5000
    ecg_raw = {name: raw[i] for i, name in enumerate(LEAD_ORDER)}
    ecg_raw["hz"] = 500.0
    savemat(str(tmp_path / "bh.mat"), {"data": {"ecg_raw": ecg_raw}})

    ecg = load_braveheart_mat(tmp_path / "bh.mat")
    assert ecg.hz == 500
    assert ecg.units == "mV"
    for i, name in enumerate(LEAD_ORDER):
        assert_close(getattr(ecg, name), raw[i], 0.0, f"lead {name}")


@pytest.mark.golden
def test_unformatted_roundtrip(
    func_goldens_stage3: dict[str, Any], tmp_path: Any
) -> None:
    raw = np.asarray(func_goldens_stage3["raw_leads"], dtype=float)  # 12 × 5000
    # Columns = leads (canonical order); first row = sampling frequency for each lead.
    cols = raw.T  # 5000 × 12
    freq_row = np.full((1, 12), 500.0)
    table = np.vstack([freq_row, cols])
    path = tmp_path / "ecg.txt"
    np.savetxt(str(path), table, fmt="%.18e")

    ecg = load_unformatted(path)
    assert ecg.hz == 500
    assert ecg.units == "mV"
    assert ecg.length() == 5000
    for i, name in enumerate(LEAD_ORDER):
        assert_close(getattr(ecg, name), raw[i], 0.0, f"lead {name}")


def test_unformatted_too_few_columns(tmp_path: Any) -> None:
    path = tmp_path / "short.txt"
    np.savetxt(str(path), np.zeros((3, 5)))
    with pytest.raises(ValueError, match="at least 12 columns"):
        load_unformatted(path)


def test_unformatted_frequency_mismatch(tmp_path: Any) -> None:
    table = np.ones((4, 12))
    table[0, 3] = 250.0  # a lead disagreeing on the frequency header
    path = tmp_path / "badfreq.txt"
    np.savetxt(str(path), table)
    with pytest.raises(ValueError, match="frequency error"):
        load_unformatted(path)
