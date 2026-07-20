"""X/Y/Z Stats diagnostic popup (``PORTING-GUI.md`` H1).

Port of ``xyz_stats.m``, launched by the Section-4 **X/Y/Z Stats** buttons (one figure
per lead). A 2×4 layout: four small per-beat panels on the left — SVG (red), SAI (blue),
QRS duration (black), QT interval (magenta), each with a dashed median line and dotted
25th/75th-percentile lines — and a large median-beat overlay on the right (green median,
dotted constituent beats, dashed Qon/QRSoff/Toff fiducials, cross-correlation readout).

Pure view logic — the per-beat SVG/SAI arrays come from the golden
:func:`~braveheart.metrics.xyz_beat_stats` via the controller's
:meth:`~braveheart.gui.controller.Controller.xyz_stats_diagnostics`; the canvas only
lays them out. The right-click Save-.png / Pop-Out contract is inherited from
:class:`MplCanvas`. Constructed with the lead (``"X"``/``"Y"``/``"Z"``); the popped-out
twin carries it (:meth:`_make_twin`).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from braveheart.gui.plots.mpl_canvas import MplCanvas

if TYPE_CHECKING:
    from matplotlib.axes import Axes

    from braveheart.gui.controller import Controller

_RED = (1.0, 0.0, 0.0)
_BLUE = (0.0, 0.0, 1.0)
_MAGENTA = (1.0, 0.0, 1.0)
_GREEN = (0.0, 0.8, 0.0)  # MATLAB [0 0.8 0] median-beat trace


class XyzStatsCanvas(MplCanvas):
    """Per-beat SVG/SAI/duration panels + median overlay, one lead (``xyz_stats.m``)."""

    _FIG_INCHES = (16.0, 7.0)
    _WINDOW_SIZE = (1600, 720)

    def __init__(self, controller: Controller, lead: str = "X") -> None:
        self._lead = lead
        super().__init__(controller)

    def preferred_window_size(self) -> tuple[int, int]:
        return self._WINDOW_SIZE

    def window_title(self) -> str:
        return f"Lead {self._lead} Data"

    def export_name(self) -> str:
        return f"{super().export_name()}_lead_{self._lead}_stats"

    def _make_twin(self) -> XyzStatsCanvas:
        return type(self)(self.controller, self._lead)

    def _build(self) -> None:
        self._figure.set_size_inches(*self._FIG_INCHES)
        gs = self._figure.add_gridspec(2, 4, hspace=0.35, wspace=0.35)
        self._ax_svg = self._figure.add_subplot(gs[0, 0])
        self._ax_sai = self._figure.add_subplot(gs[0, 1])
        self._ax_qrs = self._figure.add_subplot(gs[1, 0])
        self._ax_qt = self._figure.add_subplot(gs[1, 1])
        self._ax_med = self._figure.add_subplot(gs[:, 2:4])
        self._small_axes = [self._ax_svg, self._ax_sai, self._ax_qrs, self._ax_qt]
        self._figure.subplots_adjust(left=0.05, right=0.98, top=0.9, bottom=0.09)
        self.refresh()

    def refresh(self) -> None:
        self._apply_bg()
        for ax in (*self._small_axes, self._ax_med):
            ax.clear()
            ax.set_facecolor(self.plot_palette.fig_bg)

        diag = self.controller.xyz_stats_diagnostics(self._lead)
        if diag is None:
            for ax in (*self._small_axes, self._ax_med):
                ax.axis("off")
            self.draw()  # type: ignore[no-untyped-call]
            return

        fg = self.plot_palette.vert_lines
        self._figure.suptitle(
            f"Lead {diag.lead} Data", fontsize=14, fontweight="bold", color=fg
        )
        lead = diag.lead
        self._beat_panel(self._ax_svg, diag.svg, _RED, "SVG (mV*ms)",
                         f"SVG for Each Beat in Lead {lead}", fg)  # fmt: skip
        self._beat_panel(self._ax_sai, diag.sai, _BLUE, "SAI (mV*ms)",
                         f"SAI for Each Beat in Lead {lead}", fg)  # fmt: skip
        self._beat_panel(self._ax_qrs, diag.qrs_dur, fg, "QRS Duration (ms)",
                         "QRS Duration for Each Beat", fg)  # fmt: skip
        self._beat_panel(self._ax_qt, diag.qt_int, _MAGENTA, "QT Interval (ms)",
                         "QT Interval for Each Beat", fg, xlabel="Beat #")  # fmt: skip
        self._median_panel(diag, fg)
        self.draw()  # type: ignore[no-untyped-call]

    def _beat_panel(
        self,
        ax: Axes,
        values: np.ndarray,
        color: tuple[float, float, float],
        ylabel: str,
        title: str,
        fg: tuple[float, float, float],
        xlabel: str | None = None,
    ) -> None:
        n = values.size
        x = np.arange(1, n + 1)
        ax.plot(x, values, color=color, linewidth=2.0)
        med = float(np.nanmedian(values)) if n else np.nan
        p25 = float(np.nanpercentile(values, 25)) if n else np.nan
        p75 = float(np.nanpercentile(values, 75)) if n else np.nan
        span = [1, max(n, 1)]
        ax.plot(span, [med, med], color=color, linewidth=2.0, linestyle="--")
        ax.plot(span, [p25, p25], color=color, linewidth=1.0, linestyle=":")
        ax.plot(span, [p75, p75], color=color, linewidth=1.0, linestyle=":")
        ax.set_ylabel(ylabel, fontweight="bold", fontsize=10, color=fg)
        ax.set_title(title, fontsize=9, color=fg)
        if xlabel:
            ax.set_xlabel(xlabel, fontweight="bold", fontsize=10, color=fg)
        ax.set_xlim(1, max(n, 1))
        ax.set_xticks(x if n <= 20 else np.linspace(1, n, 10, dtype=int))
        ax.tick_params(axis="both", colors=fg, labelsize=7)
        for spine in ax.spines.values():
            spine.set_color(fg)

    def _median_panel(self, diag: object, fg: tuple[float, float, float]) -> None:
        from braveheart.gui.diagnostics import XyzStatsDiagnostics

        assert isinstance(diag, XyzStatsDiagnostics)
        ax = self._ax_med
        median = diag.median_trace
        length = median.size
        ax.plot(
            median, color=_GREEN, linewidth=3.0, label=f"Median Beat Lead {diag.lead}"
        )
        first = True
        for row in diag.beat_traces:
            ax.plot(row, color=fg, linewidth=0.8, linestyle=":",
                    label="Individual Beats" if first else None)  # fmt: skip
            first = False
        ax.plot([0, length], [0, 0], color=fg, linewidth=0.8, label="Zero Voltage")
        lo, hi = ax.get_ylim()
        for pt, col, lbl in (
            (diag.q, fg, "QRS on"),
            (diag.s, _BLUE, "QRS off"),
            (diag.tend, _RED, "Toff"),
        ):
            ax.plot(
                [pt, pt], [lo, hi], color=col, linewidth=2.0, linestyle="--", label=lbl
            )
        ax.set_ylim(lo, hi)
        ax.text(
            diag.s + 5, float(np.nanmin(median)) if length else 0.0,
            f"Cross Correlation = {diag.xcorr:0.3f}",
            fontweight="bold", fontsize=12, color=fg,
        )  # fmt: skip
        ax.set_xlim(0, length)
        ax.set_xlabel("Samples", fontweight="bold", fontsize=10, color=fg)
        ax.set_ylabel("mV", fontweight="bold", fontsize=10, color=fg)
        ax.set_title(f"Median Beat Lead {diag.lead}", color=fg)
        ax.tick_params(axis="both", colors=fg)
        for spine in ax.spines.values():
            spine.set_color(fg)
        ax.legend(
            loc="upper right", fontsize=8, labelcolor=fg,
            facecolor=self.plot_palette.fig_bg, edgecolor=fg,
        )  # fmt: skip


__all__ = ["XyzStatsCanvas"]
