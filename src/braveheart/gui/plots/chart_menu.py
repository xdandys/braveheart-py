"""The right-click menu every chart carries (``PORTING-GUI.md`` §3).

MATLAB hangs an explicit *Save* button (and sometimes a *Pop Out* button) off individual
figures. The port drops all of them for one uniform contract: **right-click any chart →
Save as .png / Pop Out**, plus native mouse pan/zoom/rotate. That is also why the VCG
page has no Save button — the menu replaces it.

Mixed into a chart widget, which supplies the two backend-specific halves
(:meth:`export_image`, :meth:`pop_out`) and a default filename. E1 brings the GL half;
**G1 mixes this into ``MplCanvas``** so the 2D canvases join the same contract.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtWidgets import QFileDialog, QMenu, QMessageBox

from braveheart.gui.plots.save_png import save_qimage_png

if TYPE_CHECKING:
    from PySide6.QtGui import QContextMenuEvent, QImage
    from PySide6.QtWidgets import QWidget

    # Only the type checker treats the mixin as a QWidget — inheriting one for real
    # would make every chart multiply-inherit two Qt types, which Shiboken rejects.
    _Base = QWidget
else:
    _Base = object


class ChartMenuMixin(_Base):
    """Adds *Save as .png* / *Pop Out* to a chart widget's right-click menu."""

    # -- the backend-specific halves (subclasses override) ----------------------------

    def export_name(self) -> str:
        """Default filename stem for the saved PNG (no extension)."""
        return "figure"

    def export_image(self) -> QImage | None:
        """Render the chart for export, or None when it cannot be rendered."""
        return None

    def pop_out(self) -> None:
        """Reopen this chart in its own resizable window."""

    def _extra_menu_actions(self, menu: QMenu) -> None:
        """Add chart-specific items to the right-click menu (subclasses override).

        The default is a no-op, so every chart keeps the bare Save/Pop-Out contract.
        A subclass with a display toggle (e.g. the Lead Morphology figure's *Fixed Y
        Axes*) appends its own actions here — called after Save/Pop-Out, below a
        separator.
        """

    # -- the menu ---------------------------------------------------------------------

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:  # noqa: N802 (Qt API)
        menu = QMenu(self)
        menu.addAction("Save as Hi-Res 600 DPI .png…", self._save_png)
        menu.addAction("Pop Out", self.pop_out)
        before = len(menu.actions())
        self._extra_menu_actions(menu)
        if len(menu.actions()) > before:  # a subclass added items → separate them
            menu.insertSeparator(menu.actions()[before])
        menu.exec(event.globalPos())

    def _save_png(self) -> None:
        image = self.export_image()
        if image is None:
            QMessageBox.warning(
                self,
                "Save as .png",
                "This chart cannot be rendered for export (no OpenGL available).",
            )
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save as .png",
            str(Path.cwd() / f"{self.export_name()}.png"),
            "PNG image (*.png)",
        )
        if path and not save_qimage_png(image, path):
            QMessageBox.warning(
                self,
                "Save as .png",
                f"Could not write {path}.",
            )


__all__ = ["ChartMenuMixin"]
