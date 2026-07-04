"""Golden parity + unit tests for :class:`~braveheart.core.ECG12`.

Validated against ``func_goldens_stage5.mat`` (MATLAB ``ECG12`` on example1):
derived-lead identities, :meth:`ECG12.filter`, and :meth:`ECG12.medianbeat`.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.core import Annoparams, Beats
from braveheart.core.ecg12 import ECG12
from tests.core.conftest import LEAD_ORDER
from tests.golden import assert_close

EXACT = 0.0


@pytest.mark.golden
def test_derived_leads(g: dict[str, Any]) -> None:
    raw = np.asarray(g["raw_leads"], dtype=float)
    idx = {name: i for i, name in enumerate(LEAD_ORDER)}
    e = ECG12.from_leads(
        int(g["hz"]), str(g["units"]),
        raw[idx["I"]], raw[idx["II"]],
        raw[idx["V1"]], raw[idx["V2"]], raw[idx["V3"]],
        raw[idx["V4"]], raw[idx["V5"]], raw[idx["V6"]],
    )  # fmt: skip
    assert_close(e.III, raw[idx["III"]], EXACT, "III")
    assert_close(e.avR, raw[idx["avR"]], EXACT, "avR")
    assert_close(e.avF, raw[idx["avF"]], EXACT, "avF")
    assert_close(e.avL, raw[idx["avL"]], EXACT, "avL")


@pytest.mark.golden
def test_filter(g: dict[str, Any], ecg: ECG12, aps: Annoparams) -> None:
    filtered, lvl = ecg.filter(60, aps)
    expected = np.asarray(g["filt_leads"], dtype=float)
    got = np.vstack([getattr(filtered, name) for name in LEAD_ORDER])
    assert_close(got, expected, 1e-11, "filt_leads")
    assert lvl == int(g["filt_lvl"])


@pytest.mark.golden
def test_medianbeat(
    g: dict[str, Any], ecg: ECG12, beats: Beats, vcg: Any, aps: Annoparams
) -> None:
    startb, endb, *_ = beats.medianloc(vcg, aps)
    med, _sig = ecg.medianbeat(startb, endb)
    assert_close(med.I, np.asarray(g["mecg_I"], dtype=float), 1e-9, "mecg_I")


def test_lead_index_and_accessors(ecg: ECG12) -> None:
    assert np.array_equal(ecg.lead(0), ecg.I)
    assert np.array_equal(ecg.lead(5), ecg.avL)
    assert np.array_equal(ecg.lead(6), ecg.V1)
    assert ecg.sample_time() == 1000.0 / ecg.hz
    assert ecg.length() == ecg.I.size


def test_split(ecg: ECG12) -> None:
    first, second = ecg.split(1000)
    assert first.length() == 1000
    assert second.length() == ecg.length() - 1000
    assert np.array_equal(first.V6, ecg.V6[:1000])
    assert np.array_equal(second.V6, ecg.V6[1000:])


def test_filter_guard_raises(ecg: ECG12, aps: Annoparams) -> None:
    from dataclasses import replace

    short = replace(
        ecg, **{name: ecg.lead(i)[:100] for i, name in enumerate(LEAD_ORDER)}
    )
    with pytest.raises(ValueError, match="maximum decomposition"):
        short.filter(60, aps)  # level 10 > floor(log2(100)) = 6
