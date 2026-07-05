"""Golden tests for Stage-10b — non-default ``Annoparams`` option validation.

Five configuration options are implemented in the port but were golden-untested
because every example ECG uses the defaults. This module drives each option under
its non-default value and diffs against ``func_goldens_stage10b.mat`` (a 1x4
struct array captured with the overrides applied on examples 1-4):

* ``baseline_flag in {Tend,Qon,Avg}`` → GEH (``VCGCalc``) **and** lead-morph
  (``LeadMorphology``); both consume it on a fixed median beat.
* ``origin_flag in {Avg,Tend}`` → GEH only (``shift_xyz`` peak/speed vectors).
* ``transform_matrix_str='Dower'`` → ``VCG.from_ecg`` X/Y/Z/VM.
* ``median_reanno_method='Std'`` → single median-beat heuristic re-annotation.
* ``align_flag='Rpeak'`` → ``Beats.medianloc`` median-beat window.

Golden fiducial/window indices are 1-based; ``Beats``/``medianloc`` are 0-based,
so inputs are lowered with ``-1`` and index outputs raised with ``+1``. The median
VM is a per-lead median (not ``sqrt(X²+Y²+Z²)``) and is passed to ``VCG``
explicitly. The Std path needs the pre-scaled ``STend`` (``batch_calc`` scales it
by ``medRR`` before the re-annotation, which ``Beats.annotate`` does not) — the
golden stores it as ``std_stend``.
"""

from __future__ import annotations

from dataclasses import fields, replace
from typing import Any

import numpy as np
import numpy.typing as npt
import pytest

from braveheart.core import VCG, Annoparams, Beats
from braveheart.core.ecg12 import ECG12
from braveheart.metrics import LeadMorphology, VCGCalc
from tests.golden import assert_close

# Same trapz/atan2/sqrt chains as Stage 6a/6c (worst 2.8e-14 on the default path).
TOL_GEH = 1e-11
TOL_LM = 1e-9
TOL_SIG = 1e-11  # pure matrix multiply for the Dower transform (~1e-13)
EXACT = 0.0  # heuristic/medianloc produce integer indices; no optimizer here

EXAMPLES = [0, 1, 2, 3]


# --------------------------------------------------------------------------- #
# Builders — reconstruct the fixed median beat / rhythm from a golden record.
# --------------------------------------------------------------------------- #
def _endspikes(e: Any) -> npt.NDArray[np.int_] | None:
    # Golden endspikes is MATLAB 1-based; the real VCG.endspikes convention is
    # 0-based (LeadMorphology.from_beat lifts it back), so feed the 0-based value.
    es = np.atleast_1d(np.asarray(e.endspikes, dtype=float))
    return None if np.isnan(es).all() else (es.astype(int) - 1)


def _vcg_from_median(e: Any) -> VCG:
    """Median VCG with explicit (per-lead-median) VM + endspikes."""
    return VCG(
        hz=float(e.hz),
        units="mV",
        X=np.asarray(e.median_X, dtype=float),
        Y=np.asarray(e.median_Y, dtype=float),
        Z=np.asarray(e.median_Z, dtype=float),
        VM=np.asarray(e.median_VM, dtype=float),
        endspikes=_endspikes(e),
    )


def _ecg_from_median(e: Any) -> ECG12:
    """ECG12 from the 12 median leads (order I,II,III,avR,avF,avL,V1..V6)."""
    return ECG12.from_all(
        float(e.hz), "mV",
        e.median_I, e.median_II, e.median_III,
        e.median_avR, e.median_avF, e.median_avL,
        e.median_V1, e.median_V2, e.median_V3,
        e.median_V4, e.median_V5, e.median_V6,
    )  # fmt: skip


