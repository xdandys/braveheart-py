"""Golden parity: ``findpeaksecg`` (both paths) and ``qrs_width_est``.

Ported indices are 0-based; MATLAB goldens are 1-based (bridge with ``+1``).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.signal.ecgpeaks import findpeaksecg, qrs_width_est
from tests.golden import assert_close

TOL = 1e-9


@pytest.mark.golden
@pytest.mark.parametrize(
    "filt,key", [(1, "findpeaksecg_wav"), (0, "findpeaksecg_quant")]
)
def test_findpeaksecg(func_goldens_stage3: dict[str, Any], filt: int, key: str) -> None:
    g = func_goldens_stage3
    loc = findpeaksecg(
        g["VM"],
        int(g["findpeaksecg_maxbpm"]),
        float(g["hz"]),
        int(g["findpeaksecg_pkthresh"]),
        filt,
    )
    assert_close(loc + 1, np.atleast_1d(g[key]), 0.0, key)


@pytest.mark.golden
def test_qrs_width_est(func_goldens_stage3: dict[str, Any]) -> None:
    g = func_goldens_stage3
    rpeaks = np.atleast_1d(np.asarray(g["qwe_rpeaks"], dtype=int)) - 1
    width, qrwidth, rswidth, start_qrs, end_qrs, removed = qrs_width_est(
        g["VM"], rpeaks, float(g["qwe_thresh"]), int(g["qwe_mf"])
    )
    assert_close(width, np.atleast_1d(g["qwe_width"]), 0.0, "qwe_width")
    assert_close(qrwidth, np.atleast_1d(g["qwe_qrwidth"]), 0.0, "qwe_qrwidth")
    assert_close(rswidth, np.atleast_1d(g["qwe_rswidth"]), 0.0, "qwe_rswidth")
    assert_close(start_qrs + 1, np.atleast_1d(g["qwe_start"]), 0.0, "qwe_start")
    assert_close(end_qrs + 1, np.atleast_1d(g["qwe_end"]), 0.0, "qwe_end")
    assert_close(
        removed.astype(float), np.atleast_1d(g["qwe_removed"]), 0.0, "qwe_removed"
    )
