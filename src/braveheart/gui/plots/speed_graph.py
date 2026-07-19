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

from braveheart.gui.plots._fiducials import fiducial as _fiducial
from braveheart.gui.plots.mpl_canvas import MplCanvas

if TYPE_CHECKING:
    import numpy.typing as npt
    from matplotlib.axes import Axes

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
#: The speed (right) axis is red; VM (left) is the xyz-ecg blue (MATLAB colorOrder).
_TICK_FONT = 7
_TICK_STEP_MS = 50


class SpeedGraph(MplCanvas):
    """The dual-axis VCG-Speed graph embedded in Section 6.5 (and its pop-out)."""

    def __init__(self, controller: Controller) -> None:
        # MATLAB-parity defaults: QRS blanking 0 ms, T blanking 20 ms
        # (Annoparams.blanking_window_{q,t}); the page's textboxes drive set_options.
        self._blank_q = 0.0
        self._blank_t = 20.0
        self._accel = False
        self._legend = False
        super().__init__(controller)
        self.setMinimumHeight(2 * 96)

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
        self._figure.subplots_adjust(left=0.09, right=0.9, top=0.96, bottom=0.13)
        self.refresh()

    def refresh(self) -> None:
        state = self.controller.state
        median_vcg = state.median_vcg
        medianbeat = state.medianbeat
        palette = self.plot_palette
        fg = palette.vert_lines  # theme foreground (axis chrome + Qon + QRS segment)
        red = palette.vm_ecg  # speed axis / T-end vertical
        self._apply_bg()

        ax, ax_r = self._ax, self._ax_r
        ax.clear()
        ax_r.clear()
        # clear() resets a twin axis's ticks/label to the left; move them back right.
        ax_r.yaxis.set_label_position("right")
        ax_r.yaxis.set_ticks_position("right")
        ax.set_facecolor(palette.fig_bg)
        ax_r.set_facecolor("none")
        self._style_axis(ax, fg, red)

        trace = self.controller.speed_trace(self._blank_q, self._blank_t)
        q0 = _fiducial(medianbeat, "Q")
        s0 = _fiducial(medianbeat, "S")
        tend0 = _fiducial(medianbeat, "Tend")
        if median_vcg is None or trace is None or q0 is None or s0 is None:
            self.draw()  # type: ignore[no-untyped-call]
            return

        vm: npt.NDArray[np.float64] = np.asarray(median_vcg.VM, dtype=np.float64)
        st = median_vcg.sample_time()
        n = vm.size
        tx: npt.NDArray[np.float64] = (np.arange(n) - q0).astype(np.float64) * st

        # Gray blanking bands (behind everything). QRS band spans trace-start ->
        # Qon+blank (Qon=0 ms); T band spans S -> S+blank_t, only when a T blank is set.
        ax.axvspan(
            tx[0],
            self._blank_q,
            color=_BLANK_GRAY,
            alpha=_BLANK_ALPHA,
            zorder=0,
            label="Blanking Period",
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
        ax.axvline(
            0.0,
            color=fg,
            linestyle="--",
            linewidth=_FIDUCIAL_LW,
            zorder=3,
            label="QRS Start",
        )
        ax.axvline(
            tx[s0],
            color=palette.blue_text,
            linestyle="--",
            linewidth=_FIDUCIAL_LW,
            zorder=3,
            label="QRS End",
        )
        if tend0 is not None:
            ax.axvline(
                tx[tend0],
                color=red,
                linestyle="--",
                linewidth=_FIDUCIAL_LW,
                zorder=3,
                label="T End",
            )

        # Traces: VM (left, blue), speed (right, red), optional accel (right, green).
        ax.plot(
            tx, vm, color=palette.xyz_ecg, linewidth=_TRACE_LW, zorder=4, label="VCG VM"
        )
        ax_r.plot(
            tx,
            trace.speed_3d,
            color=red,
            linewidth=_TRACE_LW,
            zorder=4,
            label="VCG Speed",
        )
        if self._accel:
            ax_r.plot(
                tx,
                trace.accel_3d,
                color=_ACCEL_TRACE,
                linewidth=_TRACE_LW,
                zorder=4,
                label="Acceleration",
            )

        # Fastest-segment glyphs at VM values (left axis): QRS black, T green.
        self._draw_segment(ax, trace.qrs_max, tx, vm, fg, fg, "Fastest QRS Segment")
        self._draw_segment(ax, trace.t_max, tx, vm, _T_GREEN, fg, "Fastest T Segment")
        if self._accel:
            self._draw_segment(
                ax, trace.accel_pos_max, tx, vm, _ACCEL_POS, fg, "Max +Acceleration"
            )
            self._draw_segment(
                ax, trace.accel_neg_max, tx, vm, _ACCEL_NEG, fg, "Max −Acceleration"
            )

        ax.set_xlabel("Time (ms)", fontsize=8, fontweight="bold", color=fg)
        ax.set_ylabel("VM Voltage (mV)", fontsize=8, fontweight="bold", color=fg)
        ax_r.set_ylabel("Speed (mV/ms)", fontsize=8, fontweight="bold", color=red)
        ax.set_xlim(float(tx[0]), float(tx[-1]))
        self._set_ticks(ax, tx, st, n)

        if self._legend:
            h1, l1 = ax.get_legend_handles_labels()
            h2, l2 = ax_r.get_legend_handles_labels()
            ax.legend(h1 + h2, l1 + l2, fontsize=6, loc="upper right", framealpha=0.8)

        self.draw()  # type: ignore[no-untyped-call]

    @staticmethod
    def _draw_segment(
        ax: Axes,
        ext: Extreme,
        tx: npt.NDArray[np.float64],
        vm: npt.NDArray[np.float64],
        color: tuple[float, float, float],
        edge: tuple[float, float, float],
        label: str,
    ) -> None:
        """Two hollow diamonds + filled midpoint + connector at a fastest segment."""
        n = vm.size
        i2, i1 = ext.loc_samp - 1, ext.loc_samp_st - 1  # 1-based -> 0-based endpoints
        if not (0 <= i1 < n and 0 <= i2 < n):
            return
        xs = [float(tx[i1]), float(tx[i2])]
        ys = [float(vm[i1]), float(vm[i2])]
        ax.plot(xs, ys, color=color, linewidth=_SEG_LW, zorder=6)
        ax.scatter(
            xs,
            ys,
            marker="d",
            s=_DIAMOND_SIZE,
            facecolors="none",
            edgecolors=[color],
            linewidths=1.3,
            zorder=6,
        )
        ax.scatter(
            [sum(xs) / 2],
            [sum(ys) / 2],
            marker="o",
            s=_MID_SIZE,
            facecolors=[color],
            edgecolors=[edge],
            linewidths=1.0,
            zorder=7,
            label=label,
        )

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
    ) -> None:
        """Recolor the left-axis chrome to `fg` and the right (speed) axis to red."""
        for name in ("top", "bottom", "left"):
            ax.spines[name].set_color(fg)
        ax.spines["right"].set_color(red)
        ax.tick_params(axis="both", colors=fg, labelsize=_TICK_FONT)
        self._ax_r.tick_params(axis="y", colors=red, labelsize=_TICK_FONT)
        for spine in self._ax_r.spines.values():
            spine.set_color(red)


__all__ = ["SpeedGraph"]
