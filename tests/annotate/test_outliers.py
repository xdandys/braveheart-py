"""Golden parity: outlier + PVC detection (find_outliers / pvc_stats).

Validated against ``func_goldens_stage4c.mat`` (example1 Kors VCG, 500 Hz, 8 clean
sinus beats). Beat-index inputs are fed 0-based (``-1``); the binary outlier/PVC
flag matrices and the raw corr/RMSE matrices are index-free (compared directly),
while ``max_index`` bridges with ``+1``. The clean-sinus example exercises the
"all-normal" PVC path (the bigeminy width-tiebreak branch is not covered here).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.annotate.outliers import find_outliers, pvc_stats
from braveheart.math.rounding import matlab_round
from braveheart.signal.noise import mod_z_score
from tests.golden import assert_close

EXACT = 0.0
MAT_TOL = 1e-9


@pytest.fixture(scope="module")
def g(func_goldens_stage4c: dict[str, Any]) -> dict[str, Any]:
    return func_goldens_stage4c


def _beatmatrix(g: dict[str, Any], r_field: str) -> np.ndarray:
    return np.column_stack(
        [
            np.asarray(g["q"], dtype=int) - 1,
            np.asarray(g[r_field], dtype=int) - 1,
            np.asarray(g["s"], dtype=int) - 1,
            np.asarray(g["tend"], dtype=int) - 1,
        ]
    )


@pytest.mark.golden
def test_find_outliers_matrix(g: dict[str, Any]) -> None:
    beats = _beatmatrix(g, "qrs")  # find_outliers uses [Q QRS S Tend]
    outlier_matrix, _modz, legend = find_outliers(
        beats, np.asarray(g["VM"], dtype=float), float(g["cutpt"])
    )
    assert_close(
        outlier_matrix, np.asarray(g["outlier_matrix"]), EXACT, "outlier_matrix"
    )
    assert len(legend) == 6


def test_find_outliers_modz_matrix(g: dict[str, Any]) -> None:
    """modz_matrix (upstream 1.8.2) is the raw mod-Z of each feature, and the
    flags are exactly its thresholding on this NaN-free input."""
    beats = _beatmatrix(g, "qrs")
    vm = np.asarray(g["VM"], dtype=float)
    cutpt = float(g["cutpt"])
    outlier_matrix, modz, _ = find_outliers(beats, vm, cutpt)

    q, qrs, s, tend = (beats[:, k].astype(float) for k in range(4))
    area = np.array(
        [
            float(matlab_round(np.trapezoid(vm[int(q[i]) : int(tend[i]) + 1])))
            for i in range(q.size)
        ]
    )
    features = [qrs - q, s - qrs, tend - s, tend - qrs, tend - q, area]
    expected = np.vstack([mod_z_score(f) for f in features])
    assert_close(modz, expected, EXACT, "modz_matrix")
    assert np.array_equal(outlier_matrix, (modz > cutpt).astype(int))


@pytest.fixture(scope="module")
def pvc_x(g: dict[str, Any]) -> Any:
    return pvc_stats(
        float(g["pvc_corr_thresh"]),
        float(g["pvc_rmse_thresh"]),
        int(g["pvc_keep"]),
        _beatmatrix(g, "R_cov"),  # pvc uses the CoV-aligned R
        np.asarray(g["X"], dtype=float),
    )


@pytest.mark.golden
def test_pvc_marker_x(g: dict[str, Any], pvc_x: Any) -> None:
    assert_close(
        pvc_x.pvc_marker, np.atleast_1d(g["pvc_marker_x"]), EXACT, "pvc_marker_x"
    )


@pytest.mark.golden
def test_pvc_norm_corr_matrix(g: dict[str, Any], pvc_x: Any) -> None:
    assert_close(
        pvc_x.norm_corr_matrix, np.asarray(g["pvc_ncm_x"]), MAT_TOL, "pvc_ncm_x"
    )


@pytest.mark.golden
def test_pvc_rmse_matrix(g: dict[str, Any], pvc_x: Any) -> None:
    assert_close(pvc_x.rmse_matrix, np.asarray(g["pvc_rmse_x"]), MAT_TOL, "pvc_rmse_x")


@pytest.mark.golden
def test_pvc_max_index(g: dict[str, Any], pvc_x: Any) -> None:
    assert pvc_x.max_index is not None
    assert pvc_x.max_index + 1 == int(g["pvc_maxidx_x"])


@pytest.mark.golden
def test_pvc_delete_index_empty(g: dict[str, Any], pvc_x: Any) -> None:
    assert pvc_x.delete_index.size == np.atleast_1d(g["pvc_delete_x"]).size == 0


@pytest.mark.golden
@pytest.mark.parametrize("lead,field", [("Y", "pvc_marker_y"), ("Z", "pvc_marker_z")])
def test_pvc_marker_yz(g: dict[str, Any], lead: str, field: str) -> None:
    result = pvc_stats(
        float(g["pvc_corr_thresh"]),
        float(g["pvc_rmse_thresh"]),
        int(g["pvc_keep"]),
        _beatmatrix(g, "R_cov"),
        np.asarray(g[lead], dtype=float),
    )
    assert_close(result.pvc_marker, np.atleast_1d(g[field]), EXACT, field)


@pytest.mark.golden
def test_pvc_vote(g: dict[str, Any]) -> None:
    """The Stage-5 >=2-of-3-lead vote (pinned here for the combination logic)."""
    markers = []
    for lead in ("X", "Y", "Z"):
        markers.append(
            pvc_stats(
                float(g["pvc_corr_thresh"]),
                float(g["pvc_rmse_thresh"]),
                int(g["pvc_keep"]),
                _beatmatrix(g, "R_cov"),
                np.asarray(g[lead], dtype=float),
            ).pvc_marker
        )
    vote = (np.sum(markers, axis=0) >= 2).astype(int)
    assert_close(vote, np.atleast_1d(g["pvc_vote"]), EXACT, "pvc_vote")


# ---------------------------------------------------------------------------
# Stage 11 abnormal corpus: resilience branches the clean sinus example never
# hits. Golden ``func_goldens_stage11_abnormal.mat`` pins MATLAB truth on
# hand-built inputs (see gen_goldens_stage11_abnormal.m). 1-based -> 0-based
# bridge with -1 (NaN - 1 stays NaN); the index-free flag/corr/RMSE matrices are
# compared directly, max_index/delete_index bridge with +1.
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def gab(func_goldens_stage11_abnormal: dict[str, Any]) -> Any:
    return func_goldens_stage11_abnormal["G"]


@pytest.mark.golden
def test_pvc_bigeminy_reversal(gab: Any) -> None:
    """The bigeminy QRS-width label-REVERSAL branch (pvc_stats.m:223-224).

    Two 2-beat clusters (wide vs narrow QRS) make normal/PVC counts comparable,
    so the ``sum(norm_beats) > N/2+1`` majority test fails and the tie is broken
    by template width. The provisionally-"PVC" cluster is >10% narrower, so the
    labels are assumed reversed and ``pvc_marker`` = ``norm_beats`` = ``[1 0 1 0]``
    (the wide reference cluster is relabeled PVC). Not covered by the clean sinus
    golden (which only hits the all-normal path).
    """
    result = pvc_stats(
        float(gab.pvc_corr_thresh),
        float(gab.pvc_rmse_thresh),
        int(gab.pvc_keep),
        np.asarray(gab.pvc_beatmatrix, dtype=float) - 1.0,  # 1-based -> 0-based
        np.asarray(gab.pvc_lead, dtype=float),
    )
    assert_close(
        result.pvc_marker, np.atleast_1d(gab.pvc_pvc_marker), EXACT, "pvc_marker"
    )
    assert result.max_index is not None
    assert result.max_index + 1 == int(gab.pvc_max_index)
    assert_close(
        result.delete_index.astype(float) + 1.0,
        np.atleast_1d(gab.pvc_delete_index).astype(float),
        EXACT,
        "pvc_delete_index",
    )
    assert_close(result.norm_corr_matrix, np.asarray(gab.pvc_ncm), MAT_TOL, "pvc_ncm")
    assert_close(result.rmse_matrix, np.asarray(gab.pvc_rmse), MAT_TOL, "pvc_rmse")


@pytest.mark.golden
@pytest.mark.parametrize(
    "beats_field,out_field",
    [
        ("fo_beats", "fo_outlier_matrix"),
        ("fo_beats_qnan", "fo_outlier_matrix_qnan"),
    ],
)
def test_find_outliers_nan_column(gab: Any, beats_field: str, out_field: str) -> None:
    """A beat with a NaN fiducial has its whole outlier column forced to 1
    (find_outliers.m:127-131 / outliers.py). Two variants: Tend=NaN and Q=NaN."""
    beats = np.asarray(getattr(gab, beats_field), dtype=float) - 1.0  # NaN - 1 = NaN
    outlier_matrix, _modz, legend = find_outliers(
        beats, np.asarray(gab.fo_lead, dtype=float), float(gab.fo_cutpt)
    )
    assert_close(outlier_matrix, np.asarray(getattr(gab, out_field)), EXACT, out_field)
    assert len(legend) == 6


def test_find_outliers_modz_nan_rows(gab: Any) -> None:
    """With Q=NaN on one beat, the NaN-touched features (QR/QT/Area) yield
    all-NaN mod-Z rows (the MAD goes NaN); RS is all-NaN too but for a
    different, MATLAB-matching reason (a constant interval has MAD 0, and
    0/0 = NaN). The untouched JT/RT rows stay finite, and the NaN beat's
    *outlier* column is still forced to all-1 — the 1.8.2 forcing loop must
    not touch modz_matrix."""
    beats = np.asarray(gab.fo_beats_qnan, dtype=float) - 1.0
    outlier_matrix, modz, _ = find_outliers(
        beats, np.asarray(gab.fo_lead, dtype=float), float(gab.fo_cutpt)
    )
    nan_beat = int(np.flatnonzero(np.isnan(beats).any(axis=1))[0])
    assert np.all(np.isnan(modz[[0, 4, 5], :]))  # QR, QT, Area: NaN input
    assert np.all(np.isnan(modz[1, :]))  # RS: constant -> MAD 0 -> 0/0
    assert np.all(np.isfinite(modz[[2, 3], :]))  # JT, RT rows
    assert np.all(outlier_matrix[:, nan_beat] == 1)
