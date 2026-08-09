"""Stage 11 abnormal corpus (Tier B): end-to-end Quality parity on real EDFs.

Two real 200 Hz EDFs that exercise Quality resilience branches the clean sinus
examples never hit, run through the full port pipeline at
``wavelet_level_highpass = 9`` and diffed against MATLAB (``gen_goldens_stage11_
abnormal.m``):

  - ``converted_20250831_134140.edf`` -- valid median beat but ``nnet_flag = 1``
    (the non-early-out NNet-flag Quality path) with a rich spread of range flags.
  - ``converted_20250831_140700.edf`` -- a NaN median fiducial that trips the
    Quality NaN-fiducial early-out end-to-end (``mb_isnan = 1``; ``sum_se`` present).

The corpus contains NO ``missing_lead = 1`` or genuine non-early-out
``nnet_nan = 1`` file, so those two sub-branches have no real trigger and are left
uncovered by golden (``missing_leads`` itself is Stage-3 golden-tested). See
``tests/data/PROVENANCE.md``.

Upstream-1.8.2 note: on these noisy records the 4-state Viterbi decoder produces
*different* (valid) median-beat fiducials than the 1.8.1 3-state decoder the
goldens were made with, and the baseline-anchor swap shifts the 12L. The
``port_rows`` parity fixture therefore runs with the reference 1.8.1 decoder
injected (:func:`anchor_bridge.viterbi_decode_3state_181`) and the bridged 12L
median (:func:`anchor_bridge.median_12l_as_181`) so every golden stays exact and
MATLAB-anchored. The production 1.8.2 behavior on the same files is pinned
separately (port-derived, sanity-checked — MATLAB 1.8.2 is unavailable) in
``test_v182_median_annotation_pin``. See ``doc/PARITY.md``.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import numpy as np
import pytest

import braveheart.annotate.nnet as _nnet
from braveheart.core import Annoparams
from braveheart.core.ecg12 import ECG12
from braveheart.metrics import ModuleFlags, Quality, Qualparams, module_output
from braveheart.pipeline.annoresult import AnnoResult, build_header, export_table
from braveheart.pipeline.batch_calc import batch_calc
from tests.golden import EDF_DIR, assert_close
from tests.pipeline.anchor_bridge import median_12l_as_181, viterbi_decode_3state_181

# Same tolerances as test_stage11.py: non-sum_se numerics ~1e-7, the float32 ONNX
# sum_se ~1e-4, loop-normal 3-vectors ~1e-10.
NUMERIC_TOL = 1e-7
SUM_SE_TOL = 1e-4
LOOPNORM_TOL = 1e-10

_FLAGS = ModuleFlags()
_HEADER = build_header()
_QRS_LN = _HEADER.index("qrs_loop_normal")
_T_LN = _HEADER.index("t_loop_normal")

FILES = [
    "converted_20250831_134140.edf",  # non-early-out nnet_flag=1
    "converted_20250831_140700.edf",  # NaN-fiducial early-out (mb_isnan=1)
]


def _as_float(cell: Any) -> float | None:
    if isinstance(cell, str):
        try:
            return float(cell)
        except ValueError:
            return None
    return float(cell)


def _golden_records(golden: dict[str, Any]) -> dict[str, Any]:
    return {str(rec.file): rec for rec in np.atleast_1d(golden["data"])}


@pytest.fixture(scope="module")
def port_rows(func_goldens_stage11_abnormal: dict[str, Any]) -> dict[str, Any]:
    """Run the pipeline once per file with the 1.8.1 bridges; cache row + flags.

    The 1.8.1 3-state Viterbi is injected and the 12L median bridged (see module
    docstring) so the MATLAB-1.8.1 goldens stay exact.
    """
    aps = dataclasses.replace(Annoparams(), wavelet_level_highpass=9)
    qps = Qualparams()
    out: dict[str, Any] = {}
    mp = pytest.MonkeyPatch()
    mp.setattr(_nnet, "viterbi_decode", viterbi_decode_3state_181)
    try:
        for fname in _golden_records(func_goldens_stage11_abnormal):
            path = EDF_DIR / fname
            if not path.is_file():
                pytest.skip(f"missing real-world EDF corpus: {path}")
            ecg = ECG12.from_file(path, "edf")
            bo = batch_calc(ecg, aps, qps)
            out[fname] = (ecg, bo)
    finally:
        mp.undo()

    for fname, (ecg, bo) in out.items():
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
            "quality": bo.quality,
            "mb_isnan": int(bool(np.isnan(bo.medianbeat.beatmatrix()).any())),
            "geh_isnan": bool(np.isnan(geh.svg_x)),
            "lead_morph_isnan": bool(np.isnan(lead_morph.L1_r_wave)),
            "vcg_morph_isnan": bool(np.isnan(vcg_morph.TCRT)),
        }
    return out


@pytest.mark.golden
@pytest.mark.parametrize("fname", FILES)
def test_quality_fields_match_matlab(
    fname: str,
    func_goldens_stage11_abnormal: dict[str, Any],
    port_rows: dict[str, Any],
) -> None:
    """All 18 Quality fields reproduce MATLAB end-to-end on the real EDF."""
    rec = _golden_records(func_goldens_stage11_abnormal)[fname]
    got: Quality = port_rows[fname]["quality"]
    gq = rec.quality
    for name in Quality.labels():
        tol = SUM_SE_TOL if name == "sum_se" else NUMERIC_TOL
        assert_close(
            np.asarray(getattr(got, name), dtype=float),
            np.asarray(float(getattr(gq, name)), dtype=float),
            tol,
            f"{fname}.{name}",
        )


@pytest.mark.golden
@pytest.mark.parametrize("fname", FILES)
def test_median_beat_nan_matches_matlab(
    fname: str,
    func_goldens_stage11_abnormal: dict[str, Any],
    port_rows: dict[str, Any],
) -> None:
    """The NaN-fiducial early-out fires (or not) on the same files as MATLAB."""
    rec = _golden_records(func_goldens_stage11_abnormal)[fname]
    assert port_rows[fname]["mb_isnan"] == int(rec.mb_isnan)


@pytest.mark.golden
@pytest.mark.parametrize("fname", FILES)
def test_annoresult_row_matches_matlab(
    fname: str,
    func_goldens_stage11_abnormal: dict[str, Any],
    port_rows: dict[str, Any],
) -> None:
    """Full 438-column AnnoResult row parity (finite cells + NaN positions)."""
    rec = _golden_records(func_goldens_stage11_abnormal)[fname]
    assert int(rec.ok) == 1, f"MATLAB itself failed on {fname}"
    prow = port_rows[fname]["row"]
    grow = np.atleast_1d(rec.row_num).astype(float)
    assert len(prow) == len(grow) == len(_HEADER)

    for col, (name, pv, gv) in enumerate(zip(_HEADER, prow, grow, strict=True)):
        if col in (_QRS_LN, _T_LN):
            continue  # loop-normal vectors handled separately
        pf = _as_float(pv)
        if pf is None:
            continue  # genuine text column
        tol = SUM_SE_TOL if name == "sum_se" else NUMERIC_TOL
        if np.isnan(pf) or np.isnan(gv):
            assert np.isnan(pf) == np.isnan(gv), f"{fname}:{name} NaN mismatch"
            continue
        d = abs(pf - gv)
        assert d <= tol, f"{fname}:{name} |Δ|={d:.3e} > {tol:.1e}"


@pytest.mark.golden
@pytest.mark.parametrize("fname", FILES)
def test_loop_normal_vectors_match_matlab(
    fname: str,
    func_goldens_stage11_abnormal: dict[str, Any],
    port_rows: dict[str, Any],
) -> None:
    rec = _golden_records(func_goldens_stage11_abnormal)[fname]
    prow = port_rows[fname]["row"]
    for col, gkey in ((_QRS_LN, "qrs_loop_normal"), (_T_LN, "t_loop_normal")):
        gvec = np.atleast_1d(getattr(rec, gkey)).astype(float)
        pvec = np.array([float(x) for x in str(prow[col]).split()], dtype=float)
        if np.isnan(gvec).all() and np.isnan(pvec).all():
            continue
        assert pvec.shape == gvec.shape
        assert_close(pvec, gvec, LOOPNORM_TOL, f"{fname}:{gkey}")


@pytest.mark.golden
@pytest.mark.parametrize("fname", FILES)
def test_fiducials_and_module_nan_match_matlab(
    fname: str,
    func_goldens_stage11_abnormal: dict[str, Any],
    port_rows: dict[str, Any],
) -> None:
    rec = _golden_records(func_goldens_stage11_abnormal)[fname]
    pr = port_rows[fname]
    for attr in ("Q", "QRS", "S", "T", "Tend"):
        got = np.asarray(getattr(pr["beats"], attr), dtype=float) + 1.0  # 0- -> 1-based
        exp = np.atleast_1d(getattr(rec, attr)).astype(float)
        assert got.shape == exp.shape, f"{fname}:{attr} shape {got.shape}!={exp.shape}"
        assert_close(got, exp, 0.0, f"{fname}:{attr}")
    assert pr["geh_isnan"] == bool(rec.geh_isnan)
    assert pr["lead_morph_isnan"] == bool(rec.lead_morph_isnan)
    assert pr["vcg_morph_isnan"] == bool(rec.vcg_morph_isnan)


# ---------------------------------------------------------------------------
# Production (1.8.2, no bridges) behavior pin. These expectations are
# PORT-DERIVED — MATLAB 1.8.2 is unavailable to golden them — but they are
# sanity-anchored: the 4-state decoder now yields strictly ordered median-beat
# fiducials on both noisy records where the 1.8.1 decoder produced an invalid
# path (NaN fiducials / NaN modules), which is the documented intent of the
# upstream change. Beat-level fiducials and sum_se are unchanged from 1.8.1 and
# stay MATLAB-anchored in the tests above.
# ---------------------------------------------------------------------------

# fname -> expected 0-based median-beat [Q, QRS, S, Tend] under 1.8.2.
_V182_MEDIANBEAT_PIN = {
    "converted_20250831_134140.edf": [11.0, 22.0, 38.0, 80.0],
    "converted_20250831_140700.edf": [110.0, 120.0, 128.0, 189.0],
}


@pytest.mark.parametrize("fname", FILES)
def test_v182_median_annotation_pin(fname: str) -> None:
    """The 4-state decoder rescues the median-beat annotation on both records."""
    path = EDF_DIR / fname
    if not path.is_file():
        pytest.skip(f"missing real-world EDF corpus: {path}")
    aps = dataclasses.replace(Annoparams(), wavelet_level_highpass=9)
    ecg = ECG12.from_file(path, "edf")
    bo = batch_calc(ecg, aps, Qualparams())

    mb = bo.medianbeat.beatmatrix().ravel().astype(float)
    np.testing.assert_array_equal(mb, _V182_MEDIANBEAT_PIN[fname])
    assert np.all(np.diff(mb) > 0)  # strictly ordered Q < QRS < S < Tend

    geh, lead_morph, vcg_morph = module_output(
        bo.median_12L, bo.medianvcg1, bo.medianbeat, aps, _FLAGS
    )
    # All three metric modules now compute (1.8.1 NaN'd them on these files).
    assert not np.isnan(geh.svg_x)
    assert not np.isnan(lead_morph.L1_r_wave)
    assert not np.isnan(vcg_morph.TCRT)
