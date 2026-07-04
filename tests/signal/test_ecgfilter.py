"""Golden parity: ``ecgfilter`` (wander_remove + wden 12-lead filtering).

Also covers the ``wander_remove`` ``n == 0`` auto-level branch added for Stage 3.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.signal.ecgfilter import LEAD_ORDER, ecgfilter
from braveheart.signal.wander import wander_remove
from tests.golden import assert_close

TOL = 1e-9


def _leads(g: dict[str, Any]) -> dict[str, np.ndarray]:
    raw = np.asarray(g["raw_leads"], dtype=float)
    return {name: raw[i] for i, name in enumerate(LEAD_ORDER)}


def _stack(out: dict[str, np.ndarray]) -> np.ndarray:
    return np.vstack([out[name] for name in LEAD_ORDER])


@pytest.mark.golden
def test_ecgfilter_both(func_goldens_stage3: dict[str, Any]) -> None:
    g = func_goldens_stage3
    out, lvl = ecgfilter(
        _leads(g), float(g["hz"]), 60,
        1, int(g["ecgfilter_wl"]), "sym4",
        1, int(g["ecgfilter_wllf"]), "db4",
    )  # fmt: skip
    assert lvl == int(g["ecgfilter_both_lvl"])
    assert_close(_stack(out), g["ecgfilter_both"], TOL, "ecgfilter_both")


@pytest.mark.golden
def test_ecgfilter_hf_only(func_goldens_stage3: dict[str, Any]) -> None:
    g = func_goldens_stage3
    out, lvl = ecgfilter(
        _leads(g), float(g["hz"]), 60,
        1, int(g["ecgfilter_wl"]), "sym4",
        0, int(g["ecgfilter_wllf"]), "db4",
    )  # fmt: skip
    assert lvl == "N/A"  # LF pass disabled
    assert_close(_stack(out), g["ecgfilter_hf"], TOL, "ecgfilter_hf")


@pytest.mark.golden
def test_ecgfilter_lf_only(func_goldens_stage3: dict[str, Any]) -> None:
    g = func_goldens_stage3
    out, lvl = ecgfilter(
        _leads(g), float(g["hz"]), 60,
        0, int(g["ecgfilter_wl"]), "sym4",
        1, int(g["ecgfilter_wllf"]), "db4",
    )  # fmt: skip
    assert lvl == int(g["ecgfilter_lf_lvl"])
    assert_close(_stack(out), g["ecgfilter_lf"], TOL, "ecgfilter_lf")


@pytest.mark.golden
def test_wander_remove_auto_level(func_goldens_stage3: dict[str, Any]) -> None:
    g = func_goldens_stage3
    from braveheart.math.arrays import mirror

    out, approx, _max_lvl = wander_remove(
        mirror(g["wander_auto_in"]), "db4", 0,
        freq=float(g["hz"]), hr=float(g["wander_auto_hr"]),
    )  # fmt: skip
    assert_close(out, g["wander_auto_out"], TOL, "wander_auto_out")
    assert_close(approx, g["wander_auto_approx"], TOL, "wander_auto_approx")
