"""H3 Utilities panel: angle converter, module flags, cores, View-Data, error log.

The numeric checks lean on the library (``azel2xyz``/``spatial_angle`` are golden;
``ModuleFlags`` gating is ``module_output``'s), so these tests cover the *wiring*:
that the widgets read/write the right values and that a de-selected module falls
through to its ``allnan`` object exactly as MATLAB's ``flags`` struct does.
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest
from PySide6.QtWidgets import QTableWidget

from braveheart.core import Annoparams
from braveheart.gui.controller import Controller
from braveheart.gui.dialogs.demographics_data import DemographicsDataDialog
from braveheart.gui.error_log import write_error_log
from braveheart.gui.main_window import MainWindow
from braveheart.gui.panels.utilities_page import INFO_BUTTONS
from braveheart.io import EcgDemographics
from braveheart.math import azel2xyz, spatial_angle
from braveheart.metrics import ModuleFlags
from braveheart.pipeline import detect_num_cores
from tests.golden import MUSE_DIR

_FILE = MUSE_DIR / "example1.xml"
_FMT = "muse_xml"


def _window() -> MainWindow:
    return MainWindow(Controller())


# == angle converter ===============================================================


def test_angle_converter_matches_library(qapp: object) -> None:
    """Calculate Angle writes azel2xyz X/Y/Z and the spatial angle to the readouts."""
    up = _window().info_stack.utilities_page
    vecs = {"v1": (1.3, 37.0, 62.0), "v2": (0.8, -20.0, 105.0)}
    for prefix, (mag, az, el) in vecs.items():
        up.inputs[f"{prefix}_mag_txt"].setText(str(mag))
        up.inputs[f"{prefix}_az_txt"].setText(str(az))
        up.inputs[f"{prefix}_el_txt"].setText(str(el))
    up.calc_angle_button.click()

    xyz = {p: azel2xyz(*v) for p, v in vecs.items()}
    for prefix, (x, y, z) in xyz.items():
        assert float(up.readouts[f"{prefix}_x_txt"].text()) == pytest.approx(
            round(x, 3), abs=1e-9
        )
        assert float(up.readouts[f"{prefix}_y_txt"].text()) == pytest.approx(
            round(y, 3), abs=1e-9
        )
        assert float(up.readouts[f"{prefix}_z_txt"].text()) == pytest.approx(
            round(z, 3), abs=1e-9
        )
    expected = round(spatial_angle(xyz["v1"], xyz["v2"]), 2)
    assert float(up.readouts["v1_v2_angle_txt"].text()) == pytest.approx(
        expected, abs=1e-9
    )


def test_angle_converter_ignores_non_numeric(qapp: object) -> None:
    """Garbage input is a no-op (= MATLAB str2num → empty), readouts unchanged."""
    up = _window().info_stack.utilities_page
    before = up.readouts["v1_v2_angle_txt"].text()
    up.inputs["v1_mag_txt"].setText("abc")
    up.calc_angle_button.click()
    assert up.readouts["v1_v2_angle_txt"].text() == before


# == module flags ==================================================================


def test_module_flag_off_blanks_that_module(qapp: object) -> None:
    """Unchecking VCG Morphology → that module is allnan; the others stay computed."""
    win = _window()
    win.controller.load(str(_FILE), _FMT)
    win.info_stack.utilities_page.vcg_morph_option_check.setChecked(False)
    win.controller.calculate()

    state = win.controller.state
    assert state.module_flags is not None
    assert state.module_flags.vcg_morph_flag is False
    assert math.isnan(state.vcg_morph.TCRT)  # allnan substitute
    # GEH + lead morphology still computed (their flags stayed on).
    assert not math.isnan(state.geh.svg_x)


def test_module_flags_default_all_on(qapp: object) -> None:
    """With every box checked, Calculate computes all three modules (CLI parity)."""
    win = _window()
    win.controller.load(str(_FILE), _FMT)
    win.controller.calculate()
    state = win.controller.state
    assert state.module_flags == ModuleFlags()
    assert not math.isnan(state.vcg_morph.TCRT)


def test_module_flags_provider_registered(qapp: object) -> None:
    """MainWindow wires the provider so calculate() reads the live checkboxes."""
    win = _window()
    up = win.info_stack.utilities_page
    up.geh_option_check.setChecked(False)
    up.lead_morph_option_check.setChecked(True)
    up.vcg_morph_option_check.setChecked(False)
    flags = win.controller._module_flags_provider()  # type: ignore[misc]
    assert flags == ModuleFlags(
        vcg_calc_flag=False, lead_morph_flag=True, vcg_morph_flag=False
    )


# == multiple cores ================================================================


def test_cores_combo_populated(qapp: object) -> None:
    """The combo lists 1..N and defaults to N (all cores) = detect_num_cores()."""
    up = _window().info_stack.utilities_page
    n = detect_num_cores()
    assert up.num_cores_combo.count() == n
    assert up.num_cores_combo.currentText() == str(n)
    assert up.cores_avail_label.text() == f"# Cores Available: {n}"


# == demographics View Data ========================================================


def test_view_data_gated_on_load(qapp: object) -> None:
    """View Data is disabled until a file is loaded (it reads the file's metadata)."""
    win = _window()
    up = win.info_stack.utilities_page
    assert not up.view_data_button.isEnabled()
    win.controller.load(str(_FILE), _FMT)
    assert up.view_data_button.isEnabled()


def test_view_data_dialog_shows_fields(qapp: object) -> None:
    """The dialog renders every EcgDemographics field (full M-struct) as a row."""
    demo = EcgDemographics(
        filename="ecg.xml",
        patient_id="P7",
        lastname="Doe",
        age="57",
        sex="M",
        race="White",
    )
    dialog = DemographicsDataDialog(demo)
    table = dialog.findChild(QTableWidget)
    assert table.rowCount() == 10  # the full M struct
    values = {table.item(r, 0).text(): table.item(r, 1).text() for r in range(10)}
    assert values["Filename"] == "ecg.xml"
    assert values["Patient ID"] == "P7"
    assert values["Last Name"] == "Doe"
    assert values["Age"] == "57"
    assert values["Race"] == "White"
    assert values["DOB"] == "N/A"  # unset field falls back to the sentinel


# == info buttons ==================================================================


def test_info_buttons_are_github_links(qapp: object) -> None:
    """Every info button carries a BRAVEHEART GitHub URL; Check Updates = the repo."""
    urls = {attr: url for attr, _caption, url in INFO_BUTTONS}
    assert urls["check_updates_button"] == "https://github.com/BIVectors/BRAVEHEART"
    for attr in ("user_manual_button", "equations_button", "variables_button"):
        assert urls[attr].startswith(
            "https://github.com/BIVectors/BRAVEHEART/blob/main/"
        )
        assert urls[attr].endswith(".pdf")


# == error logging =================================================================


def test_write_error_log_contents(tmp_path: Path) -> None:
    """The log carries the header + an Annoparams dump + the traceback."""
    exc = RuntimeError("boom")
    path = write_error_log(tmp_path, "example1.xml", Annoparams(), exc)
    text = path.read_text()
    assert path.name.startswith("braveheart_error_log_")
    assert "FILE: example1.xml" in text
    assert "OPERATING SYSTEM:" in text
    assert "AnnoParams:" in text
    assert "pkthresh" in text  # a real Annoparams field name
    assert "RuntimeError: boom" in text


def test_calculate_failure_writes_log_when_enabled(
    qapp: object, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With Error Logging on, a Calculate that raises drops a log and re-raises."""
    monkeypatch.chdir(tmp_path)
    win = _window()
    win.controller.load(str(_FILE), _FMT)
    win.info_stack.utilities_page.errorlog_check.setChecked(True)

    def _boom() -> ModuleFlags:
        raise RuntimeError("calc failed")

    win.controller.set_module_flags_provider(_boom)
    with pytest.raises(RuntimeError, match="calc failed"):
        win.controller.calculate()
    logs = list(tmp_path.glob("braveheart_error_log_*.txt"))
    assert len(logs) == 1
    assert "calc failed" in logs[0].read_text()


def test_calculate_failure_no_log_when_disabled(
    qapp: object, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With Error Logging off, the same failure re-raises but writes nothing."""
    monkeypatch.chdir(tmp_path)
    win = _window()
    win.controller.load(str(_FILE), _FMT)

    def _boom() -> ModuleFlags:
        raise RuntimeError("calc failed")

    win.controller.set_module_flags_provider(_boom)
    with pytest.raises(RuntimeError, match="calc failed"):
        win.controller.calculate()
    assert not list(tmp_path.glob("braveheart_error_log_*.txt"))
