"""Stage 11 (FIXME resilience-parity): the 4 pathological 200 Hz EDFs.

These real-world records (200 Hz, 2000 samples/lead) exercise resilience branches
the clean 500 Hz MUSE examples never hit. Before the FIXME fixes the port
hard-crashed inside ``batch_calc`` on all four; MATLAB 1.8.1 degraded gracefully
(per-module / per-beat try->NaN). After the fixes the port must reproduce MATLAB's
whole ``AnnoResult`` row: finite cells to ~1e-9, NaN cells where MATLAB NaNs a
failed module (e.g. VCG-morph on 133530), and identical per-beat fiducials.

Goldens captured by ``gen_goldens_stage11.m`` at ``wavelet_level_highpass = 9``
(the required 200 Hz filter level -- see FIXME.md §1). The 4 EDF fixtures are
vendored at ``tests/data/ecg/edf/``; the skip guard remains for environments
where they are absent.

Upstream-1.8.2 note: the metric modules are built from the *bridged* 12L median
(:func:`anchor_bridge.median_12l_as_181`) so the 1.8.1 goldens stay exact — on
133530 the anchor swap legitimately changes the 12L baseline a lot (its broken
raw-peak baseline is what 1.8.2 fixed) and un-NaNs the VCG-morph module; see
doc/PARITY.md.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import numpy as np
import pytest

from braveheart.core import Annoparams
from braveheart.core.ecg12 import ECG12
from braveheart.metrics import ModuleFlags, Qualparams, module_output
from braveheart.pipeline.annoresult import AnnoResult, build_header, export_table
from braveheart.pipeline.batch_calc import batch_calc
from tests.golden import EDF_DIR, assert_close
from tests.pipeline.anchor_bridge import median_12l_as_181

DATA_DIR = EDF_DIR

# Non-sum_se numeric columns match MATLAB to 7.4e-9 (worst: a qrst_area cell);
# sum_se rides the float32 ONNX net (~1.9e-6). Loop-normal 3-vectors match to 0.
NUMERIC_TOL = 1e-7
SUM_SE_TOL = 1e-4
LOOPNORM_TOL = 1e-10

_FLAGS = ModuleFlags()


def _as_float(cell: Any) -> float | None:
    """Numeric value of an export cell, or None for a genuine text column.

    Numbers pass through; numeric strings (incl. the port's ``"NaN"`` renderings,
    e.g. SDNN) parse; multi-number loop-normal strings and real text return None.
    """
    if isinstance(cell, str):
        try:
            return float(cell)
        except ValueError:
            return None
    return float(cell)


def _golden_records(golden: dict[str, Any]) -> dict[str, Any]:
    return {str(rec.file): rec for rec in np.atleast_1d(golden["data"])}


@pytest.fixture(scope="module")
def port_rows(func_goldens_stage11: dict[str, Any]) -> dict[str, Any]:
    """Run the full port pipeline once per file; cache (row, fiducials, isnan)."""
    aps = dataclasses.replace(Annoparams(), wavelet_level_highpass=9)
    qps = Qualparams()
    out: dict[str, Any] = {}
    for fname in _golden_records(func_goldens_stage11):
        path = DATA_DIR / fname
        if not path.is_file():
            pytest.skip(f"missing real-world EDF corpus: {path}")
        ecg = ECG12.from_file(path, "edf")
        bo = batch_calc(ecg, aps, qps)
        geh, lead_morph, vcg_morph = module_output(
            median_12l_as_181(bo, ecg, aps), bo.medianvcg1, bo.medianbeat, aps, _FLAGS
        )
        ar = AnnoResult.from_result(
            filename=fname,
            note="batch",
            source="edf",
            aps=aps,
            ecg_raw=ecg,
            batchout=bo,
            geh=geh,
            lead_morph=lead_morph,
            vcg_morph=vcg_morph,
        )
        _, rows = export_table([ar])
        out[fname] = {
            "row": rows[0],
            "beats": bo.beats_final,
            "geh_isnan": bool(np.isnan(geh.svg_x)),
            "lead_morph_isnan": bool(np.isnan(lead_morph.L1_r_wave)),
            "vcg_morph_isnan": bool(np.isnan(vcg_morph.TCRT)),
        }
    return out


FILES = [
    "converted_20250831_133530.edf",  # Bug #1 baseline_shift_hfs, VCG-morph -> NaN
    "converted_20250831_190030.edf",  # Bug #2 wave_start2 all-NaN
    "converted_20250831_200030.edf",  # Bug #3 deriv5 short window
    "converted_20250831_215220.edf",  # Bug #2 again
]

_HEADER = build_header()
_QRS_LN = _HEADER.index("qrs_loop_normal")
_T_LN = _HEADER.index("t_loop_normal")


@pytest.mark.golden
@pytest.mark.parametrize("fname", FILES)
def test_annoresult_row_matches_matlab(
    fname: str, func_goldens_stage11: dict[str, Any], port_rows: dict[str, Any]
) -> None:
    rec = _golden_records(func_goldens_stage11)[fname]
    assert int(rec.ok) == 1, f"MATLAB itself failed on {fname}"
    prow = port_rows[fname]["row"]
    grow = np.atleast_1d(rec.row_num).astype(float)
    assert len(prow) == len(grow) == len(_HEADER)

    worst = 0.0
    for col, (name, pv, gv) in enumerate(zip(_HEADER, prow, grow, strict=True)):
        if col in (_QRS_LN, _T_LN):
            continue  # loop-normal 3-vectors handled separately
        pf = _as_float(pv)
        if pf is None:
            continue  # genuine text column (filename/date/format/note/version)
        # pf covers numbers AND numeric strings incl. the port's "NaN" cells (e.g.
        # SDNN), so a finite-vs-NaN divergence is caught here rather than skipped.
        tol = SUM_SE_TOL if name == "sum_se" else NUMERIC_TOL
        if np.isnan(pf) or np.isnan(gv):
            assert np.isnan(pf) == np.isnan(gv), f"{fname}:{name} NaN mismatch"
            continue
        d = abs(pf - gv)
        assert d <= tol, f"{fname}:{name} |Δ|={d:.3e} > {tol:.1e}"
        worst = max(worst, d if name != "sum_se" else 0.0)
    assert worst <= NUMERIC_TOL


@pytest.mark.golden
@pytest.mark.parametrize("fname", FILES)
def test_loop_normal_vectors_match_matlab(
    fname: str, func_goldens_stage11: dict[str, Any], port_rows: dict[str, Any]
) -> None:
    rec = _golden_records(func_goldens_stage11)[fname]
    prow = port_rows[fname]["row"]
    for col, gkey in ((_QRS_LN, "qrs_loop_normal"), (_T_LN, "t_loop_normal")):
        gvec = np.atleast_1d(getattr(rec, gkey)).astype(float)
        pvec = np.array([float(x) for x in str(prow[col]).split()], dtype=float)
        # A failed VCG-morph module (e.g. 133530) makes both engines emit a
        # degenerate all-NaN loop-normal cell (MATLAB/port allnan() -> scalar NaN);
        # its rendered length is irrelevant, so treat all-NaN as parity-equal.
        if np.isnan(gvec).all() and np.isnan(pvec).all():
            continue
        assert pvec.shape == gvec.shape
        assert_close(pvec, gvec, LOOPNORM_TOL, f"{fname}:{gkey}")


@pytest.mark.golden
@pytest.mark.parametrize("fname", FILES)
def test_fiducials_match_matlab(
    fname: str, func_goldens_stage11: dict[str, Any], port_rows: dict[str, Any]
) -> None:
    rec = _golden_records(func_goldens_stage11)[fname]
    beats = port_rows[fname]["beats"]
    for attr in ("Q", "QRS", "S", "T", "Tend"):
        got = np.asarray(getattr(beats, attr), dtype=float) + 1.0  # 0-based -> 1-based
        exp = np.atleast_1d(getattr(rec, attr)).astype(float)
        assert got.shape == exp.shape, f"{fname}:{attr} shape {got.shape}!={exp.shape}"
        # Tend may carry NaN; assert_close treats matching-NaN as equal.
        assert_close(got, exp, 0.0, f"{fname}:{attr}")


@pytest.mark.golden
@pytest.mark.parametrize("fname", FILES)
def test_module_nan_flags_match_matlab(
    fname: str, func_goldens_stage11: dict[str, Any], port_rows: dict[str, Any]
) -> None:
    rec = _golden_records(func_goldens_stage11)[fname]
    pr = port_rows[fname]
    assert pr["geh_isnan"] == bool(rec.geh_isnan)
    assert pr["lead_morph_isnan"] == bool(rec.lead_morph_isnan)
    assert pr["vcg_morph_isnan"] == bool(rec.vcg_morph_isnan)
