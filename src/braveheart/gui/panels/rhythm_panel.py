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

from braveheart.gui.panels._widgets import plot_placeholder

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
    title.setFont(font)
    unit = QLabel("mV")
    unit.setAlignment(Qt.AlignmentFlag.AlignHCenter)
    layout.addWidget(title)
    layout.addWidget(unit)
    layout.addStretch(1)
    block.setFixedWidth(34)
    return block


class RhythmPanel(QGroupBox):
    """Section 2: the empty rhythm-strip area (A2 shell)."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__("X-, Y-, Z-, Vector Magnitude Leads", parent)
        self.controller = controller

        #: The four swappable plot regions, filled with a real canvas in B1.
        self.plot_areas: list[QWidget] = []

        grid = QGridLayout(self)
        grid.setContentsMargins(6, 4, 6, 4)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(6)

        for row, name in enumerate(LEAD_ROWS):
            grid.addWidget(_lead_label(name), row, 0)
            area = plot_placeholder()
            self.plot_areas.append(area)
            grid.addWidget(area, row, 1)
            grid.setRowStretch(row, 1)

        # Export sits to the right of the traces (centered vertically), as in the
        # MATLAB Section-2 screenshot.
        self.export_button = QPushButton("Export")
        grid.addWidget(
            self.export_button,
            0,
            2,
            len(LEAD_ROWS),
            1,
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignHCenter,
        )

        samples = QLabel("Samples")
        samples.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        grid.addWidget(samples, len(LEAD_ROWS), 1)

        grid.setColumnStretch(1, 1)


__all__ = ["RhythmPanel"]
