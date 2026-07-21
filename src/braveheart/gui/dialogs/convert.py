"""Convert-ECG flow (H5) — ``convert_format_button_Callback`` (``braveheart_gui.m``).

MATLAB first asks *This File* vs *Directory of Files* (a ``questdlg``), then writes
unformatted ``.txt`` — the only output format the tool supports. The port keeps that
two-branch flow; the single-file branch uses a native Save dialog (safer than
MATLAB's silent overwrite, consistent with the H2 export dialogs), and the directory
branch converts every matching file in a chosen folder behind a wait cursor.

Exposed as ``run_convert(window)`` so :class:`MainWindow` wires it in one line; it
reaches the controller (the only library caller) and the window's file-format /
save-path helpers through the passed window.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

if TYPE_CHECKING:
    from braveheart.gui.main_window import MainWindow


def run_convert(window: MainWindow) -> None:
    """Drive the Convert-ECG flow from ``window`` (no-op if nothing is loaded)."""
    if not window.controller.state.is_loaded:
        return

    box = QMessageBox(window)
    box.setWindowTitle("Convert ECG Format")
    box.setText("Convert ECG Format:")
    this_file = box.addButton("This File", QMessageBox.ButtonRole.AcceptRole)
    directory = box.addButton("Directory of Files", QMessageBox.ButtonRole.AcceptRole)
    box.addButton(QMessageBox.StandardButton.Cancel)
    box.exec()
    clicked = box.clickedButton()

    if clicked is this_file:
        _convert_this_file(window)
    elif clicked is directory:
        _convert_directory(window)


def _convert_this_file(window: MainWindow) -> None:
    path = window._save_path(
        "Convert ECG", f"{window._input_stem()}.txt", "Unformatted text (*.txt)"
    )
    if not path:
        return
    out = window.controller.convert_current_file(Path(path))
    if out is not None:
        QMessageBox.information(window, "Convert ECG", f"Saved:\n{out}")


def _convert_directory(window: MainWindow) -> None:
    folder = QFileDialog.getExistingDirectory(window, "Select Folder to Convert")
    if not folder:
        return
    fmt = window.load_panel._current_fmt_key()
    QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        converted, errors = window.controller.convert_folder(folder, fmt)
    finally:
        QGuiApplication.restoreOverrideCursor()
        QApplication.processEvents()
    QMessageBox.information(
        window,
        "Convert ECG",
        f"{converted} ECGs converted with {errors} errors.",
    )


__all__ = ["run_convert"]
