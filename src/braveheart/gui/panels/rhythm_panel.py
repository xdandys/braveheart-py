"""Section 2 — "X-, Y-, Z-, Vector Magnitude Leads" (the full-length rhythm strip).

The titled group box, four stacked lead-name/``mV`` labels beside the real
:class:`~braveheart.gui.plots.lead_panel.LeadPanel` canvas (traces + magenta R-peak
stars), the ``Export`` button, and the ``Samples`` x-axis caption. The canvas spans
all four label rows; its four axes register with the four equal-stretch labels.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGridLayout,
    QGroupBox,
    QLabel,
    QPushButton,
    QWidget,
)

from braveheart.gui.panels._widgets import (
    LEAD_ROWS,
    LEAD_SIDE_COL_WIDTH,
    lead_label,
    set_bold,
)
from braveheart.gui.plots import LeadPanel

if TYPE_CHECKING:
    from braveheart.gui.controller import Controller


class RhythmPanel(QGroupBox):
    """Section 2: the full-length rhythm strip."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__("X-, Y-, Z-, Vector Magnitude Leads", parent)
        self.controller = controller

        grid = QGridLayout(self)
        grid.setContentsMargins(3, 2, 4, 2)
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(4)

        for row, name in enumerate(LEAD_ROWS):
            block, _ = lead_label(name)
            grid.addWidget(block, row, 0)
            grid.setRowStretch(row, 1)

        # One canvas spanning the four label rows; its axes line up with the labels.
        self.lead_panel = LeadPanel(controller)
        grid.addWidget(self.lead_panel, 0, 1, len(LEAD_ROWS), 1)

        # Match the median panel's right-column width so both chart columns align.
        grid.setColumnMinimumWidth(2, LEAD_SIDE_COL_WIDTH)

        # Export to the right of the VM trace, centered on it (Section-2 reference).
        self.export_button = set_bold(QPushButton("Export"))
        grid.addWidget(
            self.export_button,
            len(LEAD_ROWS) - 1,
            2,
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignHCenter,
        )

        samples = QLabel("Samples")
        samples.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        grid.addWidget(samples, len(LEAD_ROWS), 1)

        grid.setColumnStretch(1, 1)

    def retheme(self) -> None:
        """Recolor the embedded canvas for the active theme (called by MainWindow)."""
        self.lead_panel.retheme()


__all__ = ["RhythmPanel"]
