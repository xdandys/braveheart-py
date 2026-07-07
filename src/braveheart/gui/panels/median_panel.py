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
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from braveheart.gui.panels._widgets import (
    LEAD_ROWS,
    LEAD_SIDE_COL_WIDTH,
    css_rgb,
    lead_label,
    plot_placeholder,
    set_bold,
    tiny,
)
from braveheart.gui.theme import Theme, palette_for

if TYPE_CHECKING:
    from braveheart.gui.controller import Controller

# The quality panels are green in MATLAB regardless of theme (update_gui_quality.m),
# so this signifier is theme-invariant; take it from the (identical) light palette.
_QUALITY_GREEN = css_rgb(palette_for(Theme.LIGHT).quality_good)


def _quality_cell(caption: str) -> tuple[QWidget, QLabel]:
    """A green ``NaN`` panel with a caption below (``Prob (%)`` / ``Counts``).

    Kept compact: these two cells plus the Quality button form the VM row's quality
    block, which sets LEAD_PLOT_MIN_HEIGHT (hence the window's minimum height).
    """
    cell = QWidget()
    layout = QVBoxLayout(cell)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    value = QLabel("NaN")
    value.setAlignment(Qt.AlignmentFlag.AlignCenter)
    value.setStyleSheet(f"background-color: {_QUALITY_GREEN}; color: black;")
    value.setMinimumHeight(18)
    label = tiny(QLabel(caption))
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
        grid.setContentsMargins(6, 2, 6, 2)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(4)

        for row, name in enumerate(LEAD_ROWS):
            block, xcorr = lead_label(name, show_xcorr=name != "VM")
            if xcorr is not None:
                self.xcorr_values[name] = xcorr
            grid.addWidget(block, row, 0)
            area = plot_placeholder()
            self.plot_areas.append(area)
            grid.addWidget(area, row, 1)
            grid.setRowStretch(row, 1)

        # Right column: one Stats button per XYZ row, centered on its chart.
        self.x_stats_button = QPushButton("X Stats")
        self.y_stats_button = QPushButton("Y Stats")
        self.z_stats_button = QPushButton("Z Stats")
        grid.addWidget(self.x_stats_button, 0, 2, Qt.AlignmentFlag.AlignVCenter)
        grid.addWidget(self.y_stats_button, 1, 2, Qt.AlignmentFlag.AlignVCenter)
        grid.addWidget(self.z_stats_button, 2, 2, Qt.AlignmentFlag.AlignVCenter)

        # VM row: Quality button + the two green quality panels, top-packed so they
        # stay anchored under the VM chart's top edge as the window grows. The whole
        # block fits within the VM chart row (LEAD_PLOT_MIN_HEIGHT is sized for it),
        # which keeps the median charts the same height as the rhythm charts. Its
        # spacing is tight because this block's height sets the window minimum.
        self.quality_button = set_bold(QPushButton("Quality"))
        prob_cell, self.prob_value = _quality_cell("Prob (%)")
        counts_cell, self.counts_value = _quality_cell("Counts")
        vm_right = QWidget()
        vm_layout = QVBoxLayout(vm_right)
        vm_layout.setContentsMargins(0, 0, 0, 0)
        vm_layout.setSpacing(2)
        vm_layout.addWidget(self.quality_button)
        vm_layout.addWidget(prob_cell)
        vm_layout.addWidget(counts_cell)
        vm_layout.addStretch(1)
        grid.addWidget(vm_right, 3, 2)

        # Bottom bar: Export under the VM chart's left edge, Samples centered under
        # the VM chart, both top-pinned so there is no gap below the trace.
        self.export_button = QPushButton("Export")
        grid.addWidget(
            self.export_button,
            len(LEAD_ROWS),
            0,
            1,
            2,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
        )
        samples = QLabel("Samples")
        samples.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        grid.addWidget(
            samples,
            len(LEAD_ROWS),
            1,
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
        )

        grid.setColumnStretch(1, 1)
        # Match the rhythm panel's right-column width so both chart columns align.
        grid.setColumnMinimumWidth(2, LEAD_SIDE_COL_WIDTH)


__all__ = ["MedianPanel"]
