"""``LeadPanel`` — the Section-2 rhythm strip (port of ``display_leads.m``).

One figure with four stacked, x-shared axes (X, Y, Z, VM top-to-bottom). Each axis
draws a zero-baseline line, the full-length trace, a ±10% autoscaled y-range, and
magenta ``*`` markers at the R-peaks. It reads ``state.vcg`` and ``state.qrs`` — it
never recomputes anything (the controller owns every library call). Before a file
is loaded the axes render blank in the theme background, standing in for the old
plot placeholders.

The four axes are laid out as near-equal bands so they register with the four
equal-stretch lead labels in the column beside them (``rhythm_panel``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from braveheart.gui.plots.mpl_canvas import MplCanvas

if TYPE_CHECKING:
    import numpy.typing as npt
    from matplotlib.axes import Axes

    from braveheart.core import Beats
    from braveheart.gui.controller import Controller
    from braveheart.gui.theme import Palette

# Lead order, top-to-bottom, and which palette color paints each trace. X/Y/Z share
# the `xyz_ecg` color; VM is the vector-magnitude red (`vm_ecg`).
_LEADS: tuple[tuple[str, str], ...] = (
    ("X", "xyz_ecg"),
    ("Y", "xyz_ecg"),
    ("Z", "xyz_ecg"),
    ("VM", "vm_ecg"),
)

#: Peak-to-peak fraction padded above and below each trace (display_leads.m).
_Y_PAD = 0.1
#: Trace / baseline line widths and R-peak marker size (thin, MATLAB-like).
_TRACE_LW = 0.6
_BASELINE_LW = 0.5
_STAR_SIZE = 25
#: Per-beat fiducial verticals (Qon/Qoff/Toff) shown after Calculate
#: (show_fiducialpts_gui.m): dotted `:` (vs the median panel's dashed `--` — the
#: "thinner" style), linewidth 1.2, in the theme foreground.
_FIDUCIAL_LW = 1.2
_FIDUCIAL_STYLE = ":"
#: PVC-triangle / outlier-circle glyphs at the flagged beats' R peaks
#: (graph_outliers_pvcs.m): hollow markers, MATLAB's area 80, its two line widths.
_GLYPH_SIZE = 80
_OUTLIER_LW = 0.8
_PVC_LW = 0.9
#: Green `*` over the selected beat's R-peak (activebeats_list_Callback:1125-1140),
#: MATLAB MarkerSize 8 → a hair larger than the magenta R-peak stars it sits on.
_SELECTED_STAR_SIZE = 45
#: Tick-label font size for the amplitude / sample-number ticks.
_TICK_FONT = 7
#: Max x-tick intervals — denser than the ~5-tick default (sample-number axis).
_X_TICK_BINS = 10


class LeadPanel(MplCanvas):
    """The four-lead rhythm strip embedded in Section 2."""

    def __init__(self, controller: Controller) -> None:
        super().__init__(controller)
        # Replaces four LEAD_PLOT_MIN_HEIGHT=96 placeholder frames; the canvas's own
        # minimumSizeHint is ~10px, which would let the left column collapse.
        self.setMinimumHeight(4 * 96)
        # A pure selection change repaints the green selected-beat star (F1); MplCanvas
        # only auto-wires state_changed/theme_changed.
        controller.selection_changed.connect(self.refresh)

    def _build(self) -> None:
        # Independent axes (not shared): each carries its own sample-number ticks,
        # like the four separate GUIDE axes in display_leads.m.
        self._axes = self._figure.subplots(len(_LEADS), 1)
        # Tight margins: left clears the y amplitudes, bottom+hspace the x-tick
        # numbers (both close in, since inward ticks free the margin — see mpl_canvas).
        self._figure.subplots_adjust(
            left=0.038, right=0.99, top=0.98, bottom=0.06, hspace=0.34
        )
        self.refresh()

    def refresh(self) -> None:
        vcg = self.controller.state.vcg
        qrs = self.controller.state.qrs
        # Present only after Calculate; None on load/reload → no fiducial overlay.
        beats = self.controller.state.beats
        selection = self.controller.state.selection
        palette = self.plot_palette
        # `vert_lines` is the theme foreground (black light / white dark): the zero
        # baseline *and* the axis chrome so spines/ticks/numbers stay readable in dark.
        fg = palette.vert_lines
        self._apply_bg()

        for ax, (lead, color_field) in zip(self._axes, _LEADS, strict=True):
            ax.clear()
            ax.set_facecolor(palette.fig_bg)
            self._style_axis(ax, fg)
            if vcg is None:
                continue
            trace: npt.NDArray[np.float64] = getattr(vcg, lead)
            n = trace.size
            # Zero baseline first, so the trace and markers draw over it.
            ax.axhline(0.0, color=fg, linewidth=_BASELINE_LW, zorder=1)
            ax.plot(
                np.arange(n),
                trace,
                color=getattr(palette, color_field),
                linewidth=_TRACE_LW,
                zorder=2,
            )
            self._set_padded_ylim(ax, trace)
            ax.set_xlim(0, max(n - 1, 1))
            ax.locator_params(axis="x", nbins=_X_TICK_BINS)
            # Per-beat Qon/Qoff/Toff verticals over the trace (after Calculate); the
            # R-peak is the magenta star, not a line (show_fiducialpts_gui.m).
            if beats is not None:
                for fiducials in (beats.Q, beats.S, beats.Tend):
                    for pos in np.asarray(fiducials, dtype=float):
                        if not np.isnan(pos):
                            ax.axvline(
                                pos,
                                color=fg,
                                linestyle=_FIDUCIAL_STYLE,
                                linewidth=_FIDUCIAL_LW,
                                zorder=3,
                            )
            if qrs is not None and qrs.size:
                ax.scatter(
                    qrs,
                    trace[qrs],
                    marker="*",
                    color=palette.rpeak_marker,
                    s=_STAR_SIZE,
                    zorder=4,
                )
            if beats is not None:
                self._mark_flagged(ax, beats, trace, palette)
                self._mark_selected(ax, beats, trace, selection, palette)

        # Full synchronous repaint (not draw_idle): a coalesced/blitted redraw leaves
        # a stale strip at the canvas edge when the theme toggles.
        self.draw()  # type: ignore[no-untyped-call]

    @staticmethod
    def _mark_flagged(
        ax: Axes,
        beats: Beats,
        trace: npt.NDArray[np.float64],
        palette: Palette,
    ) -> None:
        """Ring the flagged beats on one axis (= ``graph_outliers_pvcs.m``).

        A hollow circle over every outlier and a hollow triangle over every PVC, sitting
        on the trace at that beat's R peak — over the magenta star, which MATLAB draws
        first. Both are edge-only (``MarkerEdgeColor`` with no face).

        The masks only carry flags after Calculate, and are empty on a ``Beats`` whose
        flags were never computed, so each is length-checked before it indexes ``QRS``.
        Note the PVC mask is inverted under ``aps.keep_pvc`` and MATLAB does not
        compensate: the triangle marks "flagged for removal", not "is a PVC".
        """
        n = beats.length()
        for mask, color_field, marker, linewidth in (
            (beats.outlier, "outlier_marker", "o", _OUTLIER_LW),
            (beats.pvc, "pvc_marker", "^", _PVC_LW),
        ):
            if mask.size != n or not mask.any():
                continue
            locs = np.asarray(beats.QRS[mask], dtype=np.intp)
            ax.scatter(
                locs,
                trace[locs],
                marker=marker,
                s=_GLYPH_SIZE,
                facecolors="none",
                edgecolors=getattr(palette, color_field),
                linewidths=linewidth,
                zorder=5,
            )

    @staticmethod
    def _mark_selected(
        ax: Axes,
        beats: Beats,
        trace: npt.NDArray[np.float64],
        selection: int | None,
        palette: Palette,
    ) -> None:
        """Green ``*`` over the selected beat's R-peak (``activebeats_list_Callback``).

        Sits on the trace at ``beats.QRS[selection]``, over the magenta R-peak star and
        the outlier/PVC glyphs (top of the z-stack). A no-op when nothing is selected or
        the index/R-peak is out of range.
        """
        if selection is None or not (0 <= selection < beats.length()):
            return
        r = beats.QRS[selection]
        if np.isnan(r):
            return
        r_i = int(r)
        if not (0 <= r_i < trace.size):
            return
        ax.scatter(
            r_i,
            trace[r_i],
            marker="*",
            color=palette.selected_beat,
            s=_SELECTED_STAR_SIZE,
            zorder=6,
        )

    @staticmethod
    def _style_axis(ax: Axes, fg: tuple[float, float, float]) -> None:
        """Recolor spines + ticks + tick labels to the theme foreground `fg`."""
        for spine in ax.spines.values():
            spine.set_color(fg)
        ax.tick_params(
            axis="both", which="both", colors=fg, labelsize=_TICK_FONT, labelbottom=True
        )

    @staticmethod
    def _set_padded_ylim(ax: Axes, trace: npt.NDArray[np.float64]) -> None:
        lo = float(np.min(trace))
        hi = float(np.max(trace))
        rng = abs(hi - lo)
        pad = _Y_PAD * (rng if rng else (abs(hi) or 1.0))
        ax.set_ylim(lo - pad, hi + pad)


__all__ = ["LeadPanel"]
