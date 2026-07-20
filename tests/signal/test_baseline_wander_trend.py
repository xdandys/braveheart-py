"""Parity: the Noise Reduction figure's per-lead baseline-wander trend.

``baseline_wander_trend`` is a faithful composition of three primitives that are
each already golden against MATLAB to 1e-10 (``mirror``, ``wander_remove``'s
level-n *approximation*, ``middlethird``). Rather than re-capture a redundant
MATLAB oracle, this pins the exact wiring the figure depends on — mirror *before*
``wander_remove``, keep the 2nd return (approx, not the de-wandered signal),
``middlethird`` *after*, per lead by name — over real ECG leads. Getting any of
those wrong changes the trend; transitively, matching the manual chain == matching
``noise_reduction_figure.m:109-163``.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.math.arrays import middlethird, mirror
from braveheart.signal.wander import baseline_wander_trend, wander_remove
from tests.golden import assert_close

# ECG12 constructor order for the raw_leads matrix (== test_noise).
_ORDER = (
    "I", "II", "III", "avR", "avF", "avL",
    "V1", "V2", "V3", "V4", "V5", "V6",
)  # fmt: skip


def _leads(g: dict[str, Any]) -> dict[str, np.ndarray]:
    raw = np.asarray(g["raw_leads"], dtype=float)
    return {name: raw[i] for i, name in enumerate(_ORDER)}


def _manual(
    sig: np.ndarray, wavelet: str, level: int, hz: float, hr: float
) -> np.ndarray:
    _, approx, _ = wander_remove(mirror(sig), wavelet, level, freq=hz, hr=hr)
    return middlethird(approx)


@pytest.mark.golden
def test_baseline_wander_trend_default(func_goldens_stage3: dict[str, Any]) -> None:
    """db4 / level 10 (the Annoparams highpass defaults; hr unused when level > 0)."""
    g = _leads(func_goldens_stage3)
    hz = float(func_goldens_stage3["hz"])
    trend = baseline_wander_trend(g, hz, 60.0, "db4", 10)

    assert set(trend) == set(g)
    for name, sig in g.items():
        expected = _manual(sig, "db4", 10, hz, 60.0)
        assert_close(trend[name], expected, 0.0, f"trend[{name}]")
        # middlethird of a 3x mirror restores the original length.
        assert trend[name].size == sig.size


@pytest.mark.golden
def test_baseline_wander_trend_auto_level(func_goldens_stage3: dict[str, Any]) -> None:
    """level == 0 exercises the auto-level path, which forwards freq + hr."""
    g = _leads(func_goldens_stage3)
    hz = float(func_goldens_stage3["hz"])
    trend = baseline_wander_trend(g, hz, 45.0, "db4", 0)

    for name, sig in g.items():
        expected = _manual(sig, "db4", 0, hz, 45.0)
        assert_close(trend[name], expected, 0.0, f"trend_auto[{name}]")
