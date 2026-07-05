"""Golden test for the Stage-8b ``AnnoResult`` row + the ``cells()`` formatters.

Builds an :class:`~braveheart.pipeline.annoresult.AnnoResult` from ``batch_calc``
on each raw example ECG and checks the 23 info columns + the batchout scalars
against ``func_goldens_stage8.mat`` (the new coverage: ``hr_orig``, ``noise``,
``NQRS_orig``, ``correlation_test``, ``num_*_removed``, ``quality.*``, and the
``pacing_detected``/``num_paced_leads`` logic). The three metric blocks are already
golden via ``pipeline_example{1..4}.mat`` / Stage 8a, so here we assert the header
structure (438 columns) and that the vector cells parse back to the right numbers.

``proc_date``/``proc_time`` are nondeterministic and excluded (as in the golden).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import numpy as np
import pytest

from braveheart.core import ECG12, Annoparams
from braveheart.core._export import format_cell_numeric
from braveheart.metrics import ModuleFlags, Qualparams, module_output
from braveheart.pipeline import batch_calc
from braveheart.pipeline.annoresult import AnnoResult, build_header, export_table
from tests.golden import REPO_ROOT, assert_close

EXAMPLE_DIR = REPO_ROOT / "original" / "Example ECGs"
_NOW = datetime(2026, 7, 5, 12, 0)

# Scalar batchout tolerances: these go through mean/log/quality logistic paths, a
# touch looser than the metric-struct gates but still tight.
SCALAR_TOL = 1e-6

# (AnnoResult.info index, golden field name) for the integer count columns.
_INT_COLS = [
    (6, "freq"), (7, "num_samples"), (8, "num_beats"), (9, "NQRS_orig"),
    (10, "num_pvcs_removed"), (11, "num_outliers_removed"),
    (12, "num_manual_removed"), (13, "num_bad_removed"),
]  # fmt: skip

# (AnnoResult.info index, golden field name, tol) for the float columns. sum_se is
# the NNetV2 Shannon-entropy value; the ONNX net emits float32, so it carries the
# same ~1e-6 slack documented in Stage 4a rather than the tight scalar gate.
_FLOAT_COLS = [
    (16, "hr", SCALAR_TOL), (17, "cross_corr", SCALAR_TOL),
    (18, "noise_hf", SCALAR_TOL), (19, "noise_lf", SCALAR_TOL),
    (20, "quality_prob", SCALAR_TOL), (21, "sum_se", 1e-5),
    (22, "missing_lead", SCALAR_TOL),
]  # fmt: skip


@pytest.fixture(scope="module")
def anno_results() -> dict[int, AnnoResult]:
    """Build one AnnoResult per example from ``batch_calc`` + ``module_output``."""
    out: dict[int, AnnoResult] = {}
    for i in range(1, 5):
        ecg = ECG12.from_file(EXAMPLE_DIR / f"example{i}.xml")
        aps = Annoparams()
        bo = batch_calc(ecg, aps, Qualparams())
        geh, lm, vm = module_output(
            bo.median_12L, bo.medianvcg1, bo.medianbeat, aps, ModuleFlags()
        )
        out[i] = AnnoResult.from_result(
            filename=f"example{i}.xml", note="batch", source="muse_xml", aps=aps,
            ecg_raw=ecg, batchout=bo, geh=geh, lead_morph=lm, vcg_morph=vm, now=_NOW,
        )  # fmt: skip
    return out


@pytest.mark.golden
@pytest.mark.parametrize("example", [1, 2, 3, 4])
def test_annoresult_info_scalars(
    anno_results: dict[int, AnnoResult],
    func_goldens_stage8: dict[str, Any],
    example: int,
) -> None:
    """The 23 info columns reproduce the MATLAB AnnoResult scalars."""
    info = anno_results[example].info
    g = func_goldens_stage8["data"][example - 1]

    assert info[0] == f"example{example}.xml"
    assert info[1] == "1.8.1"
    assert info[2] == "batch"
    assert info[5] == "muse_xml"

    for idx, field in _INT_COLS:
        assert int(info[idx]) == int(getattr(g, field)), field
    for idx, field, tol in _FLOAT_COLS:
        assert_close(float(info[idx]), float(getattr(g, field)), tol, field)


@pytest.mark.golden
@pytest.mark.parametrize("example", [1, 2, 3, 4])
def test_annoresult_pacing(
    anno_results: dict[int, AnnoResult],
    func_goldens_stage8: dict[str, Any],
    example: int,
) -> None:
    """pacing_detected / num_paced_leads match (example4 fires the width filter)."""
    info = anno_results[example].info
    g = func_goldens_stage8["data"][example - 1]

    # pacing_detected: golden is 0/1 (never '' here since spike_removal defaults on).
    assert int(info[14]) == int(g.pacing_detected)
    # num_paced_leads: '' on every example (golden stored '' as NaN).
    assert info[15] == ""
    assert np.isnan(float(g.num_paced_leads))


@pytest.mark.golden
def test_annoresult_header(func_goldens_stage8: dict[str, Any]) -> None:
    """The assembled header matches MATLAB's export_data header exactly (438 cols)."""
    header = build_header()
    golden_header = [str(x) for x in func_goldens_stage8["header"]]
    assert len(header) == 438
    assert header == golden_header


