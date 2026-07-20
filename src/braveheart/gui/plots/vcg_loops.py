"""VCG Loops figure — median-beat loop in three planes (``PORTING-GUI.md`` G5).

Port of ``view_vcgloops.m``, launched by the Section-7 **VCG Loops** button. A 2×3
report over the **median** VCG:

- **Top row** = the QRS/T loop (``median_vcg[Q:Tend]``) projected into the three
  anatomical planes — **Frontal** (X vs Y), **Transverse** (X vs Z) and **Left
  Sagittal** (Z vs Y) — each titled with its **QRS rotation direction** (CW/CCW),
  black-start / green-S / red-Tend markers, a ``jet``-reversed time-**progression**
  scatter over the QRS portion (toggleable), and dashed zero-reference lines.
- **Bottom row** = the Median **X / Y / Z** traces (sample-index x-axis) with Q/S/Tend
  markers; the Z panel carries a ``QRSon``/``QRSoff``/``Toff`` legend.

Pure view logic — every sample is read from already-golden ``state.median_vcg`` /
``state.medianbeat``; the only computed values, the three CW/CCW rotation labels, come
from the already-ported, golden-tested :func:`~braveheart.math.loop_rotation_dir`
(called with the exact plane bases from ``view_vcgloops.m``). The right-click
Save-.png / Pop-Out contract is inherited from :class:`MplCanvas`; the MATLAB "Toggle
Color" button becomes a checkable right-click action (§4.1 chart-contract latitude).

A *direct* ``MplCanvas`` subclass (like :class:`SummaryCanvas`) — a report figure, no
ECG-paper grid. **Deviations (§4.1, cosmetic/UX only — data unchanged):** the three
planes render as **2D** projections (not MATLAB's 3D ``plot3``+``view``); the green S
marker sits on the *true* S sample (MATLAB's top-row ``X(fp.S-fp.Q)`` is one sample
early — its own bottom row uses the correct ``fp.S``); and the Left-Sagittal loop line
is sliced ``Q:Tend`` like the other two panels (MATLAB draws its line full-length).
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
from matplotlib import cm
from PySide6.QtGui import QAction

from braveheart.gui.plots._fiducials import fiducial
from braveheart.gui.plots.mpl_canvas import MplCanvas
from braveheart.math import loop_rotation_dir

if TYPE_CHECKING:
    import numpy.typing as npt
    from matplotlib.axes import Axes
    from matplotlib.collections import PathCollection
    from PySide6.QtWidgets import QMenu

    from braveheart.core.vcg import VCG
    from braveheart.gui.theme import Palette

# Theme-invariant marker colors hardcoded in view_vcgloops.m.
_START = (0.0, 0.0, 0.0)  # black — loop start / Q
_S_GREEN = (0.0, 0.702, 0.0)  # green — S ([0 0.702 0])
_END_RED = (1.0, 0.0, 0.0)  # red — loop end / Tend

# Line widths (view_vcgloops.m): loop 1.75, median trace 1.75, zero-ref 1.0.
_LOOP_LW = 1.75
_TRACE_LW = 1.75
_ZERO_LW = 1.0
# Marker areas: fiducial dots 60, progression dots 40 (colordotsize).
_MARKER_SIZE = 60
_COLORDOT_SIZE = 40

# loop_rotation_dir threshold (view_vcgloops.m passes 0.1 for every plane).
_ROT_THRESHOLD = 0.1

# Per-plane rotation-direction bases, verbatim from view_vcgloops.m:26-32 —
# (title, normal, horizontal, vertical). Plane-specific; NOT the vcg_morphology bases.
_ROT_BASES: tuple[tuple[str, list[int], list[int], list[int]], ...] = (
    ("Frontal", [0, 0, -1], [1, 0, 0], [0, -1, 0]),
    ("Transverse", [0, -1, 0], [1, 0, 0], [0, 0, -1]),
    ("Left Sagittal", [1, 0, 0], [0, 0, 1], [0, -1, 0]),
)

# Per-plane 2D projection: (axis-label pair, which loop coords map to screen x/y,
# invert-x, invert-y). Frontal XY (Y reversed), Transverse XZ (Z reversed), Left
# Sagittal ZY (Y reversed) — the fixed-camera views of view_vcgloops.m as 2D axes.
# Left-Sagittal keeps its Z axis un-inverted (mirrored left-right vs the raw camera
# projection) so the loop reads anatomically the right way round.
_PROJECTIONS: tuple[tuple[str, str, str, str, bool, bool], ...] = (
    ("X (mV)", "Y (mV)", "X", "Y", False, True),
    ("X (mV)", "Z (mV)", "X", "Z", False, True),
    ("Z (mV)", "Y (mV)", "Z", "Y", False, True),
)

# The three median traces (bottom row): (lead, title).
_TRACES: tuple[tuple[str, str], ...] = (
    ("X", "Median X"),
    ("Y", "Median Y"),
    ("Z", "Median Z"),
)


class VcgLoopsCanvas(MplCanvas):
    """The VCG Loops report (``view_vcgloops.m``). Blank until Calculate has run."""

    _WINDOW_SIZE = (1300, 800)

    #: Progression colormap visibility ("Toggle Color"); carried into pop-outs.
    _show_progression: bool = True

    # -- chart contract / window -----------------------------------------------

    def export_name(self) -> str:
        return f"{super().export_name()}_vcg_loops"

    def preferred_window_size(self) -> tuple[int, int]:
        return self._WINDOW_SIZE

    def window_title(self) -> str:
        stem = Path(self.controller.state.filename or "figure").stem
        return f"{stem} — VCG Loops"

    def _make_twin(self) -> VcgLoopsCanvas:
        twin = type(self)(self.controller)
        twin._show_progression = self._show_progression  # carry the toggle into pop-out
        twin.refresh()
        return twin

    # -- the "Toggle Color" progression toggle (colorbutton) -------------------

    def _extra_menu_actions(self, menu: QMenu) -> None:
        action = QAction("Toggle Color", menu)
        action.setCheckable(True)
        action.setChecked(self._show_progression)
        action.toggled.connect(self._set_progression)
        menu.addAction(action)

    def _set_progression(self, on: bool) -> None:
        self._show_progression = on
        for coll in self._progression:
            coll.set_visible(on)
        self.draw()  # type: ignore[no-untyped-call]

    # -- drawing ---------------------------------------------------------------

    def _build(self) -> None:
        # 1300×800 window → 13×8 inches, so the 600-DPI export keeps the aspect.
        self._figure.set_size_inches(13, 8)
        gs = self._figure.add_gridspec(2, 3, hspace=0.32, wspace=0.28)
        self._loop_axes = [self._figure.add_subplot(gs[0, i]) for i in range(3)]
        self._trace_axes = [self._figure.add_subplot(gs[1, i]) for i in range(3)]
        self._figure.subplots_adjust(left=0.06, right=0.98, top=0.9, bottom=0.08)
        #: The progression scatters, retained so the toggle can flip their visibility.
        self._progression: list[PathCollection] = []
        self.refresh()

    def refresh(self) -> None:
        self._apply_bg()
        palette = self.plot_palette
        state = self.controller.state
        self._progression = []
        all_axes = (*self._loop_axes, *self._trace_axes)
        for ax in all_axes:
            ax.clear()
            ax.set_facecolor(palette.fig_bg)

        median_vcg = state.median_vcg
        medianbeat = state.medianbeat
        q = fiducial(medianbeat, "Q")
        s = fiducial(medianbeat, "S")
        tend = fiducial(medianbeat, "Tend")
        if median_vcg is None or None in (q, s, tend):
            self._figure.suptitle("")
            for ax in all_axes:
                ax.axis("off")
            self.draw()  # type: ignore[no-untyped-call]
            return
        assert q is not None and s is not None and tend is not None  # narrowed above

        self._draw_loops(palette, median_vcg, q, s, tend)
        self._draw_traces(palette, median_vcg, q, s, tend)
        # sgtitle('Median VCG Loops - <file>'); suptitle updates in place on refresh.
        name = Path(state.filename).name if state.filename else ""
        self._figure.suptitle(
            f"Median VCG Loops — {name}", color=palette.vert_lines, fontweight="bold"
        )
        self.draw()  # type: ignore[no-untyped-call]

    def _draw_loops(
        self, palette: Palette, vcg: VCG, q: int, s: int, tend: int
    ) -> None:
        """Top row: the QRS/T loop projected into the three anatomical planes."""
        fg = palette.vert_lines
        # Loop slice Q:Tend (MATLAB Q:Tend is inclusive → +1); coords keyed by lead.
        coords = {
            "X": vcg.X.ravel()[q : tend + 1],
            "Y": vcg.Y.ravel()[q : tend + 1],
            "Z": vcg.Z.ravel()[q : tend + 1],
        }
        # QRS-only slice (Q:S) drives the rotation direction (MATLAB Q:S inclusive).
        rx, ry, rz = (
            vcg.X.ravel()[q : s + 1],
            vcg.Y.ravel()[q : s + 1],
            vcg.Z.ravel()[q : s + 1],
        )
        s_idx = s - q  # true-S position within the Q:Tend slice (0-based → correct S)
        n_prog = s - q  # colored points span the QRS portion (min(len, S-Q) = S-Q)

        for ax, (xlabel, ylabel, xlead, ylead, inv_x, inv_y), (
            plane,
            nrm,
            hor,
            ver,
        ) in zip(self._loop_axes, _PROJECTIONS, _ROT_BASES, strict=True):
            hx = coords[xlead]
            hy = coords[ylead]
            direction, _ = loop_rotation_dir(rx, ry, rz, nrm, hor, ver, _ROT_THRESHOLD)

            ax.plot(
                hx, hy, "-o", markersize=3, linewidth=_LOOP_LW, color=palette.xyz_ecg
            )
            # Progression overlay (flipud(jet)) over the QRS portion, kept for toggling.
            c = np.linspace(1, 256, n_prog)
            coll = ax.scatter(
                hx[:n_prog], hy[:n_prog], c=c, cmap=cm.jet_r, s=_COLORDOT_SIZE,
                edgecolors="k", zorder=3,
            )  # fmt: skip
            coll.set_visible(self._show_progression)
            self._progression.append(coll)
            # Fiducial markers: black start (Q), green S, red end (Tend).
            ax.scatter(hx[0], hy[0], s=_MARKER_SIZE, color=_START, zorder=4)
            ax.scatter(hx[s_idx], hy[s_idx], s=_MARKER_SIZE, color=_S_GREEN, zorder=4)
            ax.scatter(hx[-1], hy[-1], s=_MARKER_SIZE, color=_END_RED, zorder=4)
            # Dashed black zero-reference lines (in-plane axes).
            ax.axhline(0.0, color="k", linestyle="--", linewidth=_ZERO_LW)
            ax.axvline(0.0, color="k", linestyle="--", linewidth=_ZERO_LW)

            ax.set_aspect("equal")
            ax.grid(True)
            if inv_x:
                ax.invert_xaxis()
            if inv_y:
                ax.invert_yaxis()
            ax.set_xlabel(xlabel, fontweight="bold", color=fg)
            ax.set_ylabel(ylabel, fontweight="bold", color=fg)
            ax.set_title(f"{plane} - {direction} QRS Rotation", color=fg)
            self._style_axis(ax, fg)

    def _draw_traces(
        self, palette: Palette, vcg: VCG, q: int, s: int, tend: int
    ) -> None:
        """Bottom row: Median X/Y/Z traces with Q/S/Tend markers + a legend on Z."""
        fg = palette.vert_lines
        leads = {name: getattr(vcg, name).ravel() for name in ("X", "Y", "Z")}
        stacked = np.concatenate(list(leads.values()))
        ymin, ymax = float(np.min(stacked)), float(np.max(stacked))

        for ax, (lead, title) in zip(self._trace_axes, _TRACES, strict=True):
            sig: npt.NDArray[np.float64] = leads[lead]
            n = sig.size
            ax.plot(np.arange(n), sig, linewidth=_TRACE_LW, color=palette.xyz_ecg)
            h_q = ax.scatter(q, sig[q], s=_MARKER_SIZE, color=_START)
            h_s = ax.scatter(s, sig[s], s=_MARKER_SIZE, color=_S_GREEN)
            h_t = ax.scatter(tend, sig[tend], s=_MARKER_SIZE, color=_END_RED)
            ax.set_xlim(0, n)
            ax.set_ylim(ymin, ymax)
            ax.grid(True)
            ax.set_title(title, color=fg)
            ax.set_ylabel("mV", fontweight="bold", color=fg)
            ax.set_xlabel("Samples", fontweight="bold", color=fg)
            self._style_axis(ax, fg)
            if lead == "Z":  # legend on the Z panel (view_vcgloops.m:234)
                ax.legend(
                    [h_q, h_s, h_t], ["QRSon", "QRSoff", "Toff"],
                    loc="upper right", labelcolor=fg,
                    facecolor=palette.fig_bg, edgecolor=fg,
                )  # fmt: skip

    @staticmethod
    def _style_axis(ax: Axes, fg: tuple[float, float, float]) -> None:
        """Recolor spines + ticks + tick labels to the theme foreground."""
        for spine in ax.spines.values():
            spine.set_color(fg)
        ax.tick_params(axis="both", which="both", colors=fg)


__all__ = ["VcgLoopsCanvas"]
