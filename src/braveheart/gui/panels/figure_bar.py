"""Section 7 — "View/Save ECGs & Figures".

The seven figure-launch buttons (each opens a standalone figure/report window) plus
the Gridlines dropdown that sets grid density on those figures. The figures land in
Phases E/G.

**No per-figure "Save .png" buttons live here:** MATLAB's PNG-save is a checkbox
co-located with each figure's own controls, built alongside that figure. The
Section-7 panel is exactly these seven buttons + the ``grid_popup`` dropdown.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import QGridLayout, QGroupBox, QPushButton, QWidget

from braveheart.gui.panels._widgets import make_combo, set_bold
from braveheart.gui.plots.ecg_paper import (
    EcgPaperCanvas,
    MedianEcgCanvas,
    TwelveLeadCanvas,
    XyzEcgCanvas,
)
from braveheart.gui.plots.mpl_canvas import open_figure_window
from braveheart.gui.plots.normal_ranges import NormalRangesCanvas
from braveheart.gui.plots.polar_svg import PolarSvgCanvas
from braveheart.gui.plots.summary import SummaryCanvas
from braveheart.gui.plots.vcg_loops import VcgLoopsCanvas

if TYPE_CHECKING:
    from braveheart.gui.controller import Controller

#: grid_popup options (braveheart_gui.fig); default index 0 ("All Grid").
GRID_OPTIONS = ["All Grid", "Maj Grid", "Min Grid", "No Grid"]

#: grid_popup index -> (majorgrid, minorgrid), = the MATLAB `switch grid_options`
#: in each view callback (All / Maj / Min / None).
_GRID_FLAGS: dict[int, tuple[bool, bool]] = {
    0: (True, True),
    1: (True, False),
    2: (False, True),
    3: (False, False),
}


class FigureBar(QGroupBox):
    """Section 7: figure-launch buttons + gridlines selector."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        # "&&" is the Qt mnemonic escape -> renders a single "&". Plural "ECGs"
        # matches the MATLAB uipanel7 title string.
        super().__init__("View/Save ECGs && Figures", parent)
        set_bold(self)
        self.controller = controller

        grid = QGridLayout(self)
        grid.setContentsMargins(3, 2, 3, 2)
        grid.setHorizontalSpacing(2)
        grid.setVerticalSpacing(3)

        # 3x3 button grid (matching the .fig placement), gridlines dropdown in the
        # bottom-right cell where MATLAB puts grid_popup.
        self.view_12lead_button = QPushButton("12L ECG")
        self.view_vcgloops_button = QPushButton("VCG Loops")
        self.normal_range_button = QPushButton("Normal Vals.")
        self.view_xyz_button = QPushButton("X,Y,Z VCG")
        self.view_median_button = QPushButton("Med. Beats")
        self.polar_button = QPushButton("Polar SVG")
        self.summary_button = set_bold(QPushButton("Summary"))

        grid.addWidget(self.view_12lead_button, 0, 0)
        grid.addWidget(self.view_vcgloops_button, 0, 1)
        grid.addWidget(self.normal_range_button, 0, 2)
        grid.addWidget(self.view_xyz_button, 1, 0)
        grid.addWidget(self.view_median_button, 1, 1)
        grid.addWidget(self.polar_button, 1, 2)
        grid.addWidget(self.summary_button, 2, 0)

        self.grid_combo = make_combo(GRID_OPTIONS)
        grid.addWidget(self.grid_combo, 2, 2)

        for c in range(3):
            grid.setColumnStretch(c, 1)

        # Section-7 viewers. Each opens a figure in its own window; the windows are
        # retained here (Qt drops a widget with no reference). The ECG-paper trio (G1)
        # goes through the grid-flag `_open`; Summary (G2), Normal Values / Polar SVG
        # (G3), and VCG Loops (G5) follow the report-style launch path below.
        self._figure_windows: list[QWidget] = []
        self.view_12lead_button.clicked.connect(lambda: self._open(TwelveLeadCanvas))
        self.view_xyz_button.clicked.connect(lambda: self._open(XyzEcgCanvas))
        self.view_median_button.clicked.connect(lambda: self._open(MedianEcgCanvas))
        # Summary (G2) is a plain MplCanvas report — no grid flags, so it goes through
        # its own launch path rather than the grid-flag `_open`.
        self.summary_button.clicked.connect(
            lambda: self._retain(open_figure_window(SummaryCanvas(self.controller)))
        )
        # Normal Values (G3) + Polar SVG (G3): report-style canvases, no grid flags, so
        # they follow the Summary launch path. Both gated on Calculate (need GEH).
        self.normal_range_button.clicked.connect(
            lambda: self._retain(
                open_figure_window(NormalRangesCanvas(self.controller))
            )
        )
        self.polar_button.clicked.connect(
            lambda: self._retain(open_figure_window(PolarSvgCanvas(self.controller)))
        )
        # VCG Loops (G5): 2×3 median-loop report, same report-style launch path. Gated
        # on Calculate (needs median_vcg / medianbeat).
        self.view_vcgloops_button.clicked.connect(
            lambda: self._retain(open_figure_window(VcgLoopsCanvas(self.controller)))
        )

        # State gate (PORTING-GUI.md §5): 12L/XYZ need a loaded signal, Med. Beats a
        # Calculate. Both file_loaded and state_changed can flip those, so watch each.
        controller.state_changed.connect(self._update_enabled)
        controller.file_loaded.connect(self._update_enabled)
        self._update_enabled()

    def _open(self, canvas_cls: type[EcgPaperCanvas]) -> None:
        """Launch one Section-7 viewer, snapshotting the current Gridlines setting.

        MATLAB reads ``grid_popup`` inside the launch callback, so changing the dropdown
        afterwards does not touch an already-open window — the flags are captured here.
        """
        major, minor = _GRID_FLAGS[self.grid_combo.currentIndex()]
        self._retain(open_figure_window(canvas_cls(self.controller, major, minor)))

    def _retain(self, window: QWidget) -> None:
        """Keep a launched figure window alive and drop it once the user closes it
        (Qt garbage-collects a widget with no reference)."""
        self._figure_windows.append(window)
        window.destroyed.connect(lambda: self._forget(window))

    def _forget(self, window: QWidget) -> None:
        if window in self._figure_windows:
            self._figure_windows.remove(window)

    def _update_enabled(self) -> None:
        state = self.controller.state
        self.view_12lead_button.setEnabled(state.is_loaded)
        self.view_xyz_button.setEnabled(state.is_loaded)
        self.view_median_button.setEnabled(state.is_calculated)
        self.summary_button.setEnabled(state.is_calculated)
        self.normal_range_button.setEnabled(state.is_calculated)
        self.polar_button.setEnabled(state.is_calculated)
        self.view_vcgloops_button.setEnabled(state.is_calculated)


__all__ = ["FigureBar", "GRID_OPTIONS"]
