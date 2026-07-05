"""Round-trip tests for the PhysioNet CSV loader (Stage 7b).

Fabricated from the golden lead set (``func_goldens_stage3`` ``raw_leads``) in the
PhysioNet export layout (quoted header, units line, ``m:ss.SSSS`` time column), then
loaded back. Exercises the mV/uV gain and the timestamp-based Hz inference.
"""

from __future__ import annotations

import csv
from typing import Any

import numpy as np
import pytest

from braveheart.core.ecg12 import LEAD_ORDER
from braveheart.io import load_physionet_csv
from tests.golden import assert_close

# File column order: time, I, II, III, aVR, aVL, aVF, V1..V6 → golden rows below.
_COL_NAMES = ["'Elapsed time'", "'I'", "'II'", "'III'", "'aVR'", "'aVL'", "'aVF'"] + [
    f"'V{k}'" for k in range(1, 7)
]
_ROW_MAP = [0, 1, 2, 3, 5, 4, 6, 7, 8, 9, 10, 11]  # I,II,III,aVR,aVL,aVF,V1..V6
_HZ = 500


def _write_physionet_csv(path: Any, raw: np.ndarray, unit: str, scale: float) -> None:
    cols = raw[_ROW_MAP] * scale  # 12 × N in file order
    n = cols.shape[1]
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(_COL_NAMES)
        w.writerow([f"'{unit}'"] * len(_COL_NAMES))
        for j in range(n):
            t = j / _HZ
            w.writerow([f"0:{t:06.3f}", *(f"{cols[k, j]:.10g}" for k in range(12))])


@pytest.mark.golden
def test_physionet_csv_mv_roundtrip(
    func_goldens_stage3: dict[str, Any], tmp_path: Any
) -> None:
    raw = np.asarray(func_goldens_stage3["raw_leads"], dtype=float)
    path = tmp_path / "physionet.csv"
    _write_physionet_csv(path, raw, "mV", 1.0)

    ecg = load_physionet_csv(path)
    assert ecg.hz == 500
    assert ecg.units == "mV"
    assert ecg.length() == 5000
    for i, name in enumerate(LEAD_ORDER):
        # 10 significant figures in the fixture → tiny formatting error, not 0.
        assert_close(getattr(ecg, name), raw[i], 1e-6, f"lead {name}")


@pytest.mark.golden
def test_physionet_csv_uv_gain(
    func_goldens_stage3: dict[str, Any], tmp_path: Any
) -> None:
    raw = np.asarray(func_goldens_stage3["raw_leads"], dtype=float)
    path = tmp_path / "physionet_uv.csv"
    _write_physionet_csv(path, raw, "uV", 1000.0)  # µV values → gain 1/1000 → mV

    ecg = load_physionet_csv(path)
    assert ecg.units == "mV"
    for i, name in enumerate(LEAD_ORDER):
        assert_close(getattr(ecg, name), raw[i], 1e-6, f"lead {name}")


def test_physionet_csv_bad_units_raises(tmp_path: Any) -> None:
    path = tmp_path / "bad.csv"
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(_COL_NAMES)
        w.writerow(["'seconds'"] + ["'V'"] * (len(_COL_NAMES) - 1))  # volts, unknown
        w.writerow(["0:00.000", *["0"] * 12])
        w.writerow(["0:00.002", *["0"] * 12])
    with pytest.raises(ValueError, match="unknown units"):
        load_physionet_csv(path)
