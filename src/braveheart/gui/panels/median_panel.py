"""Section 4 — "Median Beats" (the per-lead median waveforms + quality readouts).

Stage A2 is the static shell: four stacked lead rows (``X``/``Y``/``Z`` carry an
``X-Corr: 0.000`` readout under the ``mV`` label; ``VM`` does not), the per-lead
``X Stats`` / ``Y Stats`` / ``Z Stats`` and ``Quality`` buttons, the green
``Prob (%)`` / ``Counts`` panels showing ``NaN``, and the ``Export`` button. All
inert — the real median traces + numbers land in Stage D1 (``display_medianbeats.m``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from braveheart.gui.panels._widgets import css_rgb, plot_placeholder
from braveheart.gui.theme import Theme, palette_for

if TYPE_CHECKING:
    from braveheart.gui.controller import Controller

LEAD_ROWS = ("X", "Y", "Z", "VM")

# The quality panels are green in MATLAB regardless of theme (update_gui_quality.m),
# so this signifier is theme-invariant; take it from the (identical) light palette.
_QUALITY_GREEN = css_rgb(palette_for(Theme.LIGHT).quality_good)


def _lead_label(name: str, *, show_xcorr: bool) -> tuple[QWidget, QLabel | None]:
    """Left ``<name>`` / ``mV`` (+ optional ``X-Corr: 0.000``) block for a row."""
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

    xcorr_value: QLabel | None = None
    if show_xcorr:
        caption = QLabel("X-Corr:")
        caption.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        xcorr_value = QLabel("0.000")
        xcorr_value.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(caption)
        layout.addWidget(xcorr_value)
    layout.addStretch(1)
    block.setFixedWidth(48)
    return block, xcorr_value


def _quality_cell(caption: str) -> tuple[QWidget, QLabel]:
    """A green ``NaN`` panel with a caption below (``Prob (%)`` / ``Counts``)."""
    cell = QWidget()
    layout = QVBoxLayout(cell)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(1)
    value = QLabel("NaN")
    value.setAlignment(Qt.AlignmentFlag.AlignCenter)
    value.setStyleSheet(f"background-color: {_QUALITY_GREEN}; color: black;")
    value.setMinimumHeight(20)
    label = QLabel(caption)
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    layout.addWidget(value)
    layout.addWidget(label)
    return cell, value


class MedianPanel(QGroupBox):
    """Section 4: the empty median-beats area (A2 shell)."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__("Median Beats", parent)
        self.controller = controller

        self.plot_areas: list[QWidget] = []
        self.xcorr_values: dict[str, QLabel] = {}

        grid = QGridLayout(self)
        grid.setContentsMargins(6, 4, 6, 4)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(6)

        for row, name in enumerate(LEAD_ROWS):
            block, xcorr = _lead_label(name, show_xcorr=name != "VM")
            if xcorr is not None:
                self.xcorr_values[name] = xcorr
            grid.addWidget(block, row, 0)
            area = plot_placeholder()
            self.plot_areas.append(area)
            grid.addWidget(area, row, 1)
            grid.setRowStretch(row, 1)

        # Right column: one Stats button per XYZ row; the VM row carries the
        # Quality button plus the two green NaN quality panels beneath it.
        self.x_stats_button = QPushButton("X Stats")
        self.y_stats_button = QPushButton("Y Stats")
        self.z_stats_button = QPushButton("Z Stats")
        grid.addWidget(self.x_stats_button, 0, 2, Qt.AlignmentFlag.AlignTop)
        grid.addWidget(self.y_stats_button, 1, 2, Qt.AlignmentFlag.AlignTop)
        grid.addWidget(self.z_stats_button, 2, 2, Qt.AlignmentFlag.AlignTop)

        self.quality_button = QPushButton("Quality")
        prob_cell, self.prob_value = _quality_cell("Prob (%)")
        counts_cell, self.counts_value = _quality_cell("Counts")
        vm_right = QWidget()
        vm_layout = QVBoxLayout(vm_right)
        vm_layout.setContentsMargins(0, 0, 0, 0)
        vm_layout.setSpacing(4)
        vm_layout.addWidget(self.quality_button)
        vm_layout.addStretch(1)
        vm_layout.addWidget(prob_cell)
        vm_layout.addWidget(counts_cell)
        grid.addWidget(vm_right, 3, 2)

        # Bottom row: Export (left) and the centered Samples caption.
        self.export_button = QPushButton("Export")
        bottom = QHBoxLayout()
        bottom.addWidget(self.export_button)
        bottom.addStretch(1)
        samples = QLabel("Samples")
        bottom.addWidget(samples)
        bottom.addStretch(2)
        grid.addLayout(bottom, len(LEAD_ROWS), 0, 1, 3)

        grid.setColumnStretch(1, 1)


__all__ = ["MedianPanel"]
