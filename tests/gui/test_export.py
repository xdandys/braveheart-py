"""H2 export: the Controller export methods + MainWindow wiring.

Primary check is the **byte-oracle** (§6): the GUI's results CSV must be identical
to ``braveheart analyze`` for the same file + params, because both go through
``AnnoResult.from_result`` -> ``export_table`` -> the same writer. The rest cover
append semantics, xlsx, ``.anno`` round-trip, and the MainWindow Success!/guard +
button-gating lifecycle.
"""

from __future__ import annotations

import csv
import math
from datetime import datetime
from pathlib import Path

import openpyxl

from braveheart.core import ECG12, Annoparams
from braveheart.gui.controller import Controller
from braveheart.metrics import ModuleFlags, module_output
from braveheart.metrics.qualparams import Qualparams
from braveheart.pipeline import AnnoResult, batch_calc, export_table, write_processed
from tests.golden import MUSE_DIR

_FILE = MUSE_DIR / "example1.xml"
_FMT = "muse_xml"
_NOW = datetime(2020, 1, 2, 3, 4, 5)


def _calculated() -> Controller:
    c = Controller()
    c.load(str(_FILE), _FMT)
    c.calculate()
    return c


def _cli_bytes(tmp_path: Path, note: str, source: str) -> bytes:
    """The reference CSV produced by the CLI analyze path (= ``cli._run_analyze``)."""
    ecg = ECG12.from_file(str(_FILE), _FMT)
    aps, qps = Annoparams(), Qualparams()
    batchout = batch_calc(ecg, aps, qps)
    geh, lead_morph, vcg_morph = module_output(
        batchout.median_12L,
        batchout.medianvcg1,
        batchout.medianbeat,
        aps,
        ModuleFlags(),
    )
    ar = AnnoResult.from_result(
        filename=_FILE.name, note=note, source=source, aps=aps, ecg_raw=ecg,
        batchout=batchout, geh=geh, lead_morph=lead_morph, vcg_morph=vcg_morph,
        now=_NOW,
    )  # fmt: skip
    header, rows = export_table([ar])
    out = tmp_path / "cli.csv"
    write_processed(out, header, rows)
    return out.read_bytes()


# == the byte-oracle ===============================================================


def test_results_csv_byte_identical_to_cli(qapp: object, tmp_path: Path) -> None:
    """GUI Export Data CSV == braveheart analyze for the same file + default params."""
    c = _calculated()
    out = tmp_path / "gui.csv"
    c.export_results(out, fmt=".csv", note="single", now=_NOW)
    assert out.read_bytes() == _cli_bytes(tmp_path, note="single", source=_FMT)


def test_export_results_empty_note_becomes_dot(qapp: object, tmp_path: Path) -> None:
    c = _calculated()
    out = tmp_path / "gui.csv"
    c.export_results(out, fmt=".csv", note="", now=_NOW)
    assert out.read_bytes() == _cli_bytes(tmp_path, note=".", source=_FMT)


def test_export_results_noop_before_calculate(qapp: object, tmp_path: Path) -> None:
    c = Controller()
    c.load(str(_FILE), _FMT)  # loaded but not calculated
    out = tmp_path / "gui.csv"
    c.export_results(out, fmt=".csv", note="single", now=_NOW)
    assert not out.exists()


# == append ========================================================================


def test_export_results_appends_without_duplicate_header(
    qapp: object, tmp_path: Path
) -> None:
    c = _calculated()
    out = tmp_path / "acc.csv"
    c.export_results(out, fmt=".csv", note="one", now=_NOW)
    c.export_results(out, fmt=".csv", note="two", now=_NOW)
    rows = list(csv.reader(out.open()))
    header = rows[0]
    assert rows[1:][0][header.index("note")] == "one"
    assert rows[1:][1][header.index("note")] == "two"
    assert len(rows) == 3  # one header + two data rows
    assert rows[2][0] != header[0]  # no repeated header


# == xlsx ==========================================================================


def test_export_results_xlsx_matches_csv(qapp: object, tmp_path: Path) -> None:
    c = _calculated()
    csv_out, xlsx_out = tmp_path / "r.csv", tmp_path / "r.xlsx"
    c.export_results(csv_out, fmt=".csv", note="single", now=_NOW)
    c.export_results(xlsx_out, fmt=".xlsx", note="single", now=_NOW)

    csv_rows = list(csv.reader(csv_out.open()))
    ws = openpyxl.load_workbook(xlsx_out).active
    xlsx_rows = [[c.value for c in row] for row in ws.iter_rows()]

    assert xlsx_rows[0] == csv_rows[0]  # identical header
    assert len(xlsx_rows) == 2
    # xlsx has no byte-oracle (openpyxl's float round-trip differs by ~1 ulp from the
    # CSV's %.15g string), so numeric cells are compared with tolerance; string cells
    # (pre-rendered vector blocks, dates, note) must match exactly.
    for got, want in zip(xlsx_rows[1], csv_rows[1], strict=True):
        if isinstance(got, (int, float)) and not isinstance(got, bool):
            assert math.isclose(float(got), float(want), rel_tol=1e-12, abs_tol=1e-15)
        else:
            assert (got if got is not None else "") == want


