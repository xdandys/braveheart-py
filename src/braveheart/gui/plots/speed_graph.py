"""``SpeedGraph`` — the Section-6.5 VCG-Speed canvas (= ``speed_graph_gui.m``).

One dual-axis figure: **VM voltage on the left** (blue), **loop speed on the right**
(red). Over them: dashed Qon/QRS-end/T-end verticals (black / blue / red), the fastest
QRS (black) and T (green) segments as hollow-diamond pairs joined by a thick line with a
filled midpoint, an optional dV/dt acceleration overlay (dark-green trace + orange
positive / purple negative segment markers), and gray blanking bands. Ticks every 50 ms
with Qon at 0 ms.

All numbers come from :meth:`Controller.speed_trace` (the ``metrics/speed.py`` escape);
the canvas only reads ``state.median_vcg``/``state.medianbeat`` for the axis geometry,
never computing. Blank in the theme background until Calculate has run.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg

from braveheart.gui.plots._fiducials import fiducial as _fiducial
from braveheart.gui.plots.mpl_canvas import MplCanvas

if TYPE_CHECKING:
    import numpy.typing as npt
    from matplotlib.artist import Artist
    from matplotlib.axes import Axes
    from matplotlib.legend import Legend
    from PySide6.QtGui import QResizeEvent

    from braveheart.gui.controller import Controller
    from braveheart.math import Extreme

# Line widths / marker sizes (speed_graph_gui.m): traces 2, fiducials 1, segments 2;
# hollow diamonds 70, filled midpoints 90 (scatter areas).
_TRACE_LW = 2.0
_FIDUCIAL_LW = 1.0
_SEG_LW = 2.0
_DIAMOND_SIZE = 70
_MID_SIZE = 90
#: Theme-invariant feature colors (speed_graph_gui.m:133-188). QRS segment + Qon
#: vertical follow the theme foreground (MATLAB black, dark-mode-invisible); rest fixed.
_T_GREEN = (0.0, 0.7, 0.0)
_ACCEL_TRACE = (0.0, 0.3, 0.0)
_ACCEL_POS = (0.9290, 0.6940, 0.1250)  # MATLAB default orange
_ACCEL_NEG = (0.4940, 0.1840, 0.5560)  # MATLAB default purple
_BLANK_GRAY = (0.6, 0.6, 0.6)
_BLANK_ALPHA = 0.3
#: Font sizes — larger in the pop-out (more room) than the compact embedded canvas.
_TICK_FONT = 8
_TICK_FONT_POPOUT = 10
_AXIS_FONT = 9
_AXIS_FONT_POPOUT = 12
_LEGEND_FONT_POPOUT = 10
_TICK_STEP_MS = 50

#: Pop-out margins in *pixels* (constant as the window resizes, so the plot fills it
#: instead of leaving proportional borders). The right side reserves room for the red
#: axis label + a small gap + the beside-the-chart legend, whose width is *measured*
#: after the first draw (a legend's pixel width is constant at fixed DPI); the defaults
#: are only the pre-measurement fallback.
_POPOUT_LEFT_PX = 74
_POPOUT_TOP_PX = 16
_POPOUT_BOTTOM_PX = 54
_POPOUT_RIGHT_PX = 74  # right margin when no beside-chart legend is shown
_LEGEND_SPINE_GAP_PX = 74  # axes right spine -> legend left (clears axis label + gap)
_LEGEND_EDGE_PAD_PX = 12  # legend right edge -> figure right
_LEGEND_W_DEFAULT_ACCEL = 300  # fallback legend width until measured (14 entries)
_LEGEND_W_DEFAULT = 230  # fallback legend width until measured (9 entries)


class SpeedGraph(MplCanvas):
    """The dual-axis VCG-Speed graph embedded in Section 6.5 (and its pop-out)."""

    def __init__(self, controller: Controller) -> None:
        # MATLAB-parity defaults: QRS blanking 0 ms, T blanking 20 ms
        # (Annoparams.blanking_window_{q,t}); the page's textboxes drive set_options.
        self._blank_q = 0.0
        self._blank_t = 20.0
        self._accel = False
        self._legend = False
        # In the popped-out window the legend renders beside the chart (MATLAB's
        # `bestoutside`); the embedded canvas keeps it in-axes upper-right.
        self._popout = False
        super().__init__(controller)
        self.setMinimumHeight(2 * 96)

    def _make_twin(self) -> SpeedGraph:
        """Pop out a copy carrying the current blanking + dV/dt / Legend toggles, with
        the legend moved beside the chart (= MATLAB pop-out's ``'bestoutside'``)."""
        twin = SpeedGraph(self.controller)
        twin._popout = True
        twin.set_options(
            self._blank_q, self._blank_t, accel=self._accel, legend=self._legend
        )
        return twin

    def set_options(
        self, blank_q: float, blank_t: float, *, accel: bool, legend: bool
    ) -> None:
        """Update the blanking (ms) + dV/dt / Legend toggles, then redraw."""
        self._blank_q = blank_q
        self._blank_t = blank_t
        self._accel = accel
        self._legend = legend
        self.refresh()

    def export_name(self) -> str:
        return f"{super().export_name()}_speed"  # <name>_speed.png

    def _build(self) -> None:
        self._ax = self._figure.subplots(1, 1)
        self._ax_r = self._ax.twinx()
        self._legend_obj: Legend | None = None
        self._legend_w_px = 0.0  # measured after the first draw (0 = use the fallback)
        self.refresh()

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Hold pop-out margins + legend at a constant pixel size as the window grows,
        so the plot fills it rather than leaving proportional borders (embedded: fixed).
        """
        # Explicit base call: MplCanvas/ChartMenuMixin sit ahead in the MRO.
        FigureCanvasQTAgg.resizeEvent(self, event)  # type: ignore[no-untyped-call]
        if self._popout and getattr(self, "_ax", None) is not None:
            anchor = self._apply_margins()
            if self._legend_obj is not None and anchor is not None:
                self._legend_obj.set_bbox_to_anchor(
                    anchor, transform=self._figure.transFigure
                )
            self.draw_idle()  # type: ignore[no-untyped-call]

    def _fig_px(self) -> tuple[float, float]:
        """Current figure size in device pixels (width, height), floored at 1."""
        w, h = self._figure.get_size_inches() * self._figure.get_dpi()
        return max(float(w), 1.0), max(float(h), 1.0)

    def _apply_margins(self) -> tuple[float, float] | None:
        """Set the subplot margins; return the pop-out legend's (left, top) anchor in
        figure coords (``None`` when no beside-chart legend is drawn).

        Embedded keeps *proportional* margins (its canvas is a small fixed size);
        the pop-out uses *pixel-constant* margins that hold as the window resizes.
        """
        if not self._popout:
            self._figure.subplots_adjust(left=0.10, right=0.88, top=0.95, bottom=0.17)
            return None
        fw, fh = self._fig_px()
        top = 1.0 - _POPOUT_TOP_PX / fh
        if self._legend:
            reserve = self._legend_w_px or (
                _LEGEND_W_DEFAULT_ACCEL if self._accel else _LEGEND_W_DEFAULT
            )
            right_px = _LEGEND_SPINE_GAP_PX + reserve + _LEGEND_EDGE_PAD_PX
            legend_left = 1.0 - (reserve + _LEGEND_EDGE_PAD_PX) / fw
        else:
            right_px = _POPOUT_RIGHT_PX
            legend_left = None
        self._figure.subplots_adjust(
            left=_POPOUT_LEFT_PX / fw,
            right=1.0 - right_px / fw,
            top=top,
            bottom=_POPOUT_BOTTOM_PX / fh,
        )
        return None if legend_left is None else (legend_left, top)

    def _fit_popout_legend(self) -> None:
        """Measure the drawn legend's true pixel width and re-margin the pop-out to it,
        so the reserve matches the actual (font-dependent) legend, then redraw once."""
        if self._legend_obj is None:
            return
        renderer = self.get_renderer()  # type: ignore[no-untyped-call]
        width = float(self._legend_obj.get_window_extent(renderer).width)
        if abs(width - self._legend_w_px) < 1.0:
            return  # already fitted; avoid an endless measure/redraw cycle
        self._legend_w_px = width
        anchor = self._apply_margins()
        if anchor is not None:
            self._legend_obj.set_bbox_to_anchor(
                anchor, transform=self._figure.transFigure
            )
        self.draw_idle()  # type: ignore[no-untyped-call]

    def refresh(self) -> None:
        state = self.controller.state
        median_vcg = state.median_vcg
        medianbeat = state.medianbeat
        palette = self.plot_palette
        fg = palette.vert_lines  # theme foreground (top/bottom spines, Qon, QRS seg)
        red = palette.vm_ecg  # speed (right) axis / T-end vertical
        blue = palette.xyz_ecg  # VM (left) axis + trace
        self._apply_bg()

        legend_anchor = self._apply_margins()
        tick_fs = _TICK_FONT_POPOUT if self._popout else _TICK_FONT
        axis_fs = _AXIS_FONT_POPOUT if self._popout else _AXIS_FONT

        ax, ax_r = self._ax, self._ax_r
        ax.clear()
        ax_r.clear()
        # clear() resets a twin axis's ticks/label to the left; move them back right.
        ax_r.yaxis.set_label_position("right")
        ax_r.yaxis.set_ticks_position("right")
        ax.set_facecolor(palette.fig_bg)
        ax_r.set_facecolor("none")
        self._style_axis(ax, fg, red, blue, tick_fs)

        trace = self.controller.speed_trace(self._blank_q, self._blank_t)
        q0 = _fiducial(medianbeat, "Q")
        s0 = _fiducial(medianbeat, "S")
        tend0 = _fiducial(medianbeat, "Tend")
        if median_vcg is None or trace is None or q0 is None or s0 is None:
            self._legend_obj = None  # ax.clear() dropped any prior legend
            self.draw()  # type: ignore[no-untyped-call]
            return

        vm: npt.NDArray[np.float64] = np.asarray(median_vcg.VM, dtype=np.float64)
        st = median_vcg.sample_time()
        n = vm.size
        tx: npt.NDArray[np.float64] = (np.arange(n) - q0).astype(np.float64) * st

        # Gray blanking bands (behind everything). QRS band spans trace-start ->
        # Qon+blank (Qon=0 ms); T band spans S -> S+blank_t, only when a T blank is set.
        blank_patch = ax.axvspan(
            tx[0],
            self._blank_q,
            color=_BLANK_GRAY,
            alpha=_BLANK_ALPHA,
            zorder=0,
        )
        if self._blank_t > 0:
            s_ms = tx[s0]
            ax.axvspan(
                s_ms,
                s_ms + self._blank_t,
                color=_BLANK_GRAY,
                alpha=_BLANK_ALPHA,
                zorder=0,
            )

        # Dashed fiducial verticals: Qon foreground, QRS-end blue, T-end red.
        qon_line = ax.axvline(
            0.0, color=fg, linestyle="--", linewidth=_FIDUCIAL_LW, zorder=3
        )
        qend_line = ax.axvline(
            tx[s0],
            color=palette.blue_text,
            linestyle="--",
            linewidth=_FIDUCIAL_LW,
            zorder=3,
        )
        tend_line = None
        if tend0 is not None:
            tend_line = ax.axvline(
                tx[tend0], color=red, linestyle="--", linewidth=_FIDUCIAL_LW, zorder=3
            )

        # Traces: VM (left, blue), speed (right, red), optional accel (right, green).
        (vm_line,) = ax.plot(
            tx, vm, color=palette.xyz_ecg, linewidth=_TRACE_LW, zorder=4
        )
        (speed_line,) = ax_r.plot(
            tx, trace.speed_3d, color=red, linewidth=_TRACE_LW, zorder=4
        )
        accel_line = None
        if self._accel:
            (accel_line,) = ax_r.plot(
                tx, trace.accel_3d, color=_ACCEL_TRACE, linewidth=_TRACE_LW, zorder=4
            )

        # Fastest-segment glyphs at VM values (left axis): QRS black, T green. Each
        # returns a (hollow-diamond, filled-midpoint) handle pair for the legend.
        qrs_seg, qrs_pt = self._draw_segment(ax, trace.qrs_max, tx, vm, fg, fg)
        t_seg, t_pt = self._draw_segment(ax, trace.t_max, tx, vm, _T_GREEN, fg)
        pos_seg = pos_pt = neg_seg = neg_pt = None
        if self._accel:
            pos_seg, pos_pt = self._draw_segment(
                ax, trace.accel_pos_max, tx, vm, _ACCEL_POS, fg
            )
            neg_seg, neg_pt = self._draw_segment(
                ax, trace.accel_neg_max, tx, vm, _ACCEL_NEG, fg
            )

        # Right-axis label gains "& Acceleration (mV/ms^2)" when the dV/dt overlay is on
        # (= speed_graph_gui.m:170); shrink it a step so the longer text still fits the
        # axis height, especially on the short embedded canvas.
        r_label = "Speed (mV/ms)"
        r_fs = axis_fs
        if self._accel:
            r_label = "Speed (mV/ms) & Acceleration (mV/ms$^2$)"
            r_fs = max(axis_fs - 2, 7)
        ax.set_xlabel("Time (ms)", fontsize=axis_fs, fontweight="bold", color=fg)
        ax.set_ylabel(
            "VM Voltage (mV)", fontsize=axis_fs, fontweight="bold", color=blue
        )
        ax_r.set_ylabel(r_label, fontsize=r_fs, fontweight="bold", color=red)
        ax.set_xlim(float(tx[0]), float(tx[-1]))
        self._set_ticks(ax, tx, st, n)

        if self._legend:
            # Explicit MATLAB order (speed_graph_gui.m:206-233): s1 s2 [s_accel]
            # sqon sqoff stoff [s_fill] s4 s4_m s5 s5_m [s6 s6_m s7 s7_m].
            # Each fastest segment contributes BOTH its hollow diamond ("Segment") and
            # its filled midpoint ("Point (Mean)"). MATLAB mislabels the green T markers
            # "Fastest QRS ..." (a copy-paste bug at lines 143-145); we use the correct
            # "T" wording — a §4 cosmetic-bug fix.
            entries: list[tuple[Artist | None, str]] = [
                (vm_line, "VCG VM"),
                (speed_line, "VCG Speed"),
            ]
            if accel_line is not None:
                entries.append((accel_line, "Acceleration"))
            entries += [(qon_line, "QRS Start"), (qend_line, "QRS End")]
            if tend_line is not None:
                entries.append((tend_line, "T End"))
            if self._blank_q > 0:
                entries.append((blank_patch, "Blanking Period"))
            entries += [
                (qrs_seg, "Fastest QRS Segment"),
                (qrs_pt, "Fastest QRS Point (Mean)"),
                (t_seg, "Fastest T Segment"),
                (t_pt, "Fastest T Point (Mean)"),
            ]
            if self._accel:
                entries += [
                    (pos_seg, "Max Pos Acceleration Segment"),
                    (pos_pt, "Max Pos Acceleration Point (Mean)"),
                    (neg_seg, "Max Neg Acceleration Segment"),
                    (neg_pt, "Max Neg Acceleration Point (Mean)"),
                ]
            handles = [h for h, _ in entries if h is not None]
            labels = [lbl for h, lbl in entries if h is not None]
            if self._popout and legend_anchor is not None:
                # Beside the chart, top-aligned, its LEFT edge just right of the speed
                # axis (a constant-pixel gap from `_apply_margins`, so it tracks resizes
                # and stays snug to the chart). Bigger font than the embedded legend.
                legend = ax.legend(
                    handles,
                    labels,
                    fontsize=_LEGEND_FONT_POPOUT,
                    loc="upper left",
                    bbox_to_anchor=legend_anchor,
                    bbox_transform=self._figure.transFigure,
                    framealpha=0.9,
                    labelcolor=fg,
                    borderaxespad=0.0,
                )
            else:
                legend = ax.legend(
                    handles,
                    labels,
                    fontsize=7,
                    loc="upper right",
                    framealpha=0.9,
                    labelcolor=fg,
                    borderaxespad=0.5,
                )
            frame = legend.get_frame()
            frame.set_facecolor(palette.fig_bg)
            frame.set_edgecolor(fg)
            self._legend_obj = legend
        else:
            self._legend_obj = None

        self.draw()  # type: ignore[no-untyped-call]
        if self._popout and self._legend:
            # Now that the legend has an extent, fit the reserved margin to its true
            # width (a second, corrected draw the first time each size is seen).
            self._fit_popout_legend()

    @staticmethod
    def _draw_segment(
        ax: Axes,
        ext: Extreme,
        tx: npt.NDArray[np.float64],
        vm: npt.NDArray[np.float64],
        color: tuple[float, float, float],
        edge: tuple[float, float, float],
    ) -> tuple[Artist | None, Artist | None]:
        """Two hollow diamonds + filled midpoint + connector at a fastest segment.

        Returns the ``(hollow-diamond, filled-midpoint)`` handles for the legend, or
        ``(None, None)`` when the segment's endpoints fall outside the trace.
        """
        n = vm.size
        i2, i1 = ext.loc_samp - 1, ext.loc_samp_st - 1  # 1-based -> 0-based endpoints
        if not (0 <= i1 < n and 0 <= i2 < n):
            return None, None
        xs = [float(tx[i1]), float(tx[i2])]
        ys = [float(vm[i1]), float(vm[i2])]
        ax.plot(xs, ys, color=color, linewidth=_SEG_LW, zorder=6)
        diamond = ax.scatter(
            xs,
            ys,
            marker="d",
            s=_DIAMOND_SIZE,
            facecolors="none",
            edgecolors=[color],
            linewidths=1.3,
            zorder=6,
        )
        midpoint = ax.scatter(
            [sum(xs) / 2],
            [sum(ys) / 2],
            marker="o",
            s=_MID_SIZE,
            facecolors=[color],
            edgecolors=[edge],
            linewidths=1.0,
            zorder=7,
        )
        return diamond, midpoint

    @staticmethod
    def _set_ticks(ax: Axes, tx: npt.NDArray[np.float64], st: float, n: int) -> None:
        """50 ms ticks aligned to 0 ms, spanning the (possibly negative) time axis."""
        start = float(np.ceil(tx[0] / _TICK_STEP_MS) * _TICK_STEP_MS)
        ax.set_xticks(np.arange(start, st * n, _TICK_STEP_MS))

    def _style_axis(
        self,
        ax: Axes,
        fg: tuple[float, float, float],
        red: tuple[float, float, float],
        blue: tuple[float, float, float],
        tick_fs: int,
    ) -> None:
        """Color each axis to its signal: left (VM) blue, right (speed) red, top +
        bottom the theme foreground (black/white). Ticks match their axis."""
        ax.spines["top"].set_color(fg)
        ax.spines["bottom"].set_color(fg)
        ax.spines["left"].set_color(blue)
        ax.spines["right"].set_color(red)
        ax.tick_params(axis="x", colors=fg, labelsize=tick_fs)
        ax.tick_params(axis="y", colors=blue, labelsize=tick_fs)
        self._ax_r.tick_params(axis="y", colors=red, labelsize=tick_fs)
        # The twin's right spine is the red speed axis; hide its others so the base
        # axes' blue-left / fg-top / fg-bottom spines show through (not all red).
        self._ax_r.spines["right"].set_color(red)
        for name in ("top", "bottom", "left"):
            self._ax_r.spines[name].set_visible(False)


__all__ = ["SpeedGraph"]
