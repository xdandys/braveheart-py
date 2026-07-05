"""Golden tests for the reference ranges (Stage 6d).

Validates :func:`normal_ranges`, :class:`NormalVals`, and :class:`AbnormalVals`
against the ``refdata`` struct in ``func_goldens_stage6d.mat`` (two demographic
sets for ``normal_ranges``, population + custom ``NormalVals``, and one
``AbnormalVals`` classification built from example1's GEH metrics).
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from braveheart.metrics import AbnormalVals, NormalVals, normal_ranges
from tests.golden import assert_close

# Hard-coded regression constants; worst observed max|Δ| is ~2.8e-14.
TOL = 1e-9


def _fields(s: Any) -> list[str]:
    return [n for n in dir(s) if not n.startswith("_")]


@pytest.mark.golden
@pytest.mark.parametrize("tag", ["nr1", "nr2"])
def test_normal_ranges(func_goldens_stage6d: dict[str, Any], tag: str) -> None:
    r = func_goldens_stage6d["refdata"]
    args = getattr(r, f"{tag}_args")  # [age male bmi hr white]
    nr = normal_ranges(*[float(v) for v in np.asarray(args).ravel()])
    g_low, g_high, g_est = (getattr(r, f"{tag}_{k}") for k in ("low", "high", "est"))

    worst = 0.0
    for f in _fields(g_low):
        worst = max(worst, assert_close(nr.low[f], float(getattr(g_low, f)), TOL, f))
        worst = max(worst, assert_close(nr.high[f], float(getattr(g_high, f)), TOL, f))
    for f in _fields(g_est):  # est only exists for the 8 linear fields
        worst = max(worst, assert_close(nr.est[f], float(getattr(g_est, f)), TOL, f))


@pytest.mark.golden
def test_normalvals_population(func_goldens_stage6d: dict[str, Any]) -> None:
    gp = func_goldens_stage6d["refdata"].nml_pop
    nv = NormalVals.from_demographics()  # all None -> population means
    assert (nv.age, nv.male, nv.white, nv.bmi, nv.hr) == (47.9, 0.38, 0.56, 28.4, 60)
    for f in NormalVals.labels()[5:]:
        assert_close(np.asarray(getattr(nv, f)), np.asarray(getattr(gp, f)), TOL, f)


@pytest.mark.golden
def test_normalvals_custom(func_goldens_stage6d: dict[str, Any]) -> None:
    gc = func_goldens_stage6d["refdata"].nml_custom
    # Arg order: age, male, white, bmi, hr.
    nv = NormalVals.from_demographics(45, 1, 1, 28, 72)
    for f in NormalVals.labels()[5:]:
        assert_close(np.asarray(getattr(nv, f)), np.asarray(getattr(gc, f)), TOL, f)


@pytest.mark.golden
def test_abnormalvals(func_goldens_stage6d: dict[str, Any]) -> None:
    r = func_goldens_stage6d["refdata"]
    geh = SimpleNamespace(**{f: float(getattr(r.geh10, f)) for f in _fields(r.geh10)})
    nml = NormalVals.from_demographics(45, 1, 1, 28, 72)
    av = AbnormalVals.from_vals(geh, nml)
    for f in AbnormalVals.labels()[5:]:
        assert getattr(av, f) == float(getattr(r.abnormal, f)), f
    assert AbnormalVals.length() == 15
    assert NormalVals.length() == 15
