"""Golden tests for lead morphology (Stage 6c).

Drives :meth:`LeadMorphology.from_beat` on the median 12-lead ECG + median VCG +
fiducials captured in ``func_goldens_stage6c.mat`` (a 1x4 struct array; the
existing ``pipeline_example*.mat`` lack the median 12-lead ECG signals that
``Lead_Morphology`` needs). Diffs all **215** stored properties against the
golden struct via ``assert_close``. Golden ``fid_*`` are 1-based; ``Beats`` is
0-based, so fiducials are lowered with ``-1`` on ingest. ``endspikes`` (the
leading pacing-spike blank length) is 1-based as MATLAB stores it (example 4 is
paced; the others are ``NaN`` -> ``None``).

A separate test pins :meth:`LeadMorphology.labels` to the MATLAB **210**
exported names (the 5 meaningless VM fields dropped).
"""

from __future__ import annotations

from dataclasses import fields
from typing import Any

import numpy as np
import pytest

from braveheart.core import VCG, Beats
from braveheart.core.annoparams import Annoparams
from braveheart.core.ecg12 import ECG12
from braveheart.metrics import LeadMorphology
from tests.golden import assert_close

# rs_values / twave_values (findpeaks width+prominence) / mean_vector_leadmorph
# chains over the golden median beats; worst observed max|Δ| across all 215
# metrics x 4 examples is 2.8e-14, well inside this gate.
TOL = 1e-9

# labels() drops these 5 (VM is a magnitude signal -> no S wave).
_VM_DROP = frozenset(
    {"VM_s_wave", "VM_s_wave_loc", "VM_rs_wave", "VM_rs_ratio", "VM_sr_ratio"}
)


def _lm_from_golden(e: Any) -> LeadMorphology:
    hz = float(e.hz)
    # All 12 median leads (order: I,II,III,avR,avF,avL,V1..V6 == ECG12 LEAD_ORDER).
    ecg = ECG12.from_all(
        hz,
        "mV",
        e.median_I,
        e.median_II,
        e.median_III,
        e.median_avR,
        e.median_avF,
        e.median_avL,
        e.median_V1,
        e.median_V2,
        e.median_V3,
        e.median_V4,
        e.median_V5,
        e.median_V6,
    )
    # Pass VM explicitly: the golden median VM is a per-lead median, not
    # sqrt(X^2+Y^2+Z^2), so it must not be recomputed.
    # Golden endspikes is MATLAB 1-based; the real VCG.endspikes convention is
    # 0-based (Stage-5 remove_pacer_spikes), which LeadMorphology.from_beat lifts
    # back to 1-based. Feed the 0-based value so the test matches the batch path.
    es = np.atleast_1d(np.asarray(e.endspikes, dtype=float))
    endspikes = None if np.isnan(es).all() else (es.astype(int) - 1)
    vcg = VCG(
        hz=hz,
        units="mV",
        X=np.asarray(e.median_X, dtype=float),
        Y=np.asarray(e.median_Y, dtype=float),
        Z=np.asarray(e.median_Z, dtype=float),
        VM=np.asarray(e.median_VM, dtype=float),
        endspikes=endspikes,
    )
    # 1-based golden fiducials -> 0-based Beats.
    beat = Beats.from_fiducials(
        Q=[float(e.fid_Q) - 1.0],
        QRS=[float(e.fid_QRS) - 1.0],
        S=[float(e.fid_S) - 1.0],
        T=[float(e.fid_T) - 1.0],
        Tend=[float(e.fid_Tend) - 1.0],
    )
    return LeadMorphology.from_beat(ecg, vcg, beat, Annoparams())


@pytest.mark.golden
@pytest.mark.parametrize("example", [0, 1, 2, 3])
def test_lead_morphology_pipeline(
    func_goldens_stage6c: dict[str, Any], example: int
) -> None:
    e = func_goldens_stage6c["data"][example]
    got = _lm_from_golden(e)
    lm = e.lead_morph

    worst = 0.0
    for f in fields(LeadMorphology):
        expected = getattr(lm, f.name)
        actual = getattr(got, f.name)
        worst = max(
            worst,
            assert_close(
                np.asarray(actual, dtype=float),
                np.asarray(expected, dtype=float),
                TOL,
                f"ex{example + 1}.{f.name}",
            ),
        )
    # Sanity: the container reproduces the golden 215-field set exactly.
    assert {f.name for f in fields(LeadMorphology)} == {
        n for n in dir(lm) if not n.startswith("_")
    }


@pytest.mark.golden
def test_lead_morphology_labels() -> None:
    # length() == 215 stored properties; labels() == 210 exported (drops 5 VM).
    all_fields = [f.name for f in fields(LeadMorphology)]
    assert len(all_fields) == 215
    labels = LeadMorphology.labels()
    assert len(labels) == 210
    assert _VM_DROP.isdisjoint(labels)
    # labels() otherwise preserves property order.
    assert labels == [n for n in all_fields if n not in _VM_DROP]


# Stage 11 tranche 2 (FIXME Gap B): a flat / single-polarity QRS window has no
# detectable wave -> r_wave == s_wave == 0, so rs_wave == 0. MATLAB yields
# rs_ratio = 0/0 = NaN (never an error); the port used Python float division,
# which raised ZeroDivisionError. The caller's except then NaN'd the whole tuple
# (incl. the finite 0 amplitudes) -> port NaN vs MATLAB 0 on 133550/133700/133800.
def test_rs_values_flat_window_no_zero_division() -> None:
    from braveheart.metrics.lead_morphology import rs_values

    signal = np.zeros(40, dtype=float)  # perfectly flat -> no R and no S
    r, r_loc, s, s_loc, rs, rs_ratio, sr_ratio, jpt, jpt60 = rs_values(
        signal, [5.0, 12.0, 20.0, 35.0], 200.0, None
    )
    assert r == 0.0 and s == 0.0 and rs == 0.0  # amplitudes finite (MATLAB parity)
    assert np.isnan(rs_ratio) and np.isnan(sr_ratio)  # 0/0 -> NaN, not an exception


# Stage 11 tranche 2 (FIXME Gap A): MATLAB findpeaks errors on a <3-sample data
# set. On a collapsed T-window (Tend <= S) twave_values must raise so
# Lead_Morphology's unwrapped VM seed drops the whole module to all-NaN.
def test_twave_values_collapsed_window_raises() -> None:
    from braveheart.metrics.lead_morphology import twave_values

    signal = np.zeros(40, dtype=float)
    # fidpts [Q QRS S Tend] with Tend == S -> T-search window < 3 samples
    with pytest.raises(ValueError, match="at least 3 samples"):
        twave_values(signal, 200.0, [5.0, 12.0, 20.0, 20.0], 0.0)


@pytest.mark.golden
def test_lead_morphology_allnan() -> None:
    nan_beat = Beats.from_fiducials(
        Q=[np.nan], QRS=[10.0], S=[20.0], T=[30.0], Tend=[40.0]
    )
    ecg = ECG12.from_leads(500.0, "mV", *([np.zeros(50)] * 8))
    vcg = VCG.from_xyz(500.0, "mV", np.zeros(50), np.zeros(50), np.zeros(50))
    got = LeadMorphology.from_beat(ecg, vcg, nan_beat, Annoparams())
    all_fields = [f.name for f in fields(LeadMorphology)]
    assert len(all_fields) == 215
    assert all(
        isinstance(getattr(got, n), float) and np.isnan(getattr(got, n))
        for n in all_fields
    )
