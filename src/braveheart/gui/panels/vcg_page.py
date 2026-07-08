"""Section 6.1 — the **Vectorcardiogram** page (``tab1`` of the center stack).

Stage A3b-1 is the static shell: a 3D VCG-loop plot placeholder with its surrounding
option boxes — Visualization Options (overlay checkboxes + Full VCG), Views, Orbit
Camera, the Move-Camera rotate pad, Animation — plus the loose Refresh button and
Detailed-Data-Cursor checkbox. All inert; the real pyqtgraph GL loop + overlays land in
Phase E1/E2.

Two controls the ``braveheart_gui.fig`` panel carries are intentionally **not** here:
the per-canvas ``Save``/``Pop Out`` buttons (the ``PORTING-GUI.md`` §3 chart-interaction
contract makes those the canvas right-click menu) and the ``face_axis`` body-orientation
inset + its View/Hide toggle (§3 defers those to H4). Everything else mirrors the
``.fig``.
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

from braveheart.gui.panels._widgets import (
    numeric_edit,
    plot_placeholder,
    set_bold,
    tiny_title,
)

if TYPE_CHECKING:
    from braveheart.gui.controller import Controller

#: Visualization-Options overlay checkboxes (braveheart_gui.fig uipanel29), row order.
VIS_OPTIONS = [
    "Propagation",
    "Speed",
    "Vectors",
    "Axes at Origin",
    "Square Axes",
    "Legend",
]

#: Move-Camera rotate-pad glyphs (uipanel95). Column-major: L/R, roll ccw/cw, up/down —
#: the 3-column x 2-row pad MATLAB draws. Kept verbatim (native drag-rotate lands in E1;
#: the pad stays as a faithful button alternative).
_ROTATE_PAD = (
    ("←", "→"),  # left / right
    ("↶", "↷"),  # roll counter-clockwise / clockwise
    ("↑", "↓"),  # up / down
)


class VectorcardiogramPage(QWidget):
    """Center page 6.1: 3D VCG loop + view/overlay controls (A3b-1 shell)."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        # Two control rows, then the loop plot filling the rest. The loose
        # Refresh + Detailed-Data-Cursor sit on their own row so the option-box row
        # stays inside the fixed center-column width budget (the page has ample height
        # headroom but not width).
        top = QHBoxLayout()
        top.setSpacing(4)
        top.addWidget(self._build_visualization_options())
        top.addWidget(self._build_views())
        top.addWidget(self._build_camera_column())
        top.addWidget(self._build_animation())
        top.addStretch(1)
        layout.addLayout(top)
        layout.addLayout(self._build_loose_controls())

        self.plot_area = plot_placeholder(min_height=150)  # real GL loop in E1
        layout.addWidget(self.plot_area, stretch=1)

    # -- Visualization Options -------------------------------------------------

    def _build_visualization_options(self) -> QGroupBox:
        box = QGroupBox("Visualization Options")
        grid = QGridLayout(box)
        grid.setContentsMargins(6, 2, 6, 4)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(2)

        #: {label: checkbox} for the overlay toggles (wired in E2).
        self.vis_checks: dict[str, QCheckBox] = {}
        for i, label in enumerate(VIS_OPTIONS):
            check = QCheckBox(label)
            self.vis_checks[label] = check
            grid.addWidget(check, i % 2, i // 2)  # two rows, filling column by column
        self.full_vcg_button = QPushButton("Full VCG")
        grid.addWidget(self.full_vcg_button, 0, 3, 2, 1)
        return tiny_title(set_bold(box))

    # -- Views -----------------------------------------------------------------

    def _build_views(self) -> QGroupBox:
        box = QGroupBox("Views")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(6, 2, 6, 4)
        layout.setSpacing(2)
        self.frontal_button = QPushButton("Frontal")
        self.transverse_button = QPushButton("Transverse")
        # "L Sagital" is the .fig's verbatim (misspelled) caption — kept as-is.
        self.sagital_button = QPushButton("L Sagital")
        for b in (self.frontal_button, self.transverse_button, self.sagital_button):
            layout.addWidget(b)
        return tiny_title(set_bold(box))

    # -- Orbit + Move Camera ---------------------------------------------------

    def _build_camera_column(self) -> QWidget:
        holder = QWidget()
        layout = QVBoxLayout(holder)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(self._build_orbit_camera())
        layout.addWidget(self._build_move_camera())
        return holder

    def _build_orbit_camera(self) -> QGroupBox:
        box = QGroupBox("Orbit Camera")
        layout = QHBoxLayout(box)
        layout.setContentsMargins(6, 2, 6, 4)
        self.orbit_camera_button = QPushButton("Show/Hide")
        layout.addWidget(self.orbit_camera_button)
        return tiny_title(set_bold(box))

    def _build_move_camera(self) -> QGroupBox:
        box = QGroupBox("Move Camera")
        grid = QGridLayout(box)
        grid.setContentsMargins(6, 2, 6, 4)
        grid.setHorizontalSpacing(2)
        grid.setVerticalSpacing(2)
        #: rotate-pad buttons keyed by glyph (wired in E1).
        self.rotate_buttons: dict[str, QPushButton] = {}
        for col, (top_glyph, bottom_glyph) in enumerate(_ROTATE_PAD):
            for row, glyph in ((0, top_glyph), (1, bottom_glyph)):
                button = QPushButton(glyph)
                button.setMaximumWidth(26)
                self.rotate_buttons[glyph] = button
                grid.addWidget(button, row, col)
        return tiny_title(set_bold(box))

    # -- Animation -------------------------------------------------------------

    def _build_animation(self) -> QGroupBox:
        box = QGroupBox("Animation")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(6, 2, 6, 4)
        layout.setSpacing(2)
        self.animate_button = QPushButton("Animate")
        layout.addWidget(self.animate_button)
        step_row = QHBoxLayout()
        step_row.setSpacing(4)
        step_row.addWidget(QLabel("Step"))
        self.step_edit = numeric_edit("1", width=30)
        step_row.addWidget(self.step_edit)
        layout.addLayout(step_row)
        return tiny_title(set_bold(box))

    # -- loose Refresh + Detailed Data Cursor ----------------------------------

    def _build_loose_controls(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(6)
        self.refresh_button = QPushButton("Refresh")
        self.detailed_cursor_check = QCheckBox("Detailed Data Cursor")
        row.addWidget(self.refresh_button)
        row.addWidget(self.detailed_cursor_check)
        row.addStretch(1)
        return row


__all__ = ["VectorcardiogramPage", "VIS_OPTIONS"]
