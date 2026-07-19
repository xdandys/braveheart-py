"""Section 6.4 — the **VCG Morphology** page (``tab5`` of the center stack).

A best-fit-plane plot placeholder plus the four readout boxes (Coplanarity, T-Wave
SVD, VCG Angles, VCG Loop Morphology — 16 values), the View QRS/T Loop buttons, and
the Options checkboxes (Legend, Square Axes, Show Basis). The real pyqtgraph GL plane
+ projected loops land in Phase E4.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QCheckBox,
    QGroupBox,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from braveheart.gui.panels._readout_page import ReadoutPage
from braveheart.gui.panels._widgets import (
    PAGE_PLOT_MIN_HEIGHT,
    tiny_title,
)
from braveheart.gui.plots import VcgMorphView

if TYPE_CHECKING:
    from braveheart.gui.controller import Controller

#: The four readout boxes (braveheart_gui.fig panel_v/uipanel145/126/128). Each entry is
#: ``(title, [(tag, caption, color_field), ...])``; tags are the handles a later phase
#: (D3/E4) fills into ``self.readouts``. ``color_field`` is the ``Palette`` field for
#: the QRS=blue / T=red / green-SVD / orange-angle convention
#: (``braveheart_gui.fig`` ForegroundColor; ``None`` = default black).
READOUT_BOXES: list[tuple[str, list[tuple[str, str, str | None]]]] = [
    (
        "Coplanarity",
        [
            ("qrsloop_residual_txt", "QRS Planar Residual:", "blue_text"),
            ("qrsloop_rmse_txt", "QRS Planar RMSE:", "blue_text"),
            ("tloop_residual_txt", "T Planar Residual:", "metric_t"),
            ("tloop_rmse_txt", "T Planar RMSE:", "metric_t"),
        ],
    ),
    (
        "T-Wave SVD",
        [
            ("TMD_txt", "TMD (°):", "metric_tmd"),
            ("TWR_abs_txt", "Absolute TWR (mV²):", "metric_tmd"),
            ("TWR_rel_txt", "Relative TWR (%):", "metric_tmd"),
        ],
    ),
    (
        "VCG Angles",
        [
            ("qrst_dihedral_ang_txt", "QRS-T Dihedral Angle:", "metric_qrst"),
            ("TCRT_txt", "TCRT:", None),
            ("TCRT_angle_txt", "TCRT Angle:", None),
        ],
    ),
    (
        "VCG Loop Morphology",
        [
            ("qrsloop_roundness_txt", "QRS Roundness:", "blue_text"),
            ("qrsloop_area_txt", "QRS Area (mV²):", "blue_text"),
            ("qrsloop_perimeter_txt", "QRS Perimeter (mV):", "blue_text"),
            ("tloop_roundness_txt", "T Roundness:", "metric_t"),
            ("tloop_area_txt", "T Area (mV²):", "metric_t"),
            ("tloop_perimeter_txt", "T Perimeter (mV):", "metric_t"),
        ],
    ),
]

#: Options checkboxes (uipanel129).
MORPH_OPTIONS = ["Legend", "Square Axes", "Show Basis"]

#: Checkboxes on by default in braveheart_gui.fig (Value=1); Square Axes defaults off.
_MORPH_OPTIONS_CHECKED = {"Legend", "Show Basis"}


class MorphologyPage(ReadoutPage):
    """Center page 6.4: VCG morphology plane + loop metrics."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__(controller, parent)

        body = QHBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(4)

        left = QVBoxLayout()
        left.setSpacing(4)
        for title, rows in READOUT_BOXES:
            left.addWidget(self._build_readout_box(title, rows))
        left.addWidget(self._build_bottom_row())
        left.addStretch(1)
        body.addLayout(left)

        self.plane_view = VcgMorphView(controller)
        self.plane_view.setMinimumHeight(PAGE_PLOT_MIN_HEIGHT)
        body.addWidget(self.plane_view, stretch=1)

        self._connect()
        self.retheme()  # initial paint of the colored labels + the plane view

    # -- readout boxes ---------------------------------------------------------

    def _build_readout_box(
        self, title: str, rows: list[tuple[str, str, str | None]]
    ) -> QGroupBox:
        # Title stays regular weight; the values carry the bold. The inert value is "0",
        # not the .fig's "nan": MATLAB's clear_GEH_calculations_GUI blanks these to 0 on
        # every load, so "nan" is a start-up state the live app never shows again.
        return self.grid_box(
            title,
            [[(tag, caption, "0")] for tag, caption, _ in rows],
            colors=[field for *_, field in rows],
            spacing=1,
        )

    # -- View buttons + Options ------------------------------------------------

    def _build_bottom_row(self) -> QWidget:
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)

        buttons = QVBoxLayout()
        buttons.setSpacing(2)
        self.view_qrs_loop_button = QPushButton("View QRS Loop")
        self.view_t_loop_button = QPushButton("View T Loop")
        buttons.addWidget(self.view_qrs_loop_button)
        buttons.addWidget(self.view_t_loop_button)
        buttons.addStretch(1)
        row.addLayout(buttons)

        options = QGroupBox("Options")
        opt_layout = QVBoxLayout(options)
        opt_layout.setContentsMargins(6, 2, 6, 4)
        opt_layout.setSpacing(1)
        #: {label: checkbox} for the plane-figure options (wired in E4).
        self.option_checks: dict[str, QCheckBox] = {}
        for label in MORPH_OPTIONS:
            check = QCheckBox(label)
            check.setChecked(label in _MORPH_OPTIONS_CHECKED)
            self.option_checks[label] = check
            opt_layout.addWidget(check)
        row.addWidget(tiny_title(options))
        row.addStretch(1)
        return holder

    # -- wiring ----------------------------------------------------------------

    def _connect(self) -> None:
        """Hook the View buttons + Options checkboxes to the plane view.

        Each option checkbox is synced once after connecting so the .fig defaults
        (``_MORPH_OPTIONS_CHECKED``: Legend + Show Basis on, Square Axes off) are the
        single source of truth for the view's flags — the E3 "set defaults, then push
        once" idiom.
        """
        self.view_qrs_loop_button.clicked.connect(
            lambda: self.plane_view.set_loop("qrs")
        )
        self.view_t_loop_button.clicked.connect(lambda: self.plane_view.set_loop("t"))

        option_setters = {
            "Legend": self.plane_view.set_legend,
            "Square Axes": self.plane_view.set_square_axes,
            "Show Basis": self.plane_view.set_show_basis,
        }
        for label, setter in option_setters.items():
            check = self.option_checks[label]
            check.toggled.connect(setter)
            setter(check.isChecked())

    def retheme(self) -> None:
        """Recolor the labels (``ReadoutPage``) and the plane view."""
        super().retheme()
        self.plane_view.retheme()


__all__ = ["MorphologyPage", "READOUT_BOXES", "MORPH_OPTIONS"]
