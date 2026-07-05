"""Round-trip tests for the BIDMC / rdsamp text loader (Stage 7b).

Fabricated from the golden lead set (``func_goldens_stage3`` ``raw_leads``): the
BIDMC layout (index column + 12 leads, 200 units/mV) and the WFDB ``rdsamp`` layout
(time column + 16 columns with the aVR,aVL,aVF ordering) are written and read back
at ``max|Δ| = 0``.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.core.ecg12 import LEAD_ORDER
from braveheart.io import load_bidmc
from braveheart.io.loaders.bidmc import load_ecg
from tests.golden import assert_close


@pytest.mark.golden
def test_bidmc_roundtrip(func_goldens_stage3: dict[str, Any], tmp_path: Any) -> None:
    raw = np.asarray(func_goldens_stage3["raw_leads"], dtype=float)  # 12 × 5000
    n = raw.shape[1]
    # col 0 = sample index; cols 1..12 = the 12 leads (canonical order) × 200 u/mV.
    table = np.column_stack([np.arange(n), raw.T * 200.0])
    path = tmp_path / "bidmc.txt"
    np.savetxt(str(path), table)

    ecg = load_bidmc(path)
    assert ecg.hz == 500
    assert ecg.units == "mV"
    assert ecg.length() == n
    for i, name in enumerate(LEAD_ORDER):
        assert_close(getattr(ecg, name), raw[i], 1e-12, f"lead {name}")


@pytest.mark.golden
def test_rdsamp_roundtrip(func_goldens_stage3: dict[str, Any], tmp_path: Any) -> None:
    raw = np.asarray(func_goldens_stage3["raw_leads"], dtype=float)
    n = raw.shape[1]
    # time, I, II, III, aVR, aVL, aVF, V1..V6, VM, X, Y, Z  (aVL before aVF).
    limb_rdsamp = raw[[0, 1, 2, 3, 5, 4]]  # I,II,III,aVR,aVL,aVF
    precordial = raw[6:12]
    extras = np.zeros((4, n))  # VM, X, Y, Z (dropped by the loader)
    table = np.column_stack([np.arange(n), limb_rdsamp.T, precordial.T, extras.T])
    path = tmp_path / "rdsamp.txt"
    np.savetxt(str(path), table)

    ecg = load_ecg(path, "rdsamp_format", unitspermv=1.0, hz=500.0)
    for i, name in enumerate(LEAD_ORDER):
        assert_close(getattr(ecg, name), raw[i], 1e-12, f"lead {name}")


def test_bidmc_too_few_columns_raises(tmp_path: Any) -> None:
    path = tmp_path / "short.txt"
    np.savetxt(str(path), np.zeros((5, 8)))
    with pytest.raises(ValueError, match=">= 13 columns"):
        load_bidmc(path)


def test_load_ecg_unknown_source_raises(tmp_path: Any) -> None:
    path = tmp_path / "x.txt"
    np.savetxt(str(path), np.zeros((5, 20)))
    with pytest.raises(ValueError, match="unknown source"):
        load_ecg(path, "bogus_format")
