"""Section 4 — "Median Beats" (the per-lead median waveforms + quality readouts).

Four stacked lead rows (``X``/``Y``/``Z`` carry an ``X-Corr`` readout under the ``mV``
label; ``VM`` does not) beside the real
:class:`~braveheart.gui.plots.median_beats.MedianBeats` canvas, the per-lead
``X Stats`` / ``Y Stats`` / ``Z Stats`` and ``Quality`` buttons, the ``Prob (%)`` /
``Counts`` panels (green/red per quality), and the ``Export`` button. D1 fills the
traces (``display_medianbeats.m``) and the readouts (``update_gui_values.m`` X-Corr +
``update_gui_quality.m`` Prob/Counts).
"""

from __future__ import annotations

import math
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
    set_bold,
    tiny,
)
from braveheart.gui.plots import MedianBeats
from braveheart.gui.plots.mpl_canvas import open_figure_window
from braveheart.gui.plots.quality_dashboard import QualityCanvas
from braveheart.gui.plots.xyz_stats import XyzStatsCanvas
from braveheart.gui.theme import Theme, palette_for
from braveheart.metrics import Qualparams

if TYPE_CHECKING:
    from braveheart.gui.controller import Controller

# The quality panels are green/red in MATLAB regardless of theme (update_gui_quality.m),
# so these signifiers are theme-invariant; take them from the (identical) light palette.
_QUALITY_GREEN = css_rgb(palette_for(Theme.LIGHT).quality_good)
_QUALITY_RED = css_rgb(palette_for(Theme.LIGHT).quality_bad)
#: Good-quality probability cut-offs (``Qualparams().prob``); prob outside → red panel.
_PROB_CUTOFFS = Qualparams().prob


def _set_quality_color(value: QLabel, *, ok: bool) -> None:
    """Paint a quality-panel value green (in range) or red (out of range / NaN)."""
    bg = _QUALITY_GREEN if ok else _QUALITY_RED
    value.setStyleSheet(f"background-color: {bg}; color: black;")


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
    """Section 4: the empty median-beats area."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__("Median Beats", parent)
        self.controller = controller

        self.xcorr_values: dict[str, QLabel] = {}

        grid = QGridLayout(self)
        grid.setContentsMargins(3, 2, 4, 2)
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(4)

        for row, name in enumerate(LEAD_ROWS):
            block, xcorr = lead_label(name, show_xcorr=name != "VM")
            if xcorr is not None:
                self.xcorr_values[name] = xcorr
            grid.addWidget(block, row, 0)
            grid.setRowStretch(row, 1)

        # One canvas spanning the four label rows; its axes line up with the labels
        # (same layout as RhythmPanel). Replaces the four inert plot placeholders.
        self.median_canvas = MedianBeats(controller)
        grid.addWidget(self.median_canvas, 0, 1, len(LEAD_ROWS), 1)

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

        # Fill the X-Corr + Prob/Counts readouts whenever a Calculate lands (the canvas
        # subscribes to state_changed itself). Guarded so a pre-Calculate Load is inert.
        controller.state_changed.connect(self._refresh_readouts)

        # Quality diagnostic popup (H1): the Quality button opens the 15-cell dashboard,
        # gated on Calculate (it reads the Quality object). The launched window is
        # retained so Qt does not garbage-collect it. (X/Y/Z Stats open non-H1 figures.)
        self._figure_windows: list[QWidget] = []
        self.quality_button.clicked.connect(self._open_quality)
        self.x_stats_button.clicked.connect(lambda: self._open_xyz_stats("X"))
        self.y_stats_button.clicked.connect(lambda: self._open_xyz_stats("Y"))
        self.z_stats_button.clicked.connect(lambda: self._open_xyz_stats("Z"))
        controller.state_changed.connect(self._update_diag_enabled)
        controller.file_loaded.connect(self._update_diag_enabled)
        self._update_diag_enabled()

    def _open_quality(self) -> None:
        self._retain(open_figure_window(QualityCanvas(self.controller)))

    def _open_xyz_stats(self, lead: str) -> None:
        """Open the per-beat SVG/SAI/duration figure for one VCG lead."""
        self._retain(open_figure_window(XyzStatsCanvas(self.controller, lead)))

    def _retain(self, window: QWidget) -> None:
        """Keep a launched window alive; drop it once the user closes it."""
        self._figure_windows.append(window)
        window.destroyed.connect(lambda: self._forget(window))

    def _forget(self, window: QWidget) -> None:
        if window in self._figure_windows:
            self._figure_windows.remove(window)

    def _update_diag_enabled(self) -> None:
        calc = self.controller.state.is_calculated
        self.quality_button.setEnabled(calc)
        self.x_stats_button.setEnabled(calc)
        self.y_stats_button.setEnabled(calc)
        self.z_stats_button.setEnabled(calc)

    def _refresh_readouts(self) -> None:
        """Sync X-Corr / Prob (%) / Counts to the current state.

        After Calculate: X-Corr = ``update_gui_values.m`` (correlation X/Y/Z, 3 dp — the
        library already rounds to 3, and MATLAB drops the trailing zero);
        Prob/Counts = ``update_gui_quality.m`` (green when in range / zero flags, red
        otherwise). When results clear (Load/Reload = ``clear_GEH_calculations``) each
        readout resets to its inert placeholder (X-Corr ``0.000``, Prob/Counts green
        ``NaN``).
        """
        state = self.controller.state
        corr = state.correlation_test
        for name in ("X", "Y", "Z"):
            label = self.xcorr_values.get(name)
            if label is None:
                continue
            if corr is None:
                label.setText("0.000")
            else:
                value = getattr(corr, name.lower())
                label.setText("NaN" if math.isnan(value) else f"{value:.3f}")

        quality = state.quality
        if quality is None:
            self.prob_value.setText("NaN")
            self.counts_value.setText("NaN")
            _set_quality_color(self.prob_value, ok=True)
            _set_quality_color(self.counts_value, ok=True)
            return
        prob = quality.prob_value
        prob_ok = (not math.isnan(prob)) and (
            _PROB_CUTOFFS[0] <= prob <= _PROB_CUTOFFS[1]
        )
        self.prob_value.setText("NaN" if math.isnan(prob) else f"{100 * prob:.1f}")
        _set_quality_color(self.prob_value, ok=prob_ok)

        count = quality.counter()
        self.counts_value.setText(str(int(count)))
        _set_quality_color(self.counts_value, ok=count == 0)

    def retheme(self) -> None:
        """Recolor the embedded canvas for the active theme (called by MainWindow).

        The Prob/Counts panels are theme-invariant (green/red hardcoded in MATLAB), so
        only the trace canvas needs recoloring here.
        """
        self.median_canvas.retheme()


__all__ = ["MedianPanel"]
