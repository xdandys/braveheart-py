"""Golden tests for beat-interval + HRV statistics (Stage 6d).

Drives :meth:`BeatStats.from_beats` (and its embedded :class:`HRVCalc`) on the
``beats_final`` rhythm captured in ``func_goldens_stage6d.mat`` and diffs all 22
Beat_Stats fields -- scalars and the six variable-length HRV vectors -- against
the golden struct. Golden R-peaks/fiducials are 1-based; ``Beats`` is 0-based, so
they are lowered with ``-1`` on ingest (a global shift that leaves the interval
maths invariant anyway).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.core import Beats
from braveheart.metrics import BeatStats, HRVCalc
from braveheart.metrics.beat_stats import _std1
from tests.golden import assert_close

# All-integer-sample interval arithmetic; worst observed max|Δ| across the 22
# fields x 4 examples is ~1e-13 (SDNN/RMSSD), well inside this gate.
TOL = 1e-9


def _arr(x: Any) -> np.ndarray:
    return np.atleast_1d(np.asarray(x, dtype=float)).ravel()


def _iarr(x: Any) -> np.ndarray:
    a = np.atleast_1d(np.asarray(x, dtype=float)).ravel()
    a = a[~np.isnan(a)]
    return (a - 1.0).astype(np.intp) if a.size else np.array([], dtype=np.intp)


def _beats_from_golden(e: Any) -> Beats:
    return Beats(
        Q=_arr(e.bf_Q) - 1.0,
        QRS=_arr(e.bf_QRS) - 1.0,
        S=_arr(e.bf_S) - 1.0,
        T=_arr(e.bf_T) - 1.0,
        Tend=_arr(e.bf_Tend) - 1.0,
        QRS_rem_outlier=_iarr(e.bf_rem_outlier),
        QRS_rem_pvc=_iarr(e.bf_rem_pvc),
        QRS_rem_manual=_iarr(e.bf_rem_manual),
        QRS_rem_bad=_iarr(e.bf_rem_bad),
    )


@pytest.mark.golden
@pytest.mark.parametrize("example", [0, 1, 2, 3])
def test_beat_stats_pipeline(
    func_goldens_stage6d: dict[str, Any], example: int
) -> None:
    e = func_goldens_stage6d["data"][example]
    got = BeatStats.from_beats(_beats_from_golden(e), float(e.sample_time))
    gbs = e.beat_stats

    worst = 0.0
    for name in BeatStats.labels():
        worst = max(
            worst,
            assert_close(
                _arr(getattr(got, name)),
                _arr(getattr(gbs, name)),
                TOL,
                f"ex{example + 1}.{name}",
            ),
        )
    # Sanity: the container reproduces the golden field set exactly.
    assert set(BeatStats.labels()) == {n for n in dir(gbs) if not n.startswith("_")}


def test_beat_stats_labels() -> None:
    assert len(BeatStats.labels()) == 22
    assert len(HRVCalc.labels()) == 10
    # HRVCalc property order differs from Beat_Stats' re-grouped order.
    assert HRVCalc.labels()[:2] == ["RR_n", "RR"]
    assert BeatStats.labels()[12:15] == ["RR_n", "RR_pct_n", "RR_sd_n"]


# Stage 11 (FIXME follow-up): MATLAB std([x]) == 0, std([]) == NaN. Uncovered by
# the 50-file EDF parity run -- SDNN on a 3-beat record (single normal-to-normal
# interval) was NaN in the port vs 0 in MATLAB.
def test_std1_matlab_scalar_and_empty() -> None:
    assert _std1(np.array([1005.0])) == 0.0  # single observation -> 0, not NaN
    assert np.isnan(_std1(np.array([], dtype=float)))
    assert_close(
        _std1(np.array([1005.0, 950.0])), float(np.std([1005.0, 950.0], ddof=1)), 0.0
    )


# Stage 11 tranche 2 (FIXME Gap C): with <= 1 RR interval HRV is undefined.
# MATLAB HRV_Calc leaves SDNN/SDRR/RMSSD_* as [] -> writecell renders an empty
# cell; the port used float("nan") -> the string "NaN". A single beat (no RR)
# must now yield None -> "" (matching MATLAB), on 133450/133700.
def test_hrv_single_beat_undefined_renders_empty_cell() -> None:
    one_beat = Beats(
        Q=np.array([90.0]),
        QRS=np.array([100.0]),
        S=np.array([110.0]),
        T=np.array([130.0]),
        Tend=np.array([150.0]),
        QRS_rem_outlier=np.array([], dtype=np.intp),
        QRS_rem_pvc=np.array([], dtype=np.intp),
        QRS_rem_manual=np.array([], dtype=np.intp),
        QRS_rem_bad=np.array([], dtype=np.intp),
    )
    hrv = HRVCalc.from_beats(one_beat, 5.0)
    assert hrv.SDNN is None and hrv.SDRR is None
    assert hrv.RMSSD_n is None and hrv.RMSSD_all is None

    bs = BeatStats.from_beats(one_beat, 5.0)
    cells = dict(zip(BeatStats.labels(), bs.cells(), strict=True))
    for col in ("SDNN", "SDRR", "RMSSD_n", "RMSSD_all"):
        assert cells[col] == "", f"{col} should be an empty cell, got {cells[col]!r}"
