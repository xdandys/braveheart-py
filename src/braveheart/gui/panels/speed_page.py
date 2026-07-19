"""Section 6.5 — the **VCG Speed** page (``tab3`` of the center stack).

The dual-axis speed graph (:class:`SpeedGraph`), the Blanking-Periods edits, the
three loop-speed readout boxes (QRS / T / QRST, each Max + @ Time + Median), and the
Display Graph/Options controls (Graph, dV/dt, Legend). The graph auto-draws on
Calculate; the Graph/Refresh buttons and the blanking edits re-derive it with the
current blanking (`Controller.speed_trace`), and dV/dt / Legend toggle its overlays.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QCheckBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from braveheart.gui.panels._readout_page import ReadoutPage
from braveheart.gui.panels._widgets import (
    numeric_edit,
    set_bold,
    tiny,
    tiny_title,
)
from braveheart.gui.plots import SpeedGraph

if TYPE_CHECKING:
    from braveheart.gui.controller import Controller

#: The three loop-speed readout boxes (braveheart_gui.fig uipanel71/72/66). Each row is
#: ``(title, max_caption, median_caption, tags, color_field)`` where ``tags`` is
#: ``(max, time, median)`` — handles a later phase (E3) fills into ``self.readouts``.
#: ``color_field`` is the whole-box ``Palette`` field for the MATLAB QRS=blue / T=red
#: convention (``braveheart_gui.fig`` ForegroundColor; ``None`` = default black).
LOOP_SPEED_BOXES = [
    (
        "QRS Loop Speed (mV/ms)",
        "Max QRS Spd:",
        "Median QRS Spd:",
        ("max_qrs_speed_txt", "max_qrs_speed_time_txt", "med_qrs_speed_txt"),
        "blue_text",
    ),
    (
        "T Loop Speed (mV/ms)",
        "Max T Spd:",
        "Median T Spd:",
        ("max_t_speed_txt", "max_t_speed_time_txt", "med_t_speed_txt"),
        "metric_t",
    ),
    (
        "QRST Speed (mV/ms)",
        "Max QRST Spd:",
        "Median QRST Spd:",
        ("max_qrst_speed_txt", "max_qrst_speed_time_txt", "med_qrst_speed_txt"),
        None,
    ),
]


class SpeedPage(ReadoutPage):
    """Center page 6.5: VCG speed graph + readouts."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__(controller, parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        top = QHBoxLayout()
        top.setSpacing(4)
        left = QVBoxLayout()
        left.setSpacing(4)
        left.addWidget(self._build_blanking())
        left.addWidget(self._build_loop_speed_box(*LOOP_SPEED_BOXES[2]))  # QRST
        left.addWidget(self._build_display_options())
        left.addStretch(1)
        right = QVBoxLayout()
        right.setSpacing(4)
        right.addWidget(self._build_loop_speed_box(*LOOP_SPEED_BOXES[0]))  # QRS
        right.addWidget(self._build_loop_speed_box(*LOOP_SPEED_BOXES[1]))  # T
        right.addStretch(1)
        top.addLayout(left)
        top.addLayout(right)
        top.addStretch(1)
        layout.addLayout(top)

        self.speed_graph = SpeedGraph(controller)
        layout.addWidget(self.speed_graph, stretch=1)

        self._connect_controls()
        # Push the initial control state (Legend checked by default) into the graph:
        # the checkbox was set before its signal was connected, so sync it explicitly.
        self._apply_options()
        self.retheme()  # initial paint of the colored labels

    # -- Blanking Periods ------------------------------------------------------

    def _build_blanking(self) -> QGroupBox:
        box = QGroupBox("Blanking Periods")
        grid = QGridLayout(box)
        grid.setContentsMargins(6, 2, 6, 4)
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(4)
        # Defaults match Annoparams.blanking_window_{q,t} (0 / 20 ms), so the graph's
        # initial blanking bands and the D3 readouts agree.
        self.qon_blank_edit = numeric_edit("0", width=34)
        self.ton_blank_edit = numeric_edit("20", width=34)
        for r, (caption, edit) in enumerate(
            (
                ("Qon Blanking Time:", self.qon_blank_edit),
                ("Ton Blanking Time:", self.ton_blank_edit),
            )
        ):
            grid.addWidget(tiny(QLabel(caption)), r, 0)
            grid.addWidget(edit, r, 1)
            grid.addWidget(tiny(QLabel("Milliseconds")), r, 2)
        self.refresh_speed_button = QPushButton("Refresh")
        grid.addWidget(self.refresh_speed_button, 0, 3, 2, 1)
        return tiny_title(set_bold(box))

    # -- loop-speed readout boxes ----------------------------------------------

    def _build_loop_speed_box(
        self,
        title: str,
        max_caption: str,
        median_caption: str,
        tags: tuple[str, str, str],
        color_field: str | None,
    ) -> QGroupBox:
        max_tag, max_time_tag, median_tag = tags
        # Title stays regular weight; the values carry the bold. Pack the two-column
        # top row left; value columns still align.
        # "0 ms" (not "0") for the time: MATLAB bakes the unit into the string, and
        # clear_GEH_calculations_GUI blanks it to sprintf("%.0f ms", 0).
        return self.grid_box(
            title,
            [
                [(max_tag, max_caption, "0"), (max_time_tag, "@ Time:", "0 ms")],
                [(median_tag, median_caption, "0")],
            ],
            colors=color_field,
            value_align="left",
        )

    # -- Display Graph/Options -------------------------------------------------

    def _build_display_options(self) -> QGroupBox:
        box = QGroupBox("Display Graph/Options")
        row = QHBoxLayout(box)
        row.setContentsMargins(6, 2, 6, 4)
        row.setSpacing(6)
        self.graph_button = QPushButton("Graph")
        self.accel_check = QCheckBox("dV/dt")
        self.legend_check = QCheckBox("Legend")
        self.legend_check.setChecked(True)  # legend shown by default
        row.addWidget(self.graph_button)
        row.addWidget(self.accel_check)
        row.addWidget(self.legend_check)
        row.addStretch(1)
        return tiny_title(set_bold(box))

    # -- wiring ----------------------------------------------------------------

    def _connect_controls(self) -> None:
        """Feed the blanking edits + toggles into the graph (= speed_graph_gui.m args).

        The Graph/Refresh buttons and the blanking ``editingFinished`` re-pull the two
        blanking values; dV/dt / Legend toggle the acceleration overlay and legend. All
        route through :meth:`_apply_options`, which asks the controller for a fresh
        ``speed_trace`` — no compute happens in the widget.
        """
        self.graph_button.clicked.connect(self._apply_options)
        self.refresh_speed_button.clicked.connect(self._apply_options)
        self.qon_blank_edit.editingFinished.connect(self._apply_options)
        self.ton_blank_edit.editingFinished.connect(self._apply_options)
        self.accel_check.toggled.connect(self._apply_options)
        self.legend_check.toggled.connect(self._apply_options)

    def _apply_options(self) -> None:
        self.speed_graph.set_options(
            self._blank_ms(self.qon_blank_edit.text()),
            self._blank_ms(self.ton_blank_edit.text()),
            accel=self.accel_check.isChecked(),
            legend=self.legend_check.isChecked(),
        )

    @staticmethod
    def _blank_ms(text: str) -> float:
        """A blanking textbox as ms; a blank/garbage entry means 0 (MATLAB str2num)."""
        try:
            return float(text)
        except ValueError:
            return 0.0

    def retheme(self) -> None:
        super().retheme()
        self.speed_graph.retheme()


__all__ = ["SpeedPage", "LOOP_SPEED_BOXES"]
