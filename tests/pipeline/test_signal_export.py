"""H2 library-level export writers: serialize append/xlsx + signal_export.

The signal/waveform/bundle writers serialize already-golden arrays, so the checks
are structural: the CSVs carry the documented columns in order; the ``.mat`` files
round-trip through ``loadmat`` with the right field names + arrays. Byte-parity with
MATLAB is out of scope (scipy's MAT container differs); the results-CSV byte-oracle
lives in ``tests/gui/test_export.py``.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import openpyxl
from scipy.io import loadmat

from braveheart.core import ECG12, Annoparams
from braveheart.metrics import ModuleFlags, module_output
from braveheart.metrics.qualparams import Qualparams
from braveheart.pipeline import (
    append_processed,
    append_processed_xlsx,
    batch_calc,
    export_data_bundle,
    export_medians,
    export_xyz_beats,
)
from braveheart.pipeline.batch_calc import BatchOutput
from tests.golden import MUSE_DIR


def _batchout() -> BatchOutput:
    ecg = ECG12.from_file(str(MUSE_DIR / "example1.xml"), "muse_xml")
    return batch_calc(ecg, Annoparams(), Qualparams())


# == serialize: CSV append =========================================================


def test_append_processed_creates_then_appends(tmp_path: Path) -> None:
    p = tmp_path / "processed.csv"
    header = ["a", "b"]
    append_processed(p, header, [[1, 2.5]])  # absent -> header + row
    append_processed(p, header, [[3, 4.0]])  # present -> row only, no header
    assert p.read_text().splitlines() == ["a,b", "1,2.5", "3,4"]


def test_append_processed_new_file_matches_write(tmp_path: Path) -> None:
    """A first append is identical to a plain write_processed (header + rows)."""
    from braveheart.pipeline import write_processed

    a, b = tmp_path / "a.csv", tmp_path / "b.csv"
    append_processed(a, ["h1", "h2"], [[1.0, 2.0]])
    write_processed(b, ["h1", "h2"], [[1.0, 2.0]])
    assert a.read_bytes() == b.read_bytes()


# == serialize: XLSX append ========================================================


def test_append_processed_xlsx_creates_then_appends(tmp_path: Path) -> None:
    p = tmp_path / "processed.xlsx"
    header = ["a", "b"]
    append_processed_xlsx(p, header, [[1, 2.5]])
    append_processed_xlsx(p, header, [[3, 4.0]])
    ws = openpyxl.load_workbook(p).active
    rows = [[c.value for c in row] for row in ws.iter_rows()]
    assert rows == [["a", "b"], [1, 2.5], [3, 4.0]]


def test_append_processed_xlsx_spells_out_nonfinite(tmp_path: Path) -> None:
    p = tmp_path / "nan.xlsx"
    append_processed_xlsx(p, ["x"], [[float("nan")], [float("inf")]])
    ws = openpyxl.load_workbook(p).active
    rows = [[c.value for c in row] for row in ws.iter_rows()]
    assert rows == [["x"], ["NaN"], ["Inf"]]


# == signal_export: xyz-beats ======================================================


def test_export_xyz_beats_columns_and_mat(tmp_path: Path) -> None:
    bo = _batchout()
    vcg = bo.filtered_vcg
    # The .mat + .csv share the chosen base name, differing only by extension.
    mat_p, csv_p = export_xyz_beats(vcg, tmp_path / "beats.mat")
    assert mat_p.name == "beats.mat"
    assert csv_p.name == "beats.csv"

    data = np.loadtxt(csv_p, delimiter=",")
    assert data.shape[1] == 4
    for i, lead in enumerate((vcg.X, vcg.Y, vcg.Z, vcg.VM)):
        np.testing.assert_allclose(data[:, i], lead)

    m = loadmat(mat_p)
    np.testing.assert_allclose(
        m["xyz_beats"], np.column_stack([vcg.X, vcg.Y, vcg.Z, vcg.VM])
    )


# == signal_export: medians ========================================================


def test_export_medians_columns_and_struct(tmp_path: Path) -> None:
    bo = _batchout()
    m12, mvcg, mb = bo.median_12L, bo.medianvcg1, bo.medianbeat
    mat_p, csv_p = export_medians(m12, mvcg, mb, tmp_path / "meds.mat")
    assert mat_p.name == "meds.mat"
    assert csv_p.name == "meds.csv"

    data = np.loadtxt(csv_p, delimiter=",")
    assert data.shape[1] == 16  # 12 leads + X,Y,Z,VM
    np.testing.assert_allclose(data[:, 0], m12.leads["I"])
    np.testing.assert_allclose(data[:, 11], m12.leads["V6"])
    np.testing.assert_allclose(data[:, 12], mvcg.X)
    np.testing.assert_allclose(data[:, 15], mvcg.VM)

    med = loadmat(mat_p, squeeze_me=True, struct_as_record=False)["medians"]
    np.testing.assert_allclose(med.vm, mvcg.VM)
    np.testing.assert_allclose(med.I, m12.leads["I"])
    np.testing.assert_allclose(np.atleast_1d(med.Q), np.asarray(mb.Q))
    np.testing.assert_allclose(np.atleast_1d(med.Tend), np.asarray(mb.Tend))


# == signal_export: data bundle ====================================================


def test_export_data_bundle_fields(tmp_path: Path) -> None:
    bo = _batchout()
    geh, lead_morph, vcg_morph = module_output(
        bo.median_12L, bo.medianvcg1, bo.medianbeat, Annoparams(), ModuleFlags()
    )
    p = export_data_bundle(
        bo,
        beats=bo.beats_final,
        geh=geh,
        lead_morph=lead_morph,
        vcg_morph=vcg_morph,
        aps=Annoparams(),
        filename="example1.xml",
        note="a note",
        source="muse_xml",
        path=tmp_path / "example1_data.mat",
    )
    assert p.name == "example1_data.mat"

    d = loadmat(p, squeeze_me=True, struct_as_record=False)["data"]
    assert str(d.filename) == "example1.xml"
    # Raw + filtered signals survive as nested structs with their lead arrays.
    np.testing.assert_allclose(d.vcg_filtered.X, bo.filtered_vcg.X)
    np.testing.assert_allclose(d.ecg_raw.I, bo.ecg_raw.leads["I"])
    np.testing.assert_allclose(d.median_12L.V6, bo.median_12L.leads["V6"])
    # misc scalar metadata.
    assert str(d.misc.note) == "a note"
    assert str(d.misc.source) == "muse_xml"
    assert int(d.misc.num_initial_beats) == int(bo.NQRS_orig)
