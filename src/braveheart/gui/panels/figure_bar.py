"""Section 7 — "View/Save ECGs & Figures".

Stage A3a is the static shell: the seven figure-launch buttons (each opens a
standalone figure/report window in a later stage) plus the Gridlines dropdown that
sets the grid density on those figures. All inert — the figures land in Phases E/G.

**No per-figure "Save .png" buttons live here** (contrary to some ``PORTING-GUI.md``
prose): MATLAB's PNG-save is a checkbox co-located with each figure's own controls
(e.g. ``save_12lead_checkbox`` in Section 1, the Speed/VCG tabs), built alongside
that figure. The authoritative ``braveheart_gui.fig`` Section-7 panel is exactly
these seven buttons + the ``grid_popup`` dropdown.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import QGridLayout, QGroupBox, QPushButton, QWidget

from braveheart.gui.panels._widgets import make_combo, set_bold

if TYPE_CHECKING:
    from braveheart.gui.controller import Controller

#: grid_popup options (braveheart_gui.fig); default index 0 ("All Grid").
GRID_OPTIONS = ["All Grid", "Maj Grid", "Min Grid", "No Grid"]


class FigureBar(QGroupBox):
    """Section 7: figure-launch buttons + gridlines selector (A3a shell)."""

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


__all__ = ["FigureBar", "GRID_OPTIONS"]