def _beat_from_median(e: Any) -> Beats:
    """Single median beat; 1-based golden fiducials → 0-based Beats."""
    return Beats.from_fiducials(
        Q=[float(e.fid_Q) - 1.0],
        QRS=[float(e.fid_QRS) - 1.0],
        S=[float(e.fid_S) - 1.0],
        T=[float(e.fid_T) - 1.0],
        Tend=[float(e.fid_Tend) - 1.0],
    )


# --------------------------------------------------------------------------- #
# baseline_flag / origin_flag — downstream, on a fixed median beat.
# --------------------------------------------------------------------------- #
def _diff_geh(got: VCGCalc, geh: Any, label: str) -> float:
    worst = 0.0
    for name in VCGCalc.labels():
        worst = max(
            worst,
            assert_close(
                float(getattr(got, name)), float(getattr(geh, name)),
                TOL_GEH, f"{label}.{name}",
            ),
        )  # fmt: skip
    return worst


@pytest.mark.golden
@pytest.mark.parametrize("example", EXAMPLES)
@pytest.mark.parametrize("flag", ["Tend", "Qon", "Avg"])
def test_geh_baseline_flag(
    func_goldens_stage10b: dict[str, Any], example: int, flag: str
) -> None:
    e = func_goldens_stage10b["data"][example]
    aps = replace(Annoparams(), baseline_flag=flag)
    got = VCGCalc.from_beat(_vcg_from_median(e), _beat_from_median(e), aps)
    _diff_geh(
        got, getattr(e, f"geh_baseline_{flag}"), f"ex{example + 1}.baseline_{flag}"
    )


@pytest.mark.golden
@pytest.mark.parametrize("example", EXAMPLES)
@pytest.mark.parametrize("flag", ["Avg", "Tend"])
def test_geh_origin_flag(
    func_goldens_stage10b: dict[str, Any], example: int, flag: str
) -> None:
    e = func_goldens_stage10b["data"][example]
    aps = replace(Annoparams(), origin_flag=flag)
    got = VCGCalc.from_beat(_vcg_from_median(e), _beat_from_median(e), aps)
    _diff_geh(got, getattr(e, f"geh_origin_{flag}"), f"ex{example + 1}.origin_{flag}")


@pytest.mark.golden
@pytest.mark.parametrize("example", EXAMPLES)
@pytest.mark.parametrize("flag", ["Tend", "Qon", "Avg"])
def test_lead_morph_baseline_flag(
    func_goldens_stage10b: dict[str, Any], example: int, flag: str
) -> None:
    e = func_goldens_stage10b["data"][example]
    aps = replace(Annoparams(), baseline_flag=flag)
    got = LeadMorphology.from_beat(
        _ecg_from_median(e), _vcg_from_median(e), _beat_from_median(e), aps
    )
    lm = getattr(e, f"lm_baseline_{flag}")
    for f in fields(LeadMorphology):
        assert_close(
            np.asarray(getattr(got, f.name), dtype=float),
            np.asarray(getattr(lm, f.name), dtype=float),
            TOL_LM, f"ex{example + 1}.baseline_{flag}.{f.name}",
        )  # fmt: skip


# --------------------------------------------------------------------------- #
# transform_matrix_str='Dower' — VCG.from_ecg on the median 12-lead ECG.
# --------------------------------------------------------------------------- #
@pytest.mark.golden
@pytest.mark.parametrize("example", EXAMPLES)
def test_transform_dower(func_goldens_stage10b: dict[str, Any], example: int) -> None:
    e = func_goldens_stage10b["data"][example]
    aps = replace(Annoparams(), transform_matrix_str="Dower")
    vcg = VCG.from_ecg(_ecg_from_median(e), aps)
    for axis, gold in (
        ("X", e.dower_X), ("Y", e.dower_Y), ("Z", e.dower_Z), ("VM", e.dower_VM)
    ):  # fmt: skip
        assert_close(
            getattr(vcg, axis), np.asarray(gold, dtype=float),
            TOL_SIG, f"ex{example + 1}.dower_{axis}",
        )  # fmt: skip


