"""Golden test for the X/Y/Z Stats per-beat compute-escape (``metrics/xyz_stats.py``).

Oracle: MATLAB R2026a evaluating ``xyz_stats.m:52-76`` (per-beat SAI via ``saiqrst``
+ per-beat SVG via ``sample_time*trapz``) over each ``example{1..4}`` default
``batch_calc`` result — the same ``filtered_vcg`` + ``beats_final`` the GUI Controller
feeds :func:`xyz_beat_stats`. Captured into ``goldens/xyz_stats.mat`` (1×4 struct
``data``) by ``tests/data/goldens/matlab/gen_xyz_stats_golden.m``.

The golden stores the exact inputs (VCG leads + 1-based fiducials + sample_time +
baseline_flag) so this pins the per-beat transform itself, independent of the
separately-golden upstream pipeline.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.core import VCG, Beats
from braveheart.metrics import xyz_beat_stats
from tests.golden import assert_close, load_golden

# Pure trapz/saiqrst over the golden beats; observed max|Δ| is ~1e-12.
TOL = 1e-9
_FIELDS = ("svg_x", "svg_y", "svg_z", "sai_x", "sai_y", "sai_z", "sai_vm")


@pytest.fixture(scope="module")
def xyz_golden() -> Any:
    return load_golden("xyz_stats.mat")["data"]


@pytest.mark.golden
@pytest.mark.parametrize("idx", [0, 1, 2, 3])
def test_xyz_beat_stats(xyz_golden: Any, idx: int) -> None:
    g = xyz_golden[idx]
    vcg = VCG(
        float(g.hz),
        "",
        np.asarray(g.vcg_X, dtype=float),
        np.asarray(g.vcg_Y, dtype=float),
        np.asarray(g.vcg_Z, dtype=float),
        np.asarray(g.vcg_VM, dtype=float),
    )
    # MATLAB fiducials are 1-based; Beats stores them 0-based.
    beats = Beats.from_qst(
        np.asarray(g.Q, dtype=float) - 1.0,
        np.asarray(g.R, dtype=float) - 1.0,
        np.asarray(g.S, dtype=float) - 1.0,
        np.asarray(g.Tend, dtype=float) - 1.0,
    )
    result = xyz_beat_stats(vcg, beats, float(g.sample_time), str(g.baseline_flag))

    for field in _FIELDS:
        assert_close(
            getattr(result, field),
            np.atleast_1d(np.asarray(getattr(g, field), dtype=float)),
            TOL,
            f"{g.file}:{field}",
        )
