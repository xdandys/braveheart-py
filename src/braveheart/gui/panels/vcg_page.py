"""Section 6.1 — the **Vectorcardiogram** page (``tab1`` of the center stack).

The 3D VCG loop (:class:`~braveheart.gui.plots.vcg_loop_gl.VcgLoopView`, E1) with its
surrounding option boxes — Visualization Options (overlay checkboxes + Full VCG), the
Move-Camera rotate pad, Animation, Views — plus a ``Display`` box (Show-body toggle over
a bold Refresh). The overlay checkboxes other than Square Axes land in E2; the Animate
button opens the H4 Animated-VCG window. The Show-body toggle (the face/body orientation
inset) stays inert — deferred to stage H4b.

Dropped because native mouse / right-click replaces them (``PORTING-GUI.md`` §3): the
``Orbit Camera`` toolbar toggle and the per-canvas ``Save``/``Pop Out`` buttons.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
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
    LOAD_BUTTON_HEIGHT,
    PAGE_PLOT_MIN_HEIGHT,
    numeric_edit,
    set_bold,
    tiny_title,
)
from braveheart.gui.plots.animated_vcg import AnimatedVcgWindow
from braveheart.gui.plots.vcg_loop_gl import FullVcgWindow, VcgLoopView
from braveheart.gui.plots.vcg_scene import (
    FRONTAL_VIEW,
    ORBIT_STEP,
    SAGITAL_VIEW,
    TRANSVERSE_VIEW,
    LoopView,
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

#: On by default in braveheart_gui.fig (Value=1); Propagation + Speed default off.
_VIS_OPTIONS_CHECKED = {"Vectors", "Axes at Origin", "Square Axes", "Legend"}

#: Move-Camera rotate-pad glyphs (uipanel95). Column-major: L/R, roll ccw/cw, up/down —
#: the 3-column x 2-row pad MATLAB draws.
_ROTATE_PAD = (
    ("←", "→"),  # left / right
    ("↶", "↷"),  # roll counter-clockwise / clockwise
    ("↑", "↓"),  # up / down
)

#: How each pad button moves the camera: (Δazimuth, Δelevation, Δroll), in degrees.
#: **Deviation (PORTING-GUI.md §4.1).** In MATLAB these six call `camorbit`/`camroll`
#: on `handles.face_axis` — the body-orientation *inset*, not the VCG loop
#: (braveheart_gui.m:4801-4840). That inset is deferred to stage H4b, which would
#: leave a box labelled "Move Camera", sitting beside a 3D view, dead for the whole
#: port. So they orbit the loop instead; if H4b ships the inset, they can drive both.
_ROTATE_ACTIONS = {
    "←": (-ORBIT_STEP, 0.0, 0.0),
    "→": (+ORBIT_STEP, 0.0, 0.0),
    "↑": (0.0, +ORBIT_STEP, 0.0),
    "↓": (0.0, -ORBIT_STEP, 0.0),
    "↶": (0.0, 0.0, -ORBIT_STEP),
    "↷": (0.0, 0.0, +ORBIT_STEP),
}


class VectorcardiogramPage(QWidget):
    """Center page 6.1: 3D VCG loop + view/overlay controls."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        # One control row, then the loop plot filling the rest.
        top = QHBoxLayout()
        top.setSpacing(4)
        top.addWidget(self._build_visualization_options())
        top.addWidget(self._build_animation())
        top.addWidget(self._build_move_camera())
        top.addWidget(self._build_views())
        top.addWidget(self._build_actions(), 0, Qt.AlignmentFlag.AlignBottom)
        top.addStretch(1)
        layout.addLayout(top)

        self.loop_view = VcgLoopView(controller)
        self.loop_view.setMinimumHeight(PAGE_PLOT_MIN_HEIGHT)
        layout.addWidget(self.loop_view, stretch=1)

        self._full_vcg_window: FullVcgWindow | None = None
        self._anim_window: AnimatedVcgWindow | None = None
        self._connect()

    # -- wiring ----------------------------------------------------------------------

    def _connect(self) -> None:
        self.vis_checks["Square Axes"].toggled.connect(self.loop_view.set_square_axes)

        # The five E2 overlay toggles. Sync each once so the .fig defaults
        # (_VIS_OPTIONS_CHECKED) are the single source of truth for the view's flags.
        overlay_setters = {
            "Propagation": self.loop_view.set_propagation,
            "Speed": self.loop_view.set_speed,
            "Vectors": self.loop_view.set_vectors,
            "Axes at Origin": self.loop_view.set_axes_at_origin,
            "Legend": self.loop_view.set_legend,
        }
        for label, setter in overlay_setters.items():
            self.vis_checks[label].toggled.connect(setter)
            setter(self.vis_checks[label].isChecked())

        # MATLAB re-applies view(23,-45) on every redraw, so its Refresh already doubled
        # as "reset view". Here the camera survives a redraw (§4.1), leaving Refresh the
        # only way back to the default pose — so it keeps that job explicitly.
        self.refresh_button.clicked.connect(self._refresh_loop)

        for button, view in (
            (self.frontal_button, FRONTAL_VIEW),
            (self.transverse_button, TRANSVERSE_VIEW),
            (self.sagital_button, SAGITAL_VIEW),
        ):
            button.clicked.connect(lambda _=False, v=view: self._apply_view(v))

        for glyph, button in self.rotate_buttons.items():
            azimuth, elevation, roll = _ROTATE_ACTIONS[glyph]
            button.clicked.connect(
                lambda _=False, a=azimuth, e=elevation, r=roll: self._move_camera(
                    a, e, r
                )
            )

        self.full_vcg_button.clicked.connect(self._open_full_vcg)
        self.animate_button.clicked.connect(self._open_animation)
        self.controller.state_changed.connect(self._sync_enabled)
        self._sync_enabled()

    def _refresh_loop(self) -> None:
        self.loop_view.refresh()
        self.loop_view.reset_view()

    def _apply_view(self, view: LoopView) -> None:
        self.loop_view.apply_view(view)

    def _move_camera(self, azimuth: float, elevation: float, roll: float) -> None:
        if roll:
            self.loop_view.roll(roll)
        else:
            self.loop_view.orbit(azimuth, elevation)

    def _open_full_vcg(self) -> None:
        """The Full VCG button: the raw rhythm loop, in its own window."""
        self._full_vcg_window = FullVcgWindow(self.controller)
        self._full_vcg_window.show()

    def _open_animation(self) -> None:
        """The Animate button: the median loop animated in its own window (H4)."""
        step_text = self.step_edit.text().strip()
        step = int(step_text) if step_text.isdigit() and int(step_text) > 0 else 1
        self._anim_window = AnimatedVcgWindow(
            self.controller,
            step=step,
            square_axes=self.vis_checks["Square Axes"].isChecked(),
        )
        self._anim_window.show()

    def _sync_enabled(self) -> None:
        # Full VCG needs a filtered VCG, which only exists once a file is loaded.
        self.full_vcg_button.setEnabled(self.controller.state.vcg is not None)
        # Animation needs a median beat, which only exists once Calculate has run.
        calculated = self.controller.state.median_vcg is not None
        self.animate_button.setEnabled(calculated)
        self.step_edit.setEnabled(calculated)

    def retheme(self) -> None:
        """Recolor the loop (``InfoStack.retheme`` duck-checks for this)."""
        self.loop_view.retheme()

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
            check.setChecked(label in _VIS_OPTIONS_CHECKED)
            self.vis_checks[label] = check
            grid.addWidget(check, i % 2, i // 2)  # two rows, filling column by column
        self.full_vcg_button = QPushButton("Full VCG")
        self.full_vcg_button.setMinimumHeight(LOAD_BUTTON_HEIGHT)  # taller, like Load
        grid.addWidget(self.full_vcg_button, 0, 3, 2, 1)
        return tiny_title(box)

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
        return tiny_title(box)

    # -- Move Camera -----------------------------------------------------------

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
        return tiny_title(box)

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
        return tiny_title(box)

    # -- Display: Show-body toggle + Refresh -----------------------------------

    def _build_actions(self) -> QGroupBox:
        """The Show-body toggle stacked above a bold Refresh, in a ``Display`` box.

        Show body would toggle the 3D body-orientation inset (the ``face_axis``) — a
        checkable button, off by default to match the original's ``face_flag = 0``. That
        inset is **deferred to stage H4b**, so the button stays inert for now. Refresh
        redraws the loop (E1). The box is bottom-aligned in the row (see ``__init__``)
        so it sits flush with the taller boxes.
        """
        box = QGroupBox("Display")
        col = QVBoxLayout(box)
        col.setContentsMargins(6, 2, 6, 4)
        col.setSpacing(2)
        self.show_body_button = QPushButton("Show body")
        self.show_body_button.setCheckable(True)
        self.refresh_button = QPushButton("Refresh")
        col.addWidget(self.show_body_button)
        col.addWidget(set_bold(self.refresh_button))
        return tiny_title(box)


__all__ = ["VectorcardiogramPage", "VIS_OPTIONS"]
