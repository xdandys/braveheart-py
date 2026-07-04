"""Integration smoke: the headless raw-ECG → VCG → peaks → Beats → median spine.

Proves the Stage-5 classes compose into the analysis object graph on example1 and
reproduce the golden intermediates end-to-end (the Stage-5 "spine runs headless"
done-criterion; precursor to the Stage-8 full-pipeline diff).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.core import ECG12, VCG, Annoparams, Beats
from tests.core.conftest import LEAD_ORDER
from tests.golden import assert_close


@pytest.mark.golden
def test_headless_spine(g: dict[str, Any]) -> None:
    aps = Annoparams()
    raw = np.asarray(g["raw_leads"], dtype=float)

    # raw 12-lead ECG -> VCG -> R peaks
    ecg = ECG12.from_all(
        int(g["hz"]), str(g["units"]), **{n: raw[i] for i, n in enumerate(LEAD_ORDER)}
    )
    vcg = VCG.from_ecg(ecg, aps)
    assert_close(vcg.VM, np.asarray(g["vcg_VM"], dtype=float), 1e-12, "VM")

    qrs = vcg.peaks(aps)
    assert_close(qrs + 1, np.asarray(g["peaks"], dtype=int), 0.0, "peaks")

    # rhythm annotation -> median-beat window -> median VCG + 12L
    beats = Beats.annotate(vcg, qrs, aps)
    assert_close(
        beats.beatmatrix() + 1, np.asarray(g["beatmatrix"], dtype=float), 0.0, "bm"
    )

    startb, endb, *_ = beats.medianloc(vcg, aps)
    med_vcg, _ = vcg.medianbeat(startb, endb)
    med_ecg, _ = ecg.medianbeat(startb, endb)
    assert_close(med_vcg.X, np.asarray(g["med_X"], dtype=float), 1e-9, "med_X")
    assert_close(med_ecg.I, np.asarray(g["mecg_I"], dtype=float), 1e-9, "mecg_I")

    # NNetV2 re-annotation of the median beat
    med_beats = Beats.annotate(med_vcg, np.array([int(np.argmax(med_vcg.VM))]), aps)
    assert med_beats.Q[0] + 1 == int(g["nn_q"])
    assert med_beats.Tend[0] + 1 == int(g["nn_tend"])
