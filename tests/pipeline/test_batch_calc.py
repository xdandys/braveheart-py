"""Golden test for the ``batch_calc`` compute orchestrator (Stage 8a).

The *true headless integration milestone*: feed each raw example MUSE-XML ECG
through :func:`~braveheart.pipeline.batch_calc.batch_calc` from scratch and confirm
the self-produced median beat + fiducials and the three metric structs reproduce
``pipeline_example{1..4}.mat``. Unlike the Stage 6 tests (which fed the goldens'
pre-built median beats in), the median here is produced end-to-end through the
full filter/annotate/median chain, so a small self-produced drift is expected.

The metric modules are built exactly as the Stage 8b ``AnnoResult`` will build
them -- via :func:`~braveheart.metrics.module_output` on the bundle's median
outputs -- so this also exercises that seam.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.core import ECG12, Annoparams
from braveheart.metrics import (
    LeadMorphology,
    ModuleFlags,
    Qualparams,
    VCGCalc,
    VCGMorphology,
    module_output,
)
from braveheart.pipeline import batch_calc
from tests.golden import MUSE_DIR, assert_close
from tests.pipeline.anchor_bridge import median_12l_as_181

EXAMPLE_DIR = MUSE_DIR

# The median beat is now self-produced through filter->annotate->median rather
# than fed from the golden, so allow a little more slack than the Stage-6
# fed-golden-median gates (metrics 1e-11 there). Observed drift is ~1e-13.
MEDIAN_TOL = 1e-9
METRIC_TOL = 1e-9

# VCGMorphology string (loop-direction) fields, compared by equality not delta.
_VCG_MORPH_STR_FIELDS = frozenset(
    {"xy_qrs_loop_dir", "xz_qrs_loop_dir", "zy_qrs_loop_dir", "best_qrs_loop_dir"}
)


@pytest.fixture(scope="module")
def batch_outputs() -> dict[int, Any]:
    """Run ``batch_calc`` once per example from the raw MUSE XML."""
    out = {}
    for i in range(1, 5):
        ecg = ECG12.from_file(EXAMPLE_DIR / f"example{i}.xml")
        out[i] = batch_calc(ecg, Annoparams(), Qualparams())
    return out


def _median_12l_as_181(out: Any, example: int) -> ECG12:
    """The 12L median with the 1.8.2 baseline-anchor swap bridged back to the
    1.8.1-generated goldens — see :func:`anchor_bridge.median_12l_as_181` and
    doc/PARITY.md. The metric comparison keeps its full 1e-9 gate."""
    ecg_raw = ECG12.from_file(EXAMPLE_DIR / f"example{example}.xml")
    return median_12l_as_181(out, ecg_raw, Annoparams())


@pytest.mark.golden
@pytest.mark.parametrize("example", [1, 2, 3, 4])
def test_batch_calc_median_beat(
    batch_outputs: dict[int, Any],
    pipeline_goldens: dict[int, dict[str, Any]],
    example: int,
) -> None:
    """Self-produced median VCG matches the golden median beat."""
    out = batch_outputs[example]
    g = pipeline_goldens[example]
    mv = out.medianvcg1
    for lead, key in (
        ("X", "median_X"),
        ("Y", "median_Y"),
        ("Z", "median_Z"),
        ("VM", "median_VM"),
    ):
        assert_close(
            getattr(mv, lead), np.asarray(g[key], dtype=float), MEDIAN_TOL,
            f"ex{example}.{key}",
        )  # fmt: skip


@pytest.mark.golden
@pytest.mark.parametrize("example", [1, 2, 3, 4])
def test_batch_calc_fiducials(
    batch_outputs: dict[int, Any],
    pipeline_goldens: dict[int, dict[str, Any]],
    example: int,
) -> None:
    """Self-produced median-beat fiducials match the golden (1-based) fiducials."""
    out = batch_outputs[example]
    g = pipeline_goldens[example]
    mb = out.medianbeat
    # Golden fid_* are 1-based; the Beats fiducials are 0-based -> bridge with +1.
    for attr, key in (
        ("Q", "fid_Q"),
        ("QRS", "fid_QRS"),
        ("S", "fid_S"),
        ("T", "fid_T"),
        ("Tend", "fid_Tend"),
    ):
        got = float(getattr(mb, attr)[0]) + 1.0
        assert got == float(g[key]), f"ex{example}.{key}: {got} != {float(g[key])}"


@pytest.mark.golden
@pytest.mark.parametrize("example", [1, 2, 3, 4])
def test_batch_calc_metrics(
    batch_outputs: dict[int, Any],
    pipeline_goldens: dict[int, dict[str, Any]],
    example: int,
) -> None:
    """The three metric modules built on the self-produced median match the golden."""
    out = batch_outputs[example]
    g = pipeline_goldens[example]

    vcgcalc, lead_morph, vcg_morph = module_output(
        _median_12l_as_181(out, example),
        out.medianvcg1,
        out.medianbeat,
        Annoparams(),
        ModuleFlags(),
    )

    for container, labels, golden in (
        (vcgcalc, VCGCalc.labels(), g["geh"]),
        (lead_morph, LeadMorphology.labels(), g["lead_morph"]),
        (vcg_morph, VCGMorphology.labels(), g["vcg_morph"]),
    ):
        for name in labels:
            actual = getattr(container, name)
            expected = getattr(golden, name)
            if name in _VCG_MORPH_STR_FIELDS:
                # The four QRS-loop direction strings compare exactly.
                assert actual == str(expected), f"ex{example}.{name}"
                continue
            # scalars + the two 3-vectors (qrs/t_loop_normal)
            assert_close(
                np.asarray(actual, dtype=float),
                np.asarray(expected, dtype=float),
                METRIC_TOL,
                f"ex{example}.{name}",
            )


@pytest.mark.golden
@pytest.mark.parametrize("example", [1, 2, 3, 4])
def test_batch_calc_bundle_smoke(batch_outputs: dict[int, Any], example: int) -> None:
    """Quality/beat_stats build; HR/NQRS finite (8b golden-tests their scalars)."""
    out = batch_outputs[example]
    assert out.quality is not None
    assert out.beat_stats is not None
    assert np.isfinite(out.hr_orig)
    assert out.NQRS_orig > 0
    assert out.noise.shape == (2,)
