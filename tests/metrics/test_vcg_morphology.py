"""Golden tests for VCG-loop morphology (Stage 6b).

Drives :meth:`VCGMorphology.from_beats` on the median 8-lead ECG + median VCG +
fiducials captured in ``func_goldens_stage6b.mat`` (a 1x4 struct array; the
existing ``pipeline_example*.mat`` lack the median 8 leads that ``tcrt``/``svd_twave``
need). Diffs all 42 ``vcg_morph`` metrics against the golden struct: numeric
scalars and the two loop-normal 3-vectors via ``assert_close``; the four
``*_loop_dir`` string fields via equality. Golden ``fid_*`` are 1-based; ``Beats``
is 0-based, so fiducials are lowered with ``-1`` on ingest.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.core import VCG, Beats
from braveheart.core.ecg12 import ECG12
from braveheart.metrics import VCGMorphology
from tests.golden import assert_close

# plane_svd / svd / shapely area chains over the golden median beats; worst
# observed max|Δ| across all 42 metrics x 4 examples is 5.7e-14, well inside this
# gate. The four string direction fields are compared exactly.
TOL = 1e-9

# Fields that are strings, not numeric.
_STR_FIELDS = frozenset(
    {"xy_qrs_loop_dir", "xz_qrs_loop_dir", "zy_qrs_loop_dir", "best_qrs_loop_dir"}
)


def _morph_from_golden(e: Any) -> VCGMorphology:
    hz = float(e.hz)
    ecg = ECG12.from_leads(
        hz,
        "mV",
        e.median_I,
        e.median_II,
        e.median_V1,
        e.median_V2,
        e.median_V3,
        e.median_V4,
        e.median_V5,
        e.median_V6,
    )
    # Pass VM explicitly: the golden median VM is a per-lead median, not
    # sqrt(X^2+Y^2+Z^2), so it must not be recomputed.
    vcg = VCG(
        hz=hz,
        units="mV",
        X=np.asarray(e.median_X, dtype=float),
        Y=np.asarray(e.median_Y, dtype=float),
        Z=np.asarray(e.median_Z, dtype=float),
        VM=np.asarray(e.median_VM, dtype=float),
    )
    # 1-based golden fiducials -> 0-based Beats.
    beat = Beats.from_fiducials(
        Q=[float(e.fid_Q) - 1.0],
        QRS=[float(e.fid_QRS) - 1.0],
        S=[float(e.fid_S) - 1.0],
        T=[float(e.fid_T) - 1.0],
        Tend=[float(e.fid_Tend) - 1.0],
    )
    return VCGMorphology.from_beats(ecg, vcg, beat)


@pytest.mark.golden
@pytest.mark.parametrize("example", [0, 1, 2, 3])
def test_vcg_morphology_pipeline(
    func_goldens_stage6b: dict[str, Any], example: int
) -> None:
    e = func_goldens_stage6b["data"][example]
    got = _morph_from_golden(e)
    vm = e.vcg_morph

    worst = 0.0
    for name in VCGMorphology.labels():
        expected = getattr(vm, name)
        actual = getattr(got, name)
        if name in _STR_FIELDS:
            assert actual == str(expected), f"ex{example + 1}.{name}"
            continue
        # scalars and the two 3-vectors (qrs/t_loop_normal)
        worst = max(
            worst,
            assert_close(
                np.asarray(actual, dtype=float),
                np.asarray(expected, dtype=float),
                TOL,
                f"ex{example + 1}.{name}",
            ),
        )
    # Sanity: the metric container reproduces the golden field set exactly.
    assert set(VCGMorphology.labels()) == {n for n in dir(vm) if not n.startswith("_")}


@pytest.mark.golden
def test_vcg_morphology_allnan() -> None:
    nan_beat = Beats.from_fiducials(
        Q=[np.nan], QRS=[10.0], S=[20.0], T=[30.0], Tend=[40.0]
    )
    ecg = ECG12.from_leads(500.0, "mV", *([np.zeros(50)] * 8))
    vcg = VCG.from_xyz(500.0, "mV", np.zeros(50), np.zeros(50), np.zeros(50))
    got = VCGMorphology.from_beats(ecg, vcg, nan_beat)
    labels = VCGMorphology.labels()
    assert len(labels) == 42
    assert all(
        isinstance(getattr(got, n), float) and np.isnan(getattr(got, n)) for n in labels
    )
