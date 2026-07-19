"""Golden tests for the VCG-Speed compute-escape (``metrics/speed.py``).

Oracle: MATLAB R2026a evaluating the ``speed_graph_gui.m:59-81`` compute block
(inline ``speed_3d``/``accel_3d`` + the four ``min_max_locs`` feature segments) at
the default blanking (``blanking_window_q=0``, ``blanking_window_t=20`` ms) over the
four ``pipeline_example{1..4}`` reference median beats. Captured into
``goldens/speed_trace.mat`` (keys ``ex1``..``ex4``) by ``gen_speed_golden.m``.

The GEH cross-check pins the framing equivalence noted in ``speed.py``: this module
computes on raw full-length coords while :func:`geh_calculations` uses cropped,
origin-shifted coords, yet the QRS/T speed extrema must agree with the already-golden
``VCGCalc.speed_qrs_max``/``speed_t_max`` because the windows and first differences
coincide.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.core import VCG, Annoparams, Beats
from braveheart.metrics import VCGCalc, vcg_speed
from tests.golden import assert_close, load_golden

# Pure sqrt/diff over the golden median beats; observed max|Δ| is 0.0.
TOL = 1e-11
# Default speed blanking (Annoparams.blanking_window_{q,t}); the graph and D3
# readouts share these.
BLANK_Q_MS, BLANK_T_MS = 0.0, 20.0
_EXTREMA = ["qrs_max", "t_max", "accel_pos_max", "accel_neg_max"]


@pytest.fixture(scope="module")
def speed_golden() -> Any:
    return load_golden("speed_trace.mat")


def _vcg_speed_from_golden(g: dict[str, Any]) -> Any:
    return vcg_speed(
        g["median_X"],
        g["median_Y"],
        g["median_Z"],
        1000.0 / float(g["hz"]),
        int(g["fid_Q"]),
        int(g["fid_S"]),
        int(g["fid_Tend"]),
        BLANK_Q_MS,
        BLANK_T_MS,
    )


@pytest.mark.golden
@pytest.mark.parametrize("example", [1, 2, 3, 4])
def test_speed_pipeline(
    pipeline_goldens: dict[int, dict[str, Any]],
    speed_golden: Any,
    example: int,
) -> None:
    got = _vcg_speed_from_golden(pipeline_goldens[example])
    exp = speed_golden[f"ex{example}"]

    assert_close(got.speed_3d, exp.speed_3d, TOL, f"ex{example}.speed_3d")
    assert_close(got.accel_3d, exp.accel_3d, TOL, f"ex{example}.accel_3d")
    for name in _EXTREMA:
        g_ext, e_ext = getattr(got, name), getattr(exp, name)
        assert_close(g_ext.val, float(e_ext.val), TOL, f"ex{example}.{name}.val")
        # loc_samp/loc_samp_st are 1-based absolute indices — must match exactly.
        assert g_ext.loc_samp == int(e_ext.loc_samp), f"ex{example}.{name}.loc_samp"
        assert g_ext.loc_samp_st == int(e_ext.loc_samp_st)
        assert_close(g_ext.loc_time, float(e_ext.loc_time), TOL, f"ex{example}.{name}")


@pytest.mark.golden
@pytest.mark.parametrize("example", [1, 2, 3, 4])
def test_speed_matches_geh_windows(
    pipeline_goldens: dict[int, dict[str, Any]], example: int
) -> None:
    """The QRS/T speed extrema equal GEH's already-golden scalars (framing anchor)."""
    g = pipeline_goldens[example]
    got = _vcg_speed_from_golden(g)

    vcg = VCG(
        hz=float(g["hz"]),
        units="mV",
        X=np.asarray(g["median_X"], dtype=float),
        Y=np.asarray(g["median_Y"], dtype=float),
        Z=np.asarray(g["median_Z"], dtype=float),
        VM=np.asarray(g["median_VM"], dtype=float),
    )
    beat = Beats.from_fiducials(
        Q=[float(g["fid_Q"]) - 1.0],
        QRS=[float(g["fid_QRS"]) - 1.0],
        S=[float(g["fid_S"]) - 1.0],
        T=[float(g["fid_T"]) - 1.0],
        Tend=[float(g["fid_Tend"]) - 1.0],
    )
    calc = VCGCalc.from_beat(vcg, beat, Annoparams())
    assert_close(got.qrs_max.val, calc.speed_qrs_max, TOL, f"ex{example}.qrs vs geh")
    assert_close(got.t_max.val, calc.speed_t_max, TOL, f"ex{example}.t vs geh")