# == .anno =========================================================================


def test_export_anno_round_trips_with_and_without_beats(
    qapp: object, tmp_path: Path
) -> None:
    c = _calculated()
    with_beats, without = tmp_path / "w.anno", tmp_path / "p.anno"
    c.export_anno(with_beats, include_beats=True)
    c.export_anno(without, include_beats=False)

    _, beats = Annoparams.from_file(str(with_beats))
    assert beats is not None
    assert beats.length() == c.state.beats.length()
    _, no_beats = Annoparams.from_file(str(without))
    assert no_beats is None


# == waveform / .mat (smoke through the Controller) ================================


def test_controller_waveform_and_mat_writers(qapp: object, tmp_path: Path) -> None:
    c = _calculated()
    beats_mat, beats_csv = c.export_xyz_beats(tmp_path / "beats.mat")
    med_mat, med_csv = c.export_xyz_medians(tmp_path / "meds.mat")
    data_mat = c.export_signals_mat(tmp_path / "sig.mat", note="n")
    for p in (beats_mat, beats_csv, med_mat, med_csv, data_mat):
        assert p.exists() and p.stat().st_size > 0
    # Paired exports share the chosen base name; the bundle is the exact path.
    assert (beats_mat.name, beats_csv.name) == ("beats.mat", "beats.csv")
    assert data_mat.name == "sig.mat"


# == MainWindow: Save-dialog wiring + Success! lifecycle + gating ==================


def _main_window():  # noqa: ANN202
    from braveheart.gui.main_window import MainWindow

    return MainWindow()


def _mock_save(monkeypatch: object, path: Path) -> None:
    """Make the next getSaveFileName return ``path`` (as (path, selectedFilter))."""
    from braveheart.gui import main_window as mw_module

    monkeypatch.setattr(
        mw_module.QFileDialog,
        "getSaveFileName",
        staticmethod(lambda *a, **k: (str(path), "")),
    )


def test_export_data_dialog_shows_success_and_resets(
    qapp: object, tmp_path: Path, monkeypatch: object
) -> None:
    w = _main_window()
    calc_page = w.info_stack.calc_page
    # Export buttons disabled before Calculate; Success! hidden.
    assert not calc_page.export_button.isEnabled()
    assert not calc_page.success_label.isVisible()

    w.controller.load(str(_FILE), _FMT)
    w.controller.calculate()
    assert calc_page.export_button.isEnabled()

    out = tmp_path / "results.csv"
    _mock_save(monkeypatch, out)
    calc_page.export_button.click()
    assert not calc_page.success_label.isHidden()  # Success! shown
    assert out.exists()

    # Recalculate clears Success! (it only ever reflects the latest export).
    w.controller.calculate()
    assert calc_page.success_label.isHidden()


def test_export_data_dialog_cancel_is_noop(
    qapp: object, tmp_path: Path, monkeypatch: object
) -> None:
    from braveheart.gui import main_window as mw_module

    w = _main_window()
    w.controller.load(str(_FILE), _FMT)
    w.controller.calculate()
    monkeypatch.setattr(  # user cancels the dialog
        mw_module.QFileDialog,
        "getSaveFileName",
        staticmethod(lambda *a, **k: ("", "")),
    )
    w.info_stack.calc_page.export_button.click()
    assert not any(tmp_path.iterdir())  # nothing written
    assert w.info_stack.calc_page.success_label.isHidden()


def test_waveform_buttons_write_chosen_paths(
    qapp: object, tmp_path: Path, monkeypatch: object
) -> None:
    w = _main_window()
    w.controller.load(str(_FILE), _FMT)
    w.controller.calculate()

    _mock_save(monkeypatch, tmp_path / "beats.mat")
    w.rhythm_panel.export_button.click()
    _mock_save(monkeypatch, tmp_path / "meds.mat")
    w.median_panel.export_button.click()
    _mock_save(monkeypatch, tmp_path / "annot.anno")
    w.annotation_panel.export_button.click()

    assert (tmp_path / "beats.mat").exists() and (tmp_path / "beats.csv").exists()
    assert (tmp_path / "meds.mat").exists() and (tmp_path / "meds.csv").exists()
    assert (tmp_path / "annot.anno").exists()
