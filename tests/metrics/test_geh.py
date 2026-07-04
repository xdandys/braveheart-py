"""Golden tests for GEH + VCG_Calc (Stage 6a).

Drives :meth:`VCGCalc.from_beat` on the median beats + fiducials stored in the
four ``pipeline_example{1..4}.mat`` goldens and diffs all 85 metrics against the
golden ``geh`` struct. Golden ``fid_*`` are 1-based; ``Beats`` is 0-based, so the
fiducials are lowered with ``-1`` on ingest.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.core import VCG, Annoparams, Beats
from braveheart.metrics import VCGCalc
from tests.golden import assert_close

# GEH's trapz/sqrt/atan2 chains over the golden median beats; worst observed
# max|Δ| across all 85 metrics x 4 examples is 2.8e-14, well inside this gate.
TOL = 1e-11


def _vcgcalc_from_golden(g: dict[str, Any]) -> VCGCalc:
    hz = float(g["hz"])
    # Pass VM explicitly: the golden median VM is a per-lead median, not
    # sqrt(X^2+Y^2+Z^2), so it must not be recomputed.
    vcg = VCG(
        hz=hz,
        units="mV",
        X=np.asarray(g["median_X"], dtype=float),
        Y=np.asarray(g["median_Y"], dtype=float),
        Z=np.asarray(g["median_Z"], dtype=float),
        VM=np.asarray(g["median_VM"], dtype=float),
    )
    # 1-based golden fiducials -> 0-based Beats.
    beat = Beats.from_fiducials(
        Q=[float(g["fid_Q"]) - 1.0],
        QRS=[float(g["fid_QRS"]) - 1.0],
        S=[float(g["fid_S"]) - 1.0],
        T=[float(g["fid_T"]) - 1.0],
        Tend=[float(g["fid_Tend"]) - 1.0],
    )
    return VCGCalc.from_beat(vcg, beat, Annoparams())


@pytest.mark.golden
@pytest.mark.parametrize("example", [1, 2, 3, 4])
def test_geh_pipeline(
    pipeline_goldens: dict[int, dict[str, Any]], example: int
) -> None:
    g = pipeline_goldens[example]
    got = _vcgcalc_from_golden(g)
    geh = g["geh"]

    worst = 0.0
    for name in VCGCalc.labels():
        expected = float(getattr(geh, name))
        actual = float(getattr(got, name))
        worst = max(worst, assert_close(actual, expected, TOL, f"ex{example}.{name}"))
    # Sanity: the metric container reproduces the golden field set exactly.
    assert set(VCGCalc.labels()) == {n for n in dir(geh) if not n.startswith("_")}


@pytest.mark.golden
def test_vcgcalc_allnan() -> None:
    nan_beat = Beats.from_fiducials(
        Q=[np.nan], QRS=[10.0], S=[20.0], T=[30.0], Tend=[40.0]
    )
    vcg = VCG.from_xyz(500.0, "mV", np.zeros(50), np.zeros(50), np.zeros(50))
    got = VCGCalc.from_beat(vcg, nan_beat, Annoparams())
    assert np.all(np.isnan(got.values()))
    assert len(VCGCalc.labels()) == 85
