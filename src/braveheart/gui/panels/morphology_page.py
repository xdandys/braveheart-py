"""Section 6.4 — the **VCG Morphology** page (``tab5`` of the center stack).

Stage A3b-1 is the static shell: a best-fit-plane plot placeholder plus the four
readout boxes (Coplanarity, T-Wave SVD, VCG Angles, VCG Loop Morphology — 16 values,
``nan`` until computed), the View QRS/T Loop buttons, and the Options checkboxes
(Legend, Square Axes, Show Basis). All inert; the real pyqtgraph GL plane + projected
loops land in Phase E4 (the metrics themselves fill in D3/E4).

Dropped from the ``braveheart_gui.fig`` panel: the ``Pop Out`` button (the
``PORTING-GUI.md`` §3 chart-interaction contract makes it the canvas right-click menu).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QCheckBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from braveheart.gui.panels._widgets import (
    plot_placeholder,
    recolor_labels,
    tiny_title,
    value_grid,
)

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


class MorphologyPage(QWidget):
    """Center page 6.4: VCG morphology plane + loop metrics (A3b-1 shell)."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller
        #: {matlab_tag: value label} — ``nan``-filled now, filled in D3/E4.
        self.readouts: dict[str, QLabel] = {}
        #: (label, palette-field) pairs recolored on theme toggle by :meth:`retheme`.
        self._colored: list[tuple[QLabel, str]] = []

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

        self.plot_area = plot_placeholder(min_height=150)  # real GL plane in E4
        body.addWidget(self.plot_area, stretch=1)

        self.retheme()  # initial paint of the colored labels

    # -- readout boxes ---------------------------------------------------------

    def _build_readout_box(
        self, title: str, rows: list[tuple[str, str, str | None]]
    ) -> QGroupBox:
        box = QGroupBox(title)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)  # value_grid supplies the inner padding
        layout.setSpacing(1)
        grid, readouts, colored = value_grid(
            [[(tag, caption, "nan")] for tag, caption, _ in rows],
            colors=[field for *_, field in rows],
        )
        self.readouts.update(readouts)
        self._colored.extend(colored)
        layout.addWidget(grid)
        return tiny_title(box)  # title stays regular weight; the values carry the bold

    def retheme(self) -> None:
        """Recolor the QRS/T/SVD/angle metric labels for the active theme."""
        recolor_labels(self._colored, self.controller.state.theme)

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


__all__ = ["MorphologyPage", "READOUT_BOXES", "MORPH_OPTIONS"]
