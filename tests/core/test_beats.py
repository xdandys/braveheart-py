"""Golden parity + unit tests for :class:`~braveheart.core.Beats`.

Validated against ``func_goldens_stage5.mat`` (MATLAB ``Beats`` on example1):
multi-beat heuristic annotation, ``medianloc``, ``find_outliers``, ``find_pvcs``,
``fixTend``, the single-beat NNetV2 median re-annotation, and ``beatmatrix``. The
beat-edit methods (delete/add/change/shift) are Python-only behavioural tests.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.core import Annoparams, Beats
from braveheart.core.vcg import VCG
from tests.golden import assert_close

EXACT = 0.0


@pytest.mark.golden
@pytest.mark.parametrize(
    "attr,field", [("Q", "b_q"), ("QRS", "b_qrs"), ("S", "b_s"), ("Tend", "b_tend")]
)
def test_annotate_fiducials(
    g: dict[str, Any], beats: Beats, attr: str, field: str
) -> None:
    got = getattr(beats, attr) + 1  # 0-based -> 1-based
    assert_close(got, np.asarray(g[field], dtype=float), EXACT, field)


@pytest.mark.golden
def test_beatmatrix(g: dict[str, Any], beats: Beats) -> None:
    assert_close(
        beats.beatmatrix() + 1,
        np.asarray(g["beatmatrix"], dtype=float),
        EXACT,
        "beatmatrix",
    )


@pytest.mark.golden
@pytest.mark.parametrize(
    "idx,field",
    [
        (0, "ml_startb"),
        (1, "ml_endb"),
        (2, "ml_qonb"),
        (3, "ml_qoffb"),
        (4, "ml_toffb"),
    ],
)
def test_medianloc(
    g: dict[str, Any], beats: Beats, vcg: VCG, aps: Annoparams, idx: int, field: str
) -> None:
    result = beats.medianloc(vcg, aps)
    assert_close(result[idx] + 1, np.asarray(g[field], dtype=int), EXACT, field)


@pytest.mark.golden
def test_find_outliers(
    g: dict[str, Any], beats: Beats, vcg: VCG, aps: Annoparams
) -> None:
    out = beats.find_outliers(vcg, aps)
    assert_close(
        out.outlier.astype(int), np.asarray(g["outlier"], dtype=int), EXACT, "outlier"
    )


@pytest.mark.golden
def test_find_pvcs(g: dict[str, Any], beats: Beats, vcg: VCG, aps: Annoparams) -> None:
    out = beats.find_pvcs(vcg, aps)
    assert_close(out.pvc.astype(int), np.asarray(g["pvc"], dtype=int), EXACT, "pvc")


@pytest.mark.golden
def test_fixtend(g: dict[str, Any], beats: Beats, aps: Annoparams) -> None:
    tend_in = (
        np.asarray(g["ft_tend_in"], dtype=float) - 1.0
    )  # 1-based -> 0-based (nan stays)
    bad = Beats.from_fiducials(beats.Q, beats.QRS, beats.S, beats.T, tend_in)
    fixed = bad.fixTend(aps)
    assert_close(
        fixed.Tend + 1, np.asarray(g["ft_tend_out"], dtype=float), EXACT, "ft_tend_out"
    )


@pytest.mark.golden
def test_nnetv2_median(
    g: dict[str, Any], beats: Beats, vcg: VCG, aps: Annoparams
) -> None:
    startb, endb, *_ = beats.medianloc(vcg, aps)
    med, _ = vcg.medianbeat(startb, endb)
    med_qrs = np.array([int(np.argmax(med.VM))])
    mbeats = Beats.annotate(med, med_qrs, aps)
    assert mbeats.Q[0] + 1 == int(g["nn_q"])
    assert mbeats.S[0] + 1 == int(g["nn_s"])
    assert mbeats.T[0] + 1 == int(g["nn_t"])
    assert mbeats.Tend[0] + 1 == int(g["nn_tend"])
    assert mbeats.nnet_flag is not None
    assert mbeats.sum_se is not None


# --- Python-only behavioural tests for the edit methods ---


@pytest.fixture
def sample() -> Beats:
    return Beats.from_fiducials(
        np.array([10.0, 110.0, 210.0]),
        np.array([20.0, 120.0, 220.0]),
        np.array([30.0, 130.0, 230.0]),
        np.array([40.0, 140.0, 240.0]),
        np.array([80.0, 180.0, 280.0]),
    )


def test_delete(sample: Beats) -> None:
    out = sample.delete(1, "pvc")
    assert out.length() == 2
    np.testing.assert_array_equal(out.QRS, [20.0, 220.0])
    np.testing.assert_array_equal(out.QRS_rem_pvc, [120])


def test_delete_never_empties(sample: Beats) -> None:
    out = sample.delete([0, 1, 2], "outlier")
    assert out.length() == 3  # restored: cannot delete all beats
    np.testing.assert_array_equal(np.sort(out.QRS_rem_outlier), [20, 120, 220])


def test_add(sample: Beats) -> None:
    out = sample.add([310.0, 320.0, 330.0, 380.0])
    assert out.length() == 4
    assert out.QRS[-1] == 320.0
    assert out.T[-1] == 0.0  # placeholder


def test_change(sample: Beats) -> None:
    out = sample.change(0, [11.0, 21.0, 31.0, 81.0])
    assert out.Q[0] == 11.0 and out.Tend[0] == 81.0
    assert out.T[0] == 40.0  # untouched


def test_shift(sample: Beats) -> None:
    np.testing.assert_array_equal(sample.shift_q(5).Q, sample.Q + 5)
    np.testing.assert_array_equal(sample.shift_r(-3).QRS, sample.QRS - 3)
    np.testing.assert_array_equal(sample.shift_tend(2).Tend, sample.Tend + 2)


def test_qend_and_durations(sample: Beats) -> None:
    np.testing.assert_array_equal(sample.qend(), sample.S - sample.Q + 1)
    np.testing.assert_array_equal(sample.qrs_dur(), sample.S - sample.Q)
    np.testing.assert_array_equal(sample.rr_int(), np.diff(sample.QRS))


def test_labels_excludes(sample: Beats) -> None:
    labels = sample.labels()
    assert "T" not in labels and "outlier" not in labels and "pvc" not in labels
    assert labels[:4] == ["Q", "QRS", "S", "Tend"]