@pytest.mark.golden
@pytest.mark.parametrize("example", [1, 2, 3, 4])
def test_annoresult_row_width(
    anno_results: dict[int, AnnoResult],
    func_goldens_stage8: dict[str, Any],
    example: int,
) -> None:
    """Each data row has the golden column count (header/row alignment)."""
    row = anno_results[example].row()
    g = func_goldens_stage8["data"][example - 1]
    assert len(row) == int(g.num_cols) == len(build_header())


@pytest.mark.golden
@pytest.mark.parametrize("example", [1, 2, 3, 4])
def test_annoresult_quality_vector(
    anno_results: dict[int, AnnoResult],  # noqa: ARG001 - shares the module fixture
    func_goldens_stage8: dict[str, Any],
    example: int,
) -> None:
    """The Quality flag vector (check_ecg_list order) matches the golden."""
    ecg = ECG12.from_file(EXAMPLE_DIR / f"example{example}.xml")
    bo = batch_calc(ecg, Annoparams(), Qualparams())
    g = func_goldens_stage8["data"][example - 1]
    assert_close(bo.quality.vector(), np.asarray(g.quality_vector, float), 1e-9)
    assert float(bo.quality.counter()) == float(g.quality_counter)


def test_annoresult_export_table_shape(anno_results: dict[int, AnnoResult]) -> None:
    """export_table stacks header + one row per result, all the same width."""
    header, rows = export_table(list(anno_results.values()))
    assert len(rows) == 4
    assert all(len(r) == len(header) for r in rows)


@pytest.mark.parametrize("example", [1, 2])
def test_beats_cells_parse_back(
    anno_results: dict[int, AnnoResult], example: int
) -> None:
    """Beats index cells are space-joined 1-based indices that parse back cleanly."""
    ecg = ECG12.from_file(EXAMPLE_DIR / f"example{example}.xml")
    bo = batch_calc(ecg, Annoparams(), Qualparams())
    # Beats.cells()[0] is the Q field (first non-excluded property), 1-based.
    q_cell = bo.beats_final.cells()[0]
    parsed = np.array([float(t) for t in q_cell.split()])
    assert np.allclose(parsed, np.asarray(bo.beats_final.Q, float) + 1.0)


def test_format_cell_numeric_unit() -> None:
    """The mat2str-strip / num2str formatter: scalars, vectors, empty, NaN."""
    assert format_cell_numeric(94.0) == "94"
    assert format_cell_numeric(5.5) == "5.5"
    assert format_cell_numeric(np.array([1.0, 2.0, 3.0])) == "1 2 3"
    assert format_cell_numeric(np.array([936.0, 936.0, 938.0])) == "936 936 938"
    assert format_cell_numeric(np.array([])) == ""
    assert format_cell_numeric(None) == ""
    assert format_cell_numeric(float("nan")) == "NaN"
