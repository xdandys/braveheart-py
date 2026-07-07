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
    LEAD_LABEL_COL_WIDTH,
    LEAD_SIDE_COL_WIDTH,
    css_rgb,
    plot_placeholder,
    set_bold,
    tiny,
)
from braveheart.gui.theme import LEAD_LABEL_FONT_PT, SMALL_FONT_PT, Theme, palette_for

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
    font.setPointSize(LEAD_LABEL_FONT_PT)
    title.setFont(font)
    unit = tiny(QLabel("mV"), SMALL_FONT_PT)
    unit.setAlignment(Qt.AlignmentFlag.AlignHCenter)
    layout.addWidget(title)
    layout.addWidget(unit)

    xcorr_value: QLabel | None = None
    if show_xcorr:
        caption = tiny(QLabel("X-Corr:"))
        caption.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        xcorr_value = tiny(QLabel("0.000"))
        xcorr_value.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(caption)
        layout.addWidget(xcorr_value)
    layout.addStretch(1)
    # Shared with the rhythm panel so the two panels' chart columns line up.
    block.setFixedWidth(LEAD_LABEL_COL_WIDTH)
    return block, xcorr_value


def _quality_cell(caption: str) -> tuple[QWidget, QLabel]:
    """A green ``NaN`` panel with a caption below (``Prob (%)`` / ``Counts``).

    Kept compact (tiny caption, snug value box, zero inter-line spacing): the
    Quality button plus these two stacked cells form the VM row's quality block,
    and that block sets the whole app's minimum lead-row height (see
    :data:`~braveheart.gui.panels._widgets.LEAD_PLOT_MIN_HEIGHT`), hence the
    minimum window height. Trimming the cells keeps the window from overshooting.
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
            block, xcorr = _lead_label(name, show_xcorr=name != "VM")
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

        # VM row: the Quality button and the two green quality panels, stacked and
        # TOP-packed (the stretch sits *below* them) so they stay anchored just
        # under the top of the VM chart as the window grows, with the slack opening
        # up beneath them. The whole block lives in the VM chart row alone — it fits
        # because LEAD_PLOT_MIN_HEIGHT is sized to hold it (see _widgets). Keeping it
        # out of the bottom row is what lets the median charts stay the *same* height
        # as the rhythm charts (no extra bottom chrome stealing from the chart rows)
        # and lets the Export bar sit right at the VM chart's bottom edge.
        self.quality_button = set_bold(QPushButton("Quality"))
        prob_cell, self.prob_value = _quality_cell("Prob (%)")
        counts_cell, self.counts_value = _quality_cell("Counts")
        vm_right = QWidget()
        vm_layout = QVBoxLayout(vm_right)
        vm_layout.setContentsMargins(0, 0, 0, 0)
        # Tight inter-item spacing: this block's height sets LEAD_PLOT_MIN_HEIGHT
        # (and thus the whole window's minimum height), so its whitespace is a
        # height lever — trimmed here to keep the window within the MATLAB original's
        # envelope without shrinking any text.
        vm_layout.setSpacing(2)
        vm_layout.addWidget(self.quality_button)
        vm_layout.addWidget(prob_cell)
        vm_layout.addWidget(counts_cell)
        vm_layout.addStretch(1)
        grid.addWidget(vm_right, 3, 2)

        # Bottom bar (thin — no quality overflow to hold): Export at the far left,
        # sitting directly under the VM chart's bottom edge, and the Samples caption
        # centered under the VM chart, both pinned to the top of the row so there is
        # no wasted gap between the trace and them (as in the rhythm panel).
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
        # Pin the right column to the same width the rhythm panel uses, so both
        # panels' chart columns end at the same x (horizontally aligned traces).
        grid.setColumnMinimumWidth(2, LEAD_SIDE_COL_WIDTH)


__all__ = ["MedianPanel"]
