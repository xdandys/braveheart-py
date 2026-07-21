"""H5: Convert / Split dialog flows + keyboard shortcuts (GUI glue).

The controller-level convert/split logic is tested in ``test_convert_split.py``; here
we check the dialog wiring (mocked native dialogs) and the shortcut map.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtGui import QKeySequence

from braveheart.gui.controller import Controller
from braveheart.gui.main_window import MainWindow
from tests.golden import MUSE_DIR


def _window_with_file(tmp_path: Path) -> MainWindow:
    src = tmp_path / "example1.xml"
    shutil.copy(MUSE_DIR / "example1.xml", src)
    win = MainWindow(Controller())
    win.controller.load(str(src), "muse_xml")
    return win


# -- convert ---------------------------------------------------------------------


def test_convert_this_file(qapp: object, tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
    from braveheart.gui.dialogs import convert as conv

    win = _window_with_file(tmp_path)
    out = tmp_path / "converted.txt"
    monkeypatch.setattr(win, "_save_path", lambda *a, **k: str(out))
    monkeypatch.setattr(
        conv.QMessageBox, "information", staticmethod(lambda *a, **k: None)
    )
    conv._convert_this_file(win)
    assert out.exists()


def test_convert_directory(qapp: object, tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
    from braveheart.gui.dialogs import convert as conv

    for i in range(1, 3):
        shutil.copy(MUSE_DIR / f"example{i}.xml", tmp_path / f"example{i}.xml")
    win = _window_with_file(tmp_path)
    monkeypatch.setattr(
        conv.QFileDialog,
        "getExistingDirectory",
        staticmethod(lambda *a, **k: str(tmp_path)),
    )
    seen: list[str] = []
    monkeypatch.setattr(
        conv.QMessageBox,
        "information",
        staticmethod(lambda p, t, msg: seen.append(msg)),
    )
    conv._convert_directory(win)
    assert (tmp_path / "example1.txt").exists()
    assert "2 ECGs converted with 0 errors" in seen[0]


def test_convert_noop_when_unloaded(qapp: object, monkeypatch) -> None:  # noqa: ANN001
    from braveheart.gui.dialogs.convert import run_convert

    win = MainWindow(Controller())
    # No file loaded → run_convert returns before showing any dialog.
    run_convert(win)  # must not raise


# -- split -----------------------------------------------------------------------


def test_split_writes_two_halves(qapp: object, tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
    from braveheart.gui.dialogs import ecg_split as es

    win = _window_with_file(tmp_path)
    n = win.controller.state.ecg_raw.length()
    monkeypatch.setattr(
        es.QInputDialog, "getInt", staticmethod(lambda *a, **k: (n // 2, True))
    )
    seen: list[str] = []
    monkeypatch.setattr(
        es.QMessageBox, "information", staticmethod(lambda p, t, msg: seen.append(msg))
    )
    es.run_split(win)
    assert (tmp_path / "example1_split_1.txt").exists()
    assert (tmp_path / "example1_split_2.txt").exists()
    assert "ECG Split Complete" in seen[0]


def test_split_cancel(qapp: object, tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
    from braveheart.gui.dialogs import ecg_split as es

    win = _window_with_file(tmp_path)
    monkeypatch.setattr(
        es.QInputDialog, "getInt", staticmethod(lambda *a, **k: (0, False))
    )
    es.run_split(win)
    assert not list(tmp_path.glob("*_split_*.txt"))


def test_split_out_of_bounds_warns(qapp: object, tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
    from braveheart.gui.dialogs import ecg_split as es

    win = _window_with_file(tmp_path)
    monkeypatch.setattr(
        es.QInputDialog, "getInt", staticmethod(lambda *a, **k: (1, True))
    )
    warned: list[str] = []
    monkeypatch.setattr(
        es.QMessageBox, "warning", staticmethod(lambda p, t, msg: warned.append(msg))
    )
    es.run_split(win)
    assert warned and "Out Of Bounds" in warned[0]


# -- open ecg file ---------------------------------------------------------------


def test_open_ecg_opens_loaded_path(qapp: object, tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
    import braveheart.gui.main_window as mw

    win = _window_with_file(tmp_path)
    opened: list[str] = []
    monkeypatch.setattr(
        mw.QDesktopServices,
        "openUrl",
        staticmethod(lambda url: opened.append(url.toLocalFile())),
    )
    win._on_open_ecg()
    assert opened == [str(tmp_path / "example1.xml")]


def test_open_ecg_noop_when_unloaded(qapp: object, monkeypatch) -> None:  # noqa: ANN001
    import braveheart.gui.main_window as mw

    win = MainWindow(Controller())
    opened: list[str] = []
    monkeypatch.setattr(
        mw.QDesktopServices,
        "openUrl",
        staticmethod(lambda url: opened.append(url.toLocalFile())),
    )
    win._on_open_ecg()  # no file → no external open
    assert opened == []


def test_file_tools_enable_gating(qapp: object, tmp_path: Path) -> None:
    """Open/Convert/Split gate on load; Sensitivity gates on Calculate."""
    util = MainWindow(Controller()).info_stack.utilities_page
    # Unloaded: everything off.
    assert not util.open_ecg_button.isEnabled()
    assert not util.sensitivity_button.isEnabled()

    win = _window_with_file(tmp_path)
    u = win.info_stack.utilities_page
    # Loaded but not calculated: Open on, Sensitivity still off.
    assert u.open_ecg_button.isEnabled()
    assert not u.sensitivity_button.isEnabled()
    win.controller.calculate()
    assert u.sensitivity_button.isEnabled()


# -- sensitivity -----------------------------------------------------------------


def test_sensitivity_writes_csv(qapp: object, tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
    import braveheart.gui.main_window as mw

    win = _window_with_file(tmp_path)
    win.controller.calculate()
    win.info_stack.utilities_page.inputs["sensitivity_step_txt"].setText("10")  # ms
    out = tmp_path / "example1_sensitivity_analysis.csv"
    monkeypatch.setattr(win, "_save_path", lambda *a, **k: str(out))
    seen: list[str] = []
    monkeypatch.setattr(
        mw.QMessageBox, "information", staticmethod(lambda p, t, msg: seen.append(msg))
    )
    win._on_sensitivity()
    assert out.exists()
    assert "Sensitivity Analysis Complete" in seen[0]
    # header + 3 blocks (11 shift + blank + 8 stat) + 2*2 spacers = 65 rows.
    assert len(out.read_text().rstrip("\n").split("\n")) == 65


def test_sensitivity_noop_when_uncalculated(
    qapp: object, tmp_path: Path, monkeypatch
) -> None:  # noqa: ANN001
    win = _window_with_file(tmp_path)  # loaded, NOT calculated
    called: list[int] = []
    monkeypatch.setattr(win, "_save_path", lambda *a, **k: called.append(1) or "")
    win._on_sensitivity()
    assert called == []  # returns before any dialog


# -- shortcuts -------------------------------------------------------------------


def test_shortcuts_installed(qapp: object) -> None:
    win = MainWindow(Controller())
    keys = {sc.key().toString() for sc in win._shortcuts}
    for expected in (
        "Ctrl+E", "Ctrl+S", "Ctrl+L", "Ctrl+R", "Ctrl+B",
        "Ctrl+Right", "Ctrl+Left", "Ctrl+Down", "Ctrl+Up", "Ctrl+D", "Ctrl+A", "F1",
    ):  # fmt: skip
        assert QKeySequence(expected).toString() in keys


def test_toggle_all_auto(qapp: object) -> None:
    win = MainWindow(Controller())
    win.annotation_panel.all_auto_check.setChecked(True)
    win.removal_panel.auto_outliers_check.setChecked(True)
    win.removal_panel.auto_pvc_check.setChecked(True)

    win._toggle_all_auto()
    assert not win.annotation_panel.all_auto_check.isChecked()
    assert not win.removal_panel.auto_outliers_check.isChecked()
    assert not win.removal_panel.auto_pvc_check.isChecked()

    win._toggle_all_auto()
    assert win.annotation_panel.all_auto_check.isChecked()
    assert win.removal_panel.auto_outliers_check.isChecked()
    assert win.removal_panel.auto_pvc_check.isChecked()


def test_shortcut_fires_calculate(qapp: object, tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
    """Activating the Ctrl+E shortcut invokes Calculate."""
    win = _window_with_file(tmp_path)
    fired = []
    monkeypatch.setattr(win.controller, "calculate", lambda: fired.append(1))
    # Re-install so the shortcut binds the patched method.
    win._install_shortcuts()
    sc = next(s for s in win._shortcuts if s.key() == QKeySequence("Ctrl+E"))
    sc.activated.emit()
    assert fired == [1]


# -- centering -------------------------------------------------------------------


def test_center_on_screen(qapp: object) -> None:
    """Centering keeps the fixed-size window within the screen and does not crash."""
    win = MainWindow(Controller())
    win._center_on_screen()
    screen = win.screen()
    if screen is not None:
        avail = screen.availableGeometry()
        center = win.frameGeometry().center()
        # The window center should sit at the screen's available-area center.
        assert abs(center.x() - avail.center().x()) <= 1
        assert abs(center.y() - avail.center().y()) <= 1
