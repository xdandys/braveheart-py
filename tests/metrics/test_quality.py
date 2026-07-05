"""Golden tests for :class:`Quality` + :class:`Qualparams` (Stage 6d).

Rebuilds the median VCG, raw 12-lead ECG, rhythm, and median-beat fiducials from
``func_goldens_stage6d.mat`` and re-runs the :class:`Quality` constructor,
diffing all 18 flag/value fields against the golden. Also pins the
:class:`Qualparams` defaults (which the golden was generated with) and the
defaults-vs-CSV discrepancy on ``qt``.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.annotate.median import CorrelationTest
from braveheart.core import ECG12, VCG, Beats
from braveheart.core.annoparams import Annoparams
from braveheart.metrics import Quality, Qualparams
from tests.golden import assert_close

# Logistic sigmoid + tpeak/baseline/max chains; worst observed max|Δ| is ~1e-13
# at prob_value, integer flags exact.
TOL = 1e-9


def _arr(x: Any) -> np.ndarray:
    return np.atleast_1d(np.asarray(x, dtype=float)).ravel()


def _quality_from_golden(e: Any, qps: Qualparams | None = None) -> Quality:
    beats = Beats(
        Q=_arr(e.bf_Q) - 1.0, QRS=_arr(e.bf_QRS) - 1.0, S=_arr(e.bf_S) - 1.0,
        T=_arr(e.bf_T) - 1.0, Tend=_arr(e.bf_Tend) - 1.0,
    )  # fmt: skip
    medianbeat = Beats(
        Q=[float(e.mb_Q) - 1.0], QRS=[float(e.mb_QRS) - 1.0], S=[float(e.mb_S) - 1.0],
        T=[float(e.mb_T) - 1.0], Tend=[float(e.mb_Tend) - 1.0],
        sum_se=float(e.mb_sum_se), nnet_flag=int(e.mb_nnet_flag),
        nnet_nan=int(e.mb_nnet_nan),
    )  # fmt: skip
    mvcg = VCG(
        hz=float(e.hz), units="mV",
        X=_arr(e.median_X), Y=_arr(e.median_Y), Z=_arr(e.median_Z),
        VM=_arr(e.median_VM),
    )  # fmt: skip
    ecg = ECG12.from_all(
        float(e.raw_hz), "mV",
        _arr(e.raw_I), _arr(e.raw_II), _arr(e.raw_III), _arr(e.raw_avR),
        _arr(e.raw_avF), _arr(e.raw_avL), _arr(e.raw_V1), _arr(e.raw_V2),
        _arr(e.raw_V3), _arr(e.raw_V4), _arr(e.raw_V5), _arr(e.raw_V6),
    )  # fmt: skip
    corr = CorrelationTest(x=float(e.corr_X), y=float(e.corr_Y), z=float(e.corr_Z))
    return Quality.from_beats(
        mvcg, ecg, beats, medianbeat, float(e.hr_orig), int(e.NQRS_orig),
        corr, _arr(e.noise), Annoparams(), qps if qps is not None else Qualparams(),
    )  # fmt: skip


@pytest.mark.golden
@pytest.mark.parametrize("example", [0, 1, 2, 3])
def test_quality_pipeline(func_goldens_stage6d: dict[str, Any], example: int) -> None:
    e = func_goldens_stage6d["data"][example]
    got = _quality_from_golden(e)
    gq = e.quality

    worst = 0.0
    for name in Quality.labels():
        worst = max(
            worst,
            assert_close(
                np.asarray(getattr(got, name), dtype=float),
                np.asarray(float(getattr(gq, name)), dtype=float),
                TOL,
                f"ex{example + 1}.{name}",
            ),
        )
    assert set(Quality.labels()) == {n for n in dir(gq) if not n.startswith("_")}


# Stage 11 tranche 2 (FIXME Gap A): on a degenerate median beat with Tend <= S
# the VM slice VM(S+1:Tend) is empty. MATLAB max([]) -> [] (undefined); the port
# used np.max, which raised ValueError and aborted batch_calc -> the whole file
# was dropped (134140/190240). The guard must map the empty slice to NaN so the
# constructor completes: t_mag NaN forces prob_value NaN and a row is still built.
@pytest.mark.golden
def test_quality_collapsed_tend_no_raise(func_goldens_stage6d: dict[str, Any]) -> None:
    e = func_goldens_stage6d["data"][0]
    beats = Beats(
        Q=_arr(e.bf_Q) - 1.0, QRS=_arr(e.bf_QRS) - 1.0, S=_arr(e.bf_S) - 1.0,
        T=_arr(e.bf_T) - 1.0, Tend=_arr(e.bf_Tend) - 1.0,
    )  # fmt: skip
    s0 = float(e.mb_S) - 1.0
    medianbeat = Beats(
        Q=[float(e.mb_Q) - 1.0], QRS=[float(e.mb_QRS) - 1.0], S=[s0],
        T=[s0], Tend=[s0],  # collapse T == Tend == S -> empty VM(S+1:Tend)
        sum_se=float(e.mb_sum_se), nnet_flag=int(e.mb_nnet_flag),
        nnet_nan=int(e.mb_nnet_nan),
    )  # fmt: skip
    mvcg = VCG(
        hz=float(e.hz), units="mV",
        X=_arr(e.median_X), Y=_arr(e.median_Y), Z=_arr(e.median_Z),
        VM=_arr(e.median_VM),
    )  # fmt: skip
    ecg = ECG12.from_all(
        float(e.raw_hz), "mV",
        _arr(e.raw_I), _arr(e.raw_II), _arr(e.raw_III), _arr(e.raw_avR),
        _arr(e.raw_avF), _arr(e.raw_avL), _arr(e.raw_V1), _arr(e.raw_V2),
        _arr(e.raw_V3), _arr(e.raw_V4), _arr(e.raw_V5), _arr(e.raw_V6),
    )  # fmt: skip
    corr = CorrelationTest(x=float(e.corr_X), y=float(e.corr_Y), z=float(e.corr_Z))
    # Must not raise; degenerate T-wave -> undefined probability.
    q = Quality.from_beats(
        mvcg, ecg, beats, medianbeat, float(e.hr_orig), int(e.NQRS_orig),
        corr, _arr(e.noise), Annoparams(), Qualparams(),
    )  # fmt: skip
    assert np.isnan(q.prob_value)
    assert q.t_mag == 1.0  # empty/NaN t_mag is flagged bad (Quality.m:210-212)


def test_quality_zero_and_vector() -> None:
    z = Quality.zero()
    assert all(getattr(z, n) == 0.0 for n in Quality.labels())
    assert z.vector().shape == (16,)
    assert z.counter() == 0.0
    assert len(Quality.labels()) == 18


def test_qualparams_defaults_and_csv() -> None:
    qp = Qualparams()
    assert len(qp.labels()) == 13
    # MATLAB in-code default (what the golden used).
    assert qp.qt == (250.0, 700.0)
    assert qp.corr == (0.8, 1.0)
    assert qp.tpqt == (0.5, float("inf"))
    assert qp.pct_beats_removed == (-float("inf"), 60.0)
    # Shipped CSV differs on qt (200 vs 250) and uses Inf for corr's upper bound.
    csv = Qualparams.from_csv()
    assert csv.qt == (200.0, 700.0)
    assert csv.corr == (0.8, float("inf"))
    assert csv.nnet_se == (0.0, 10.0)


# ---------------------------------------------------------------------------
# Stage 11 abnormal corpus: the Quality out-of-range flags + NaN-fiducial
# early-out, which the clean sinus example (all flags 0, valid fiducials) never
# exercises. Golden ``func_goldens_stage11_abnormal.mat``: the 13 range flags are
# flipped by tightening the mutable Qualparams around the SAME real example1
# median beat (reused from func_goldens_stage6d[0]); the early-out uses a
# synthetic median beat with a NaN fiducial.
# ---------------------------------------------------------------------------


def _qualparams_from_matrix(names: Any, mat: Any) -> Qualparams:
    overrides = {
        str(n): (float(lo), float(hi))
        for n, (lo, hi) in zip(names, np.asarray(mat, dtype=float), strict=True)
    }
    return Qualparams(**overrides)


@pytest.mark.golden
@pytest.mark.parametrize("side", ["low", "high"])
def test_quality_range_flags(
    func_goldens_stage6d: dict[str, Any],
    func_goldens_stage11_abnormal: dict[str, Any],
    side: str,
) -> None:
    """All 13 range flags flip when the Qualparams band is tightened to a
    finite-huge range around the real example1 median beat -- once so every value
    is below ``lo`` (``side='low'``), once so every value is above ``hi``
    (``side='high'``). The golden was captured with the identical bands, so all 18
    fields must match (the 5 status flags stay 0 / prob_value / sum_se finite)."""
    gab = func_goldens_stage11_abnormal["G"]
    names = [str(n) for n in gab.q_range_names]
    qps = _qualparams_from_matrix(names, getattr(gab, f"q_range_{side}_qps"))
    e = func_goldens_stage6d["data"][0]  # example1 signals + median beat
    got = _quality_from_golden(e, qps)
    gq = getattr(gab, f"q_range_{side}")
    for name in Quality.labels():
        assert_close(
            np.asarray(getattr(got, name), dtype=float),
            np.asarray(float(getattr(gq, name)), dtype=float),
            TOL,
            f"{side}.{name}",
        )
    # Every one of the 13 range flags is actually set to 1 (not vacuously equal).
    assert all(float(getattr(got, n)) == 1.0 for n in names)


@pytest.mark.golden
def test_quality_earlyout_nan_fiducial(
    func_goldens_stage6d: dict[str, Any],
    func_goldens_stage11_abnormal: dict[str, Any],
) -> None:
    """A NaN median fiducial triggers the Quality early-out (Quality.m:83-100):
    all range flags 0, ``nnet_flag``/``nnet_nan``/``prob`` forced 1, ``prob_value``
    NaN, and -- with ``sum_se`` empty (the 5-arg Beats leaves it unset) -- ``nnet_se``
    0 / ``sum_se`` NaN. Complements test_quality_collapsed_tend_no_raise, which
    hits the adjacent Tend<=S path (valid, non-NaN fiducials)."""
    gab = func_goldens_stage11_abnormal["G"]
    e = func_goldens_stage6d["data"][0]
    # Context objects are required by the constructor but unused before the
    # early-out returns; reuse the real example1 rhythm/signals.
    beats = Beats(
        Q=_arr(e.bf_Q) - 1.0, QRS=_arr(e.bf_QRS) - 1.0, S=_arr(e.bf_S) - 1.0,
        T=_arr(e.bf_T) - 1.0, Tend=_arr(e.bf_Tend) - 1.0,
    )  # fmt: skip
    mvcg = VCG(
        hz=float(e.hz), units="mV",
        X=_arr(e.median_X), Y=_arr(e.median_Y), Z=_arr(e.median_Z),
        VM=_arr(e.median_VM),
    )  # fmt: skip
    ecg = ECG12.from_all(
        float(e.raw_hz), "mV",
        _arr(e.raw_I), _arr(e.raw_II), _arr(e.raw_III), _arr(e.raw_avR),
        _arr(e.raw_avF), _arr(e.raw_avL), _arr(e.raw_V1), _arr(e.raw_V2),
        _arr(e.raw_V3), _arr(e.raw_V4), _arr(e.raw_V5), _arr(e.raw_V6),
    )  # fmt: skip
    corr = CorrelationTest(x=float(e.corr_X), y=float(e.corr_Y), z=float(e.corr_Z))
    # Synthetic median beat with Tend=NaN; sum_se/nnet_* default to None (empty).
    medianbeat = Beats(Q=[100.0], QRS=[110.0], S=[120.0], T=[180.0], Tend=[np.nan])
    got = Quality.from_beats(
        mvcg, ecg, beats, medianbeat, float(e.hr_orig), int(e.NQRS_orig),
        corr, _arr(e.noise), Annoparams(), Qualparams(),
    )  # fmt: skip
    gq = gab.q_earlyout_B
    for name in Quality.labels():
        assert_close(
            np.asarray(getattr(got, name), dtype=float),
            np.asarray(float(getattr(gq, name)), dtype=float),
            TOL,
            f"earlyout.{name}",
        )
