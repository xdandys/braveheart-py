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
    outlier_matrix, legend = find_outliers(
        beats, np.asarray(g["VM"], dtype=float), float(g["cutpt"])
    )
    assert_close(
        outlier_matrix, np.asarray(g["outlier_matrix"]), EXACT, "outlier_matrix"
    )
    assert len(legend) == 6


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
