"""ECG-Splitter flow (H5) — ``launch_ecgsplit_button_Callback`` (``braveheart_gui.m``).

Prompts for a single cut sample and splits the loaded ECG into two unformatted
``.txt`` halves next to the source (``<stem>_split_1.txt`` / ``_split_2.txt``). An
out-of-bounds cut shows "Cut Point Out Of Bounds"; success reports the output folder.

Exposed as ``run_split(window)`` so :class:`MainWindow` wires it in one line; the
controller does the split + write (the only library caller).
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtWidgets import QInputDialog, QMessageBox

if TYPE_CHECKING:
    from braveheart.gui.main_window import MainWindow


def run_split(window: MainWindow) -> None:
    """Drive the ECG-Splitter flow from ``window`` (no-op if nothing is loaded)."""
    state = window.controller.state
    if not state.is_loaded or state.ecg_raw is None:
        return

    length = state.ecg_raw.length()
    cutpt, ok = QInputDialog.getInt(
        window,
        "Cut Sample",
        "Enter Sample Where ECG Will Be Cut:",
        value=length // 2,
        minValue=1,
        maxValue=length,
    )
    if not ok:  # user cancelled
        return

    result = window.controller.split_current_file(cutpt)
    if result is None:
        QMessageBox.warning(window, "ECG Splitter", "Cut Point Out Of Bounds")
        return
    out_dir = Path(result[0]).parent
    QMessageBox.information(
        window, "ECG Splitter", f"ECG Split Complete!\nOutput Directory: {out_dir}"
    )


__all__ = ["run_split"]
