"""Golden parity: ``baseline_shift_hfs`` and ``baseline_voltage``."""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.signal.baseline import LEAD_ORDER, baseline_shift_hfs, baseline_voltage
from tests.golden import assert_close

TOL = 1e-9


@pytest.mark.golden
def test_baseline_shift_hfs(func_goldens_stage3: dict[str, Any]) -> None:
    g = func_goldens_stage3
    raw = np.asarray(g["raw_leads"], dtype=float)
    leads = {name: raw[i] for i, name in enumerate(LEAD_ORDER)}
    qrs = (
        np.atleast_1d(np.asarray(g["bshift_qrs"], dtype=int)) - 1
    )  # 1-based -> 0-based
    out, shifts = baseline_shift_hfs(leads, float(g["hz"]), qrs)
    stacked = np.vstack([out[name] for name in LEAD_ORDER])
    assert_close(stacked, g["bshift_leads"], TOL, "bshift_leads")
    assert_close(shifts, g["bshift_shifts"], TOL, "bshift_shifts")


@pytest.mark.golden
def test_baseline_voltage(func_goldens_stage3: dict[str, Any]) -> None:
    g = func_goldens_stage3
    got = baseline_voltage(g["bv_vm"], float(g["hz"]), int(g["bv_tend"]) - 1)
    assert_close(got, float(g["bv_baseline"]), TOL, "bv_baseline")
