"""Golden parity + unit tests for :class:`~braveheart.core.Annoparams`.

The ``*_samp`` helpers are validated against ``func_goldens_stage5.mat`` (MATLAB
``Annoparams`` at hz=500); CSV loading, ``.anno`` round-trip and the export
accessors are Python-only behavioural tests.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

from braveheart.core import Annoparams, Beats


@pytest.fixture(scope="module")
def g(func_goldens_stage5: dict[str, Any]) -> dict[str, Any]:
    return func_goldens_stage5


@pytest.mark.golden
def test_sample_helpers(g: dict[str, Any]) -> None:
    ap = Annoparams()
    hz = int(g["hz"])
    assert ap.qr_samp(hz) == int(g["ap_qr"])
    assert ap.rs_samp(hz) == int(g["ap_rs"])
    assert ap.st_start_samp(hz) == int(g["ap_ststart"])
    assert ap.mf_width_samp(hz) == int(g["ap_mfwidth"])
    assert ap.shiftq_samp(hz) == int(g["ap_shiftq"])  # negative
    assert ap.shiftt_samp(hz) == int(g["ap_shiftt"])
    assert ap.cov_mf_samp(hz) == int(g["ap_covmf"])
    assert ap.pacer_spike_width_samp(hz) == int(g["ap_pacwidth"])
    assert ap.pacer_mf_samp(hz) == int(g["ap_pacmf"])


@pytest.mark.golden
def test_st_end_samp_vector(g: dict[str, Any]) -> None:
    # STendsamp takes an RR interval already in samples (round(0.01*STend*RR)).
    ap = Annoparams()
    qrs = np.asarray(g["peaks"], dtype=float)  # 1-based, but diff is base-free
    rr = np.diff(qrs)
    rr = np.append(rr, round(rr.mean()))
    # MATLAB round is half-away-from-zero (differs from Python round on .5 ties).
    expected = np.floor(0.01 * ap.STend * rr + 0.5).astype(int)
    np.testing.assert_array_equal(ap.st_end_samp(rr), expected)


def test_shiftq_is_negative() -> None:
    assert Annoparams().shiftq_samp(500) == -20


def test_from_csv_matches_defaults() -> None:
    ap = Annoparams.from_csv()
    assert ap.transform_matrix_str == "Kors"
    assert ap.median_reanno_method == "NNetV2"
    assert ap.wavelet_name_lowpass == "sym4"  # lower-cased from CSV 'Sym4'
    assert ap.wavelet_name_highpass == "db4"
    assert ap.maxBPM == 150
    assert ap.pvcthresh == 0.95
    assert ap.rmse_pvcthresh == 0.1
    assert ap.shiftq == -40


def test_labels_values_length() -> None:
    ap = Annoparams()
    labels = ap.labels()
    values = ap.values()
    assert len(labels) == len(values) == 47
    assert labels[0] == "maxBPM"
    assert labels[-1] == "gpu_setting"
    assert ap.cells() == values


def test_anno_roundtrip(tmp_path: Path) -> None:
    ap = Annoparams()
    beats = Beats.from_qst(
        np.array([10.0, 110.0]),
        np.array([20.0, 120.0]),
        np.array([30.0, 130.0]),
        np.array([80.0, 180.0]),
    )
    path = tmp_path / "example.anno"
    ap.to_file(path, beats)

    ap2, beats2 = ap.from_file(path)
    assert ap2 == ap
    assert beats2 is not None
    np.testing.assert_array_equal(beats2.Q, beats.Q)
    np.testing.assert_array_equal(beats2.QRS, beats.QRS)
    np.testing.assert_array_equal(beats2.Tend, beats.Tend)


def test_anno_roundtrip_no_beats(tmp_path: Path) -> None:
    ap = Annoparams()
    path = tmp_path / "params_only.anno"
    ap.to_file(path)
    ap2, beats2 = ap.from_file(path)
    assert ap2 == ap
    assert beats2 is None
