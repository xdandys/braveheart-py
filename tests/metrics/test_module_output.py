"""Tests for the :func:`module_output` dispatcher (Stage 6d).

Exercises the flag/try-except dispatch: with all flags on and valid median-beat
inputs it returns finite metric modules; with a flag off (or a NaN-fiducial beat)
it returns the module's ``allnan()`` fallback. Reuses the Stage-6c golden, which
carries all 12 median leads + median VCG + fiducials.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.core import ECG12, VCG, Beats
from braveheart.core.annoparams import Annoparams
from braveheart.metrics import (
    LeadMorphology,
    ModuleFlags,
    VCGCalc,
    VCGMorphology,
    module_output,
)


def _inputs_from_golden(e: Any) -> tuple[ECG12, VCG, Beats]:
    hz = float(e.hz)
    ecg = ECG12.from_all(
        hz, "mV",
        e.median_I, e.median_II, e.median_III, e.median_avR, e.median_avF,
        e.median_avL, e.median_V1, e.median_V2, e.median_V3, e.median_V4,
        e.median_V5, e.median_V6,
    )  # fmt: skip
    vcg = VCG(
        hz=hz, units="mV",
        X=np.asarray(e.median_X, dtype=float), Y=np.asarray(e.median_Y, dtype=float),
        Z=np.asarray(e.median_Z, dtype=float), VM=np.asarray(e.median_VM, dtype=float),
    )  # fmt: skip
    beat = Beats.from_fiducials(
        Q=[float(e.fid_Q) - 1.0], QRS=[float(e.fid_QRS) - 1.0],
        S=[float(e.fid_S) - 1.0],
        T=[float(e.fid_T) - 1.0], Tend=[float(e.fid_Tend) - 1.0],
    )  # fmt: skip
    return ecg, vcg, beat


@pytest.mark.golden
def test_module_output_all_flags_on(func_goldens_stage6c: dict[str, Any]) -> None:
    ecg, vcg, beat = _inputs_from_golden(func_goldens_stage6c["data"][0])
    geh, lead_morph, vcg_morph = module_output(
        ecg, vcg, beat, Annoparams(), ModuleFlags()
    )
    # Valid inputs -> real metrics, not the all-NaN fallback.
    assert not np.isnan(geh.sai_qrst)
    assert not np.isnan(lead_morph.values()).all()
    assert not np.isnan(vcg_morph.qrsloop_perimeter)


@pytest.mark.golden
def test_module_output_flags_off(func_goldens_stage6c: dict[str, Any]) -> None:
    ecg, vcg, beat = _inputs_from_golden(func_goldens_stage6c["data"][0])
    geh, lead_morph, vcg_morph = module_output(
        ecg, vcg, beat, Annoparams(), ModuleFlags(False, False, False)
    )
    assert np.isnan(geh.values()).all()
    assert np.isnan(vcg_morph.qrsloop_perimeter)
    # Same shape as the all-NaN fallback objects.
    assert VCGCalc.labels() == VCGCalc.allnan().labels()
    assert set(VCGMorphology.labels()) == set(VCGMorphology.allnan().labels())


@pytest.mark.golden
def test_module_output_nan_fiducial_falls_back(
    func_goldens_stage6c: dict[str, Any],
) -> None:
    ecg, vcg, _ = _inputs_from_golden(func_goldens_stage6c["data"][0])
    bad = Beats.from_fiducials(Q=[np.nan], QRS=[10.0], S=[20.0], T=[30.0], Tend=[40.0])
    geh, lead_morph, vcg_morph = module_output(
        ecg, vcg, bad, Annoparams(), ModuleFlags()
    )
    assert np.isnan(geh.values()).all()
    assert np.isnan(vcg_morph.qrsloop_perimeter)
    assert isinstance(lead_morph, LeadMorphology)
