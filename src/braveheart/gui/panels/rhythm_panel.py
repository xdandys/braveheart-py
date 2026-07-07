"""Section 2 — "X-, Y-, Z-, Vector Magnitude Leads" (the full-length rhythm strip).

Stage A2 is the static shell: the titled group box, four stacked lead rows (a
lead-name/``mV`` label beside an empty plot placeholder), the ``Export`` button,
and the ``Samples`` x-axis caption. The real traces (``LeadPanel`` + magenta
R-peak stars) arrive in Stage B1, which swaps the placeholder frames for a canvas.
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
    plot_placeholder,
    set_bold,
)

if TYPE_CHECKING:
    from braveheart.gui.controller import Controller


class RhythmPanel(QGroupBox):
    """Section 2: the empty rhythm-strip area (A2 shell)."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__("X-, Y-, Z-, Vector Magnitude Leads", parent)
        self.controller = controller

        #: The four swappable plot regions, filled with a real canvas in B1.
        self.plot_areas: list[QWidget] = []

        grid = QGridLayout(self)
        grid.setContentsMargins(6, 2, 6, 2)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(4)

        for row, name in enumerate(LEAD_ROWS):
            block, _ = lead_label(name)
            grid.addWidget(block, row, 0)
            area = plot_placeholder()
            self.plot_areas.append(area)
            grid.addWidget(area, row, 1)
            grid.setRowStretch(row, 1)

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


__all__ = ["RhythmPanel"]
