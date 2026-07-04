"""Golden parity: median-beat selection (com_or_rpeak / medianloc / median_fit).

Validated against ``func_goldens_stage4c.mat`` (example1 Kors VCG, 500 Hz, 8 clean
sinus beats). The port works in 0-based indices; the MATLAB goldens are 1-based, so
index inputs are fed with ``-1`` and index outputs compared with ``+1``. The
correlation scalars and beat stacks are index-free (compared directly).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.annotate.median import com_or_rpeak, median_fit, medianloc
from tests.golden import assert_close

EXACT = 0.0
CORR_TOL = 1e-9


@pytest.fixture(scope="module")
def g(func_goldens_stage4c: dict[str, Any]) -> dict[str, Any]:
    return func_goldens_stage4c


@pytest.mark.golden
def test_com_or_rpeak_cov(g: dict[str, Any]) -> None:
    qrs0 = np.asarray(g["qrs"], dtype=int) - 1
    r = com_or_rpeak(
        qrs0,
        np.asarray(g["VM"], dtype=float),
        int(g["hz"]),
        align_flag="CoV",
        cov_thresh=float(g["cov_thresh"]),
        cov_mf_samp=int(g["cov_mf_samp"]),
    )
    assert_close(r + 1, np.atleast_1d(g["R_cov"]), EXACT, "R_cov")


@pytest.mark.golden
def test_com_or_rpeak_rpeak(g: dict[str, Any]) -> None:
    qrs0 = np.asarray(g["qrs"], dtype=int) - 1
    r = com_or_rpeak(
        qrs0, np.asarray(g["VM"], dtype=float), int(g["hz"]), align_flag="Rpeak"
    )
    assert_close(r + 1, np.atleast_1d(g["R_rpeak"]), EXACT, "R_rpeak")


@pytest.mark.golden
@pytest.mark.parametrize(
    "field,idx", [("ml_startb", 0), ("ml_endb", 1), ("ml_qoffb", 2)]
)
def test_medianloc(g: dict[str, Any], field: str, idx: int) -> None:
    startb, endb, qoffb = medianloc(
        np.asarray(g["q"], dtype=int) - 1,
        np.asarray(g["R_cov"], dtype=int) - 1,
        np.asarray(g["s"], dtype=int) - 1,
        np.asarray(g["tend"], dtype=int) - 1,
    )
    got = (startb, endb, qoffb)[idx] + 1
    assert_close(got, np.atleast_1d(g[field]), EXACT, field)


@pytest.mark.golden
@pytest.mark.parametrize(
    "field,attr", [("corr_x", "x"), ("corr_y", "y"), ("corr_z", "z")]
)
def test_median_fit(g: dict[str, Any], field: str, attr: str) -> None:
    median_matrix = {
        "X": np.asarray(g["mf_X"], dtype=float),
        "Y": np.asarray(g["mf_Y"], dtype=float),
        "Z": np.asarray(g["mf_Z"], dtype=float),
    }
    corr = median_fit(
        median_matrix,
        float(g["fid_q"]) - 1,
        float(g["fid_s"]) - 1,
        float(g["fid_tend"]) - 1,
    )
    assert_close(getattr(corr, attr), float(g[field]), CORR_TOL, field)