# --------------------------------------------------------------------------- #
# median_reanno_method='Std' — heuristic single-beat re-annotation.
# --------------------------------------------------------------------------- #
@pytest.mark.golden
@pytest.mark.parametrize("example", EXAMPLES)
def test_median_reanno_std(func_goldens_stage10b: dict[str, Any], example: int) -> None:
    e = func_goldens_stage10b["data"][example]
    # Pre-scaled STend from the golden (batch_calc.m:290); Beats.annotate uses it raw.
    aps = replace(Annoparams(), median_reanno_method="Std", STend=float(e.std_stend))
    got = Beats.annotate(_vcg_from_median(e), np.array([float(e.fid_QRS) - 1.0]), aps)
    for attr, gold in (
        ("Q", e.std_Q), ("QRS", e.std_QRS), ("S", e.std_S),
        ("T", e.std_T), ("Tend", e.std_Tend),
    ):  # fmt: skip
        arr = np.atleast_1d(np.asarray(getattr(got, attr), dtype=float))
        assert_close(
            arr + 1.0, np.atleast_1d(np.asarray(gold, dtype=float)),
            EXACT, f"ex{example + 1}.std_{attr}",
        )  # fmt: skip


# --------------------------------------------------------------------------- #
# align_flag='Rpeak' — Beats.medianloc median-beat window from the full rhythm.
# --------------------------------------------------------------------------- #
@pytest.mark.golden
@pytest.mark.parametrize("example", EXAMPLES)
def test_align_flag_rpeak(func_goldens_stage10b: dict[str, Any], example: int) -> None:
    e = func_goldens_stage10b["data"][example]
    rhythm = Beats.from_fiducials(
        Q=np.asarray(e.bf_Q, dtype=float) - 1.0,
        QRS=np.asarray(e.bf_QRS, dtype=float) - 1.0,
        S=np.asarray(e.bf_S, dtype=float) - 1.0,
        T=np.asarray(e.bf_T, dtype=float) - 1.0,
        Tend=np.asarray(e.bf_Tend, dtype=float) - 1.0,
    )
    # medianloc reads only vcg.VM; supply the filtered-rhythm VM explicitly
    # (X/Y/Z are unused here, so zeros suffice).
    vm = np.asarray(e.rhythm_VM, dtype=float)
    vcg = VCG(
        hz=float(e.hz), units="mV",
        X=np.zeros_like(vm), Y=np.zeros_like(vm), Z=np.zeros_like(vm), VM=vm,
    )  # fmt: skip
    startb, endb, qonb, qoffb, toffb = rhythm.medianloc(
        vcg, replace(Annoparams(), align_flag="Rpeak")
    )
    for name, got_arr, gold in (
        ("startb", startb, e.rp_startb), ("endb", endb, e.rp_endb),
        ("qonb", qonb, e.rp_qonb), ("qoffb", qoffb, e.rp_qoffb),
        ("toffb", toffb, e.rp_toffb),
    ):  # fmt: skip
        assert_close(
            np.atleast_1d(np.asarray(got_arr, dtype=float)) + 1.0,
            np.atleast_1d(np.asarray(gold, dtype=float)),
            EXACT, f"ex{example + 1}.rp_{name}",
        )  # fmt: skip


# --------------------------------------------------------------------------- #
# Sanity: the golden metric structs still carry the full field sets.
# --------------------------------------------------------------------------- #
@pytest.mark.golden
def test_stage10b_field_sets(func_goldens_stage10b: dict[str, Any]) -> None:
    e = func_goldens_stage10b["data"][0]
    geh_fields = {n for n in dir(e.geh_baseline_Tend) if not n.startswith("_")}
    assert set(VCGCalc.labels()) == geh_fields
    lm_fields = {n for n in dir(e.lm_baseline_Avg) if not n.startswith("_")}
    assert {f.name for f in fields(LeadMorphology)} == lm_fields
