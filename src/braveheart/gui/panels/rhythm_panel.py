"""Section 2 — "X-, Y-, Z-, Vector Magnitude Leads" (the full-length rhythm strip).

Stage A2 is the static shell: the titled group box, the four stacked lead rows
(each a ``X``/``Y``/``Z``/``VM`` + ``mV`` label beside an empty plot placeholder),
the ``Export`` button, and the ``Samples`` x-axis caption. Nothing is wired — the
real traces (``LeadPanel`` over the filtered signal + magenta R-peak stars) arrive
in Stage B1, which swaps the placeholder frames for a matplotlib canvas.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGridLayout,
    QGroupBox,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from braveheart.gui.panels._widgets import (
    LEAD_LABEL_COL_WIDTH,
    LEAD_SIDE_COL_WIDTH,
    plot_placeholder,
    set_bold,
    tiny,
)
from braveheart.gui.theme import LEAD_LABEL_FONT_PT, SMALL_FONT_PT

if TYPE_CHECKING:
    from braveheart.gui.controller import Controller

#: The four traces stacked top-to-bottom, matching ``display_leads.m``.
LEAD_ROWS = ("X", "Y", "Z", "VM")


def _lead_label(name: str) -> QWidget:
    """The left-hand ``<name>`` over ``mV`` label block for one lead row."""
    block = QWidget()
    layout = QVBoxLayout(block)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    layout.addStretch(1)
    title = QLabel(name)
    title.setAlignment(Qt.AlignmentFlag.AlignHCenter)
    font = title.font()
    font.setBold(True)
    font.setPointSize(LEAD_LABEL_FONT_PT)
    title.setFont(font)
    unit = tiny(QLabel("mV"), SMALL_FONT_PT)
    unit.setAlignment(Qt.AlignmentFlag.AlignHCenter)
    layout.addWidget(title)
    layout.addWidget(unit)
    layout.addStretch(1)
    # Shared with the median panel so the two panels' chart columns line up.
    block.setFixedWidth(LEAD_LABEL_COL_WIDTH)
    return block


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
            grid.addWidget(_lead_label(name), row, 0)
            area = plot_placeholder()
            self.plot_areas.append(area)
            grid.addWidget(area, row, 1)
            grid.setRowStretch(row, 1)

        # Pin the right column to the same width the median panel uses, so both
        # panels' chart columns end at the same x (horizontally aligned traces).
        grid.setColumnMinimumWidth(2, LEAD_SIDE_COL_WIDTH)

        # Export sits to the right of the VM trace, centered on it, as in the
        # MATLAB Section-2 screenshot.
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
