"""``SelectedBeatViewer`` — the zoomed selected-beat canvas.

A single axis showing the **VM** lead windowed to the currently selected beat, with four
dashed vertical fiducial lines (Qon / Rpk / Qoff / Toff). It reads ``state.vcg``,
``state.beats`` and ``state.selection`` — never recomputes. Blank until a beat is
selected (after Calculate). Because selection is a pure redraw carried by the narrow
``selection_changed`` signal (which ``MplCanvas`` does not auto-wire), the canvas
connects it explicitly on top of the base ``state_changed`` hook.

The four fiducial lines are **draggable**: drag one horizontally and it snaps to an
integer sample within ``[Qon-50, Toff+50]``, emitting :attr:`fiducial_dragged` on
release. The panel writes that into the Beat-Selection textbox — **no recompute**; the
Update button commits (a deliberate drag→textbox→Update decoupling). The drag is
implemented with matplotlib mouse events (keeping the Save/Pop-Out chart contract of
``MplCanvas``).

MATLAB quirks preserved deliberately (fidelity, not bugs): the VM trace is drawn in the
*xyz_ecg* blue, not the VM red; the window is ``[Qon-50, Toff+50]`` samples; the y-range
is VM's min/max over ``[Qon..Toff]`` ±10%.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QSizePolicy

from braveheart.core import Annoparams
from braveheart.gui.plots.mpl_canvas import MplCanvas

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.backend_bases import MouseEvent
    from matplotlib.lines import Line2D

    from braveheart.gui.controller import Controller
    from braveheart.gui.state import AppState

#: Sample padding left of Qon and right of Toff.
_X_PAD = 50
#: Peak-to-peak fraction padded above/below the VM window (±0.1·range).
_Y_PAD = 0.1
_TRACE_LW = 0.8
#: Dashed fiducial verticals.
_FIDUCIAL_LW = 0.9
_FIDUCIAL_STYLE = "--"
_TICK_FONT = 7

#: Fiducial (drag key, 0-based ``Beats`` field, palette color field) in draw order —
#: the same color mapping as the Shift-button colors (``beat_editor._FIDUCIAL_COLOR``):
#: Qon in the theme foreground, Rpk green, Qoff blue, Toff red. The drag key names the
#: Beat-Selection textbox column each line writes (``beat_editor._TEXTBOX_IDX``).
_FIDUCIALS: tuple[tuple[str, str, str], ...] = (
    ("qon", "Q", "vert_lines"),
    ("rpk", "QRS", "fiducial_rpk"),
    ("qoff", "S", "blue_text"),
    ("toff", "Tend", "fiducial_toff"),
)


class SelectedBeatViewer(MplCanvas):
    """The zoomed single-beat viewer embedded in Section 8."""

    #: The fiducial lines are hand-dragged via matplotlib mouse events; an always-on
    #: mplcursors annotation would fight those clicks, so the pop-out skips the cursor
    #: (it still gets the full navigation toolbar — Pan/Zoom only grab drags on demand).
    enable_data_cursor = False

    #: Emitted when a fiducial line is dragged + released: ``(drag_key, sample)`` with
    #: ``sample`` the snapped 0-based position. The panel writes it into the textbox.
    fiducial_dragged = Signal(str, int)

    def __init__(self, controller: Controller) -> None:
        super().__init__(controller)
        # The default Figure() is 6.4×4.8in, so the canvas's sizeHint is ~640px wide —
        # in the narrow right column (no left-column width floor to mask it) that would
        # push the whole window ~400px past its fixed budget. A small figure + a policy
        # that may shrink below its hint lets the canvas fill the column without setting
        # its minimum width; the plot still expands to whatever room it's given.
        self._figure.set_size_inches(2.4, 1.4)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setMinimumHeight(120)
        # A pure selection change (list click / Prev / Next) redraws only this viewer;
        # MplCanvas auto-wires state_changed/theme_changed, not selection_changed.
        controller.selection_changed.connect(self.refresh)

    def _build(self) -> None:
        # Drag state, set up before the first refresh (which populates _fid_lines).
        self._fid_lines: dict[str, Line2D] = {}
        self._bounds: tuple[float, float] | None = None
        self._drag_key: str | None = None
        self._ax = self._figure.subplots(1, 1)
        # Keep the axes box off the canvas edges: MplCanvas.paintEvent repaints the
        # outer 2px on the right/bottom with the background (the fractional-DPI edge
        # cover), so a spine flush against the edge (right≈0.99) gets painted over.
        self._figure.subplots_adjust(left=0.035, right=0.965, top=0.94, bottom=0.16)
        # Fiducial dragging: press grabs the nearest line, motion snaps + moves it live,
        # release emits the new sample. Wired once; the handlers no-op unless a beat is
        # selected.
        self.mpl_connect("button_press_event", self._on_press)
        self.mpl_connect("motion_notify_event", self._on_motion)
        self.mpl_connect("button_release_event", self._on_release)
        self.refresh()

    def export_name(self) -> str:
        return f"{super().export_name()}_selectedbeat"

    def _make_twin(self) -> MplCanvas:
        """A popped-out copy that stays a *live* editor: its drags relay back through
        this viewer's signal, so a fiducial dragged in the standalone window updates the
        Beat-Selection textbox and commits via Update — the same as the embedded viewer.
        """
        twin = super()._make_twin()
        assert isinstance(twin, SelectedBeatViewer)
        twin.fiducial_dragged.connect(self.fiducial_dragged)
        return twin

    def refresh(self) -> None:
        state = self.controller.state
        vcg = state.vcg
        beats = state.beats
        sel = state.selection
        palette = self.plot_palette
        fg = palette.vert_lines
        self._apply_bg()

        # Drop stale draggable handles: a blank/cleared view has nothing to drag, and
        # a mid-flight drag key that no longer maps to a line is abandoned.
        self._fid_lines = {}
        self._bounds = None
        self._drag_key = None

        ax = self._ax
        ax.clear()
        ax.set_facecolor(palette.fig_bg)
        self._style_axis(ax, fg)
        if (
            vcg is None
            or beats is None
            or sel is None
            or not (0 <= sel < beats.length())
        ):
            self.draw()  # type: ignore[no-untyped-call]
            return

        vm = np.asarray(vcg.VM, dtype=float)
        qon, rpk, qoff, toff = self._fiducial_positions(state, sel, vm.size)

        # Window + y-range from the VM signal over [Qon..Toff].
        lo_i = max(0, int(qon))
        hi_i = min(vm.size, int(toff) + 1)
        window = vm[lo_i:hi_i] if hi_i > lo_i else vm
        ymin = float(np.min(window))
        ymax = float(np.max(window))
        rng = abs(ymax - ymin)
        pad = _Y_PAD * (rng if rng else (abs(ymax) or 1.0))

        # Plot the full VM trace in the xyz_ecg blue, then window it.
        ax.plot(np.arange(vm.size), vm, color=palette.xyz_ecg, linewidth=_TRACE_LW)
        for pos, (key, _field, color_field) in zip(
            (qon, rpk, qoff, toff), _FIDUCIALS, strict=True
        ):
            if pos is not None and not np.isnan(pos):
                self._fid_lines[key] = ax.axvline(
                    pos,
                    color=getattr(palette, color_field),
                    linestyle=_FIDUCIAL_STYLE,
                    linewidth=_FIDUCIAL_LW,
                )
        # The shared drag window = the visible xlim (one bound for all four lines),
        # fixed for the drag session from this beat's Qon/Toff.
        self._bounds = (qon - _X_PAD, toff + _X_PAD)
        ax.set_xlim(qon - _X_PAD, toff + _X_PAD)
        ax.set_ylim(ymin - pad, ymax + pad)
        # Hide the Y ticks (amplitude is not read off this zoomed view).
        ax.set_yticks([])
        ax.locator_params(axis="x", nbins=6)
        self.draw()  # type: ignore[no-untyped-call]

    # -- fiducial dragging -------------------

    def _clamp_snap(self, x: float) -> int:
        """Clamp ``x`` to the drag window, then round to the nearest integer sample.

        Continuous clamp to ``[Qon-50, Toff+50]`` during the drag, then round to the
        nearest sample on release. Only called while ``_bounds`` is set (a beat is
        selected).
        """
        assert self._bounds is not None
        lo, hi = self._bounds
        return int(round(min(max(x, lo), hi)))

    def _nearest_line(self, x: float) -> str | None:
        """The fiducial line closest to data-x ``x``, or ``None`` if none is near.

        Hit-testing in data coords (not pixels) needs no renderer, so a drag is
        driveable headlessly. The tolerance scales with the visible window so a click
        near a line grabs it but empty space does not.
        """
        assert self._bounds is not None
        lo, hi = self._bounds
        tol = max(2.0, 0.03 * (hi - lo))
        best_key: str | None = None
        for key, line in self._fid_lines.items():
            pos = float(np.asarray(line.get_xdata(), dtype=float)[0])
            dist = abs(x - pos)
            if dist <= tol:
                best_key, tol = key, dist
        return best_key

    def _on_press(self, event: MouseEvent) -> None:
        """Grab the nearest fiducial line under a left-click inside the axes."""
        if (
            event.inaxes is not self._ax
            or event.button != 1
            or event.xdata is None
            or self._bounds is None
        ):
            return
        self._drag_key = self._nearest_line(event.xdata)

    def _on_motion(self, event: MouseEvent) -> None:
        """Move the grabbed line to the snapped cursor position (live feedback)."""
        key = self._drag_key
        if key is None or key not in self._fid_lines or event.xdata is None:
            return
        x = self._clamp_snap(event.xdata)
        self._fid_lines[key].set_xdata([x, x])
        self.draw_idle()  # type: ignore[no-untyped-call]

    def _on_release(self, event: MouseEvent) -> None:  # noqa: ARG002
        """Emit the released line's snapped sample, then drop the grab.

        Reads the line's current x (already snapped by ``_on_motion``); a bare click
        with no motion still emits its rounded start position. Every fiducial is a
        vertical line whose endpoints are equal, so we read the single snapped x.
        """
        key = self._drag_key
        self._drag_key = None
        if key is None or key not in self._fid_lines:
            return
        x = int(
            round(float(np.asarray(self._fid_lines[key].get_xdata(), dtype=float)[0]))
        )
        self.fiducial_dragged.emit(key, x)

    @staticmethod
    def _fiducial_positions(
        state: AppState, sel: int, n_samples: int
    ) -> tuple[float, float | None, float, float]:
        """The selected beat's ``(Qon, Rpk, Qoff, Toff)`` sample positions.

        NaN fallbacks so the viewer still frames a window when a fiducial is missing:
        Qon/Qoff fall back to ``QRwidth`` either side of the R-peak, Toff to ``STend``%
        of the mean RR past Qoff. Pure marker placement, not a recompute.
        """
        beats = state.beats
        vcg = state.vcg
        aps = state.aps if state.aps is not None else Annoparams()
        assert beats is not None and vcg is not None  # guarded by the caller

        def _at(field: str) -> float:
            return float(np.asarray(getattr(beats, field), dtype=float).ravel()[sel])

        rpk_raw = _at("QRS")
        rpk = None if np.isnan(rpk_raw) else rpk_raw
        qon = _at("Q")
        qoff = _at("S")
        toff = _at("Tend")

        half_qrs = aps.QRwidth * vcg.hz / 1000.0
        anchor = rpk_raw if rpk is not None else 0.0
        if np.isnan(qon):
            qon = anchor - half_qrs
        if np.isnan(qoff):
            qoff = anchor + half_qrs
        if np.isnan(toff):
            rravg = n_samples / max(beats.length(), 1)
            toff = qoff + rravg * aps.STend / 100.0
        return qon, rpk, qoff, toff

    @staticmethod
    def _style_axis(ax: Axes, fg: tuple[float, float, float]) -> None:
        for spine in ax.spines.values():
            spine.set_color(fg)
        ax.tick_params(
            axis="both", which="both", colors=fg, labelsize=_TICK_FONT, labelbottom=True
        )


__all__ = ["SelectedBeatViewer"]
