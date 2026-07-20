"""Threshold tuner popup (``PORTING-GUI.md`` H1).

Port of ``threshold_figure_gui.m``, launched by the Section-1 **Threshold** button. Two
stacked panels (MATLAB draws two separate figures; consolidated here per §4): the top
re-runs R-peak detection on the unfiltered VM, the bottom on the wavelet-filtered VM.
Each shows the VM trace, the samples above the ``pkthresh``-percentile guide line
(green), red/blue refractory windows ``[peak ± d]`` around every detected peak (odd/even
alternating; overlaps blend to purple), and the peak markers. The bottom panel adds the
grey unfiltered trace and open-circle wavelet peaks.

Pure view logic — every peak and the filtered reconstruction come from the controller's
:meth:`~braveheart.gui.controller.Controller.threshold_detection` (golden ``VCG.peaks``/
``remove_pacer_spikes`` / ``findpeakswavelet``), re-read at the current pkthresh/maxBPM.
The right-click Save-.png / Pop-Out contract is inherited from :class:`MplCanvas`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from braveheart.gui.plots.mpl_canvas import MplCanvas

if TYPE_CHECKING:
    from matplotlib.axes import Axes

    from braveheart.gui.diagnostics import ThresholdDiagnostics

_GREEN = (0.0, 0.72, 0.0)
_GREY = (0.7, 0.7, 0.7)
# Odd/even peak windows + markers: literal red/blue so their 0.15-alpha overlap blends
# to MATLAB's purple; the legend swatch uses that resolved overlap color.
_RED = (1.0, 0.0, 0.0)
_BLUE = (0.0, 0.0, 1.0)
_OVERLAP = (0.8510, 0.7255, 0.8745)
_WINDOW_ALPHA = 0.15
_TITLE_FONT = 13


class ThresholdCanvas(MplCanvas):
    """The R-peak threshold tuner (``threshold_figure_gui.m``). Blank until loaded."""

    _FIG_INCHES = (14.0, 6.0)
    _WINDOW_SIZE = (1600, 640)

    def preferred_window_size(self) -> tuple[int, int]:
        return self._WINDOW_SIZE

    def window_title(self) -> str:
        return f"{self.export_name()} — R Peak Detection"

    def export_name(self) -> str:
        return f"{super().export_name()}_threshold"

    def _build(self) -> None:
        self._figure.set_size_inches(*self._FIG_INCHES)
        gs = self._figure.add_gridspec(2, 1, hspace=0.35)
        self._ax_top = self._figure.add_subplot(gs[0])
        self._ax_bot = self._figure.add_subplot(gs[1])
        self._figure.subplots_adjust(left=0.05, right=0.86, top=0.92, bottom=0.08)
        self.refresh()

    def refresh(self) -> None:
        self._apply_bg()
        palette = self.plot_palette
        for ax in (self._ax_top, self._ax_bot):
            ax.clear()
            ax.set_facecolor(palette.fig_bg)

        diag = self.controller.threshold_detection()
        if diag is None:
            for ax in (self._ax_top, self._ax_bot):
                ax.axis("off")
            self.draw()  # type: ignore[no-untyped-call]
            return

        self._draw_top(diag)
        self._draw_bottom(diag)
        self.draw()  # type: ignore[no-untyped-call]

    # -- panels ----------------------------------------------------------------

    def _draw_top(self, diag: ThresholdDiagnostics) -> None:
        ax = self._ax_top
        fg = self.plot_palette.vert_lines
        vm = diag.vm
        ax.plot(vm, linewidth=1.0, color=fg)
        self._draw_overlay(ax, vm, diag.thresh)
        self._draw_windows_and_peaks(ax, vm, diag.locs, diag.d, vm)
        ax.set_xlim(0, vm.size)
        ax.set_title(
            f"Initial R Peak Detection (Threshold {diag.pkthresh}%, "
            f"{diag.maxbpm:g} bpm)",
            fontweight="bold", fontsize=_TITLE_FONT, color=fg,
        )  # fmt: skip
        self._style(ax, fg)
        self._legend(ax, diag.pkthresh, include_filtered=False)

    def _draw_bottom(self, diag: ThresholdDiagnostics) -> None:
        ax = self._ax_bot
        fg = self.plot_palette.vert_lines
        vm_filt = diag.vm_filt
        ax.plot(vm_filt, linewidth=1.0, color=fg)
        self._draw_overlay(ax, vm_filt, diag.thresh_filt)
        # Grey original VM under the filtered trace (MATLAB plots vm at lw 0.5).
        ax.plot(diag.vm, linewidth=0.5, color=_GREY)
        # Windows/markers around the filtered peaks; MATLAB places the filled markers at
        # the *unfiltered* vm height (a faithful quirk), so pass vm as marker source.
        self._draw_windows_and_peaks(ax, vm_filt, diag.locs_filt, diag.d, diag.vm)
        # Open-circle wavelet peaks on the filtered trace.
        if diag.qrs_filt_raw.size:
            ax.scatter(
                diag.qrs_filt_raw, vm_filt[diag.qrs_filt_raw],
                facecolors="none", edgecolors=fg,
            )  # fmt: skip
        ax.set_xlim(0, vm_filt.size)
        ax.set_title(
            f"Initial Filtered R Peak Detection (Threshold {diag.pkthresh}%, "
            f"{diag.maxbpm:g} bpm)",
            fontweight="bold", fontsize=_TITLE_FONT, color=fg,
        )  # fmt: skip
        self._style(ax, fg)
        self._legend(ax, diag.pkthresh, include_filtered=True)

    # -- shared drawing --------------------------------------------------------

    def _draw_overlay(self, ax: Axes, vm: np.ndarray, thresh: float) -> None:
        """Green supra-threshold overlay + the dashed percentile guide line."""
        up = vm.copy()
        up[up < thresh] = np.nan
        ax.plot(up, linewidth=1.5, color=_GREEN)
        ax.axhline(thresh, linestyle="--", color=self.plot_palette.blue_text)

    @staticmethod
    def _draw_windows_and_peaks(
        ax: Axes, trace: np.ndarray, locs: np.ndarray, d: int, marker_src: np.ndarray
    ) -> None:
        """Alternating red/blue refractory windows + filled peak markers."""
        n = marker_src.size
        for i, loc in enumerate(locs):
            color = _RED if i % 2 == 0 else _BLUE
            ax.axvspan(loc - d, loc + d, color=color, alpha=_WINDOW_ALPHA, linewidth=0)
            if 0 <= loc < n:
                ax.scatter(loc, marker_src[loc], color=color)

    @staticmethod
    def _style(ax: Axes, fg: tuple[float, float, float]) -> None:
        for spine in ax.spines.values():
            spine.set_color(fg)
        ax.tick_params(axis="both", colors=fg)

    def _legend(self, ax: Axes, th: int, *, include_filtered: bool) -> None:
        fg = self.plot_palette.vert_lines
        handles: list[object] = []
        if include_filtered:
            handles.append(Line2D([], [], color=_GREY, lw=0.5, label="VM Signal"))
            handles.append(Line2D([], [], color=fg, lw=1.0, label="Filtered VM Signal"))
        handles.append(
            Line2D([], [], color=_GREEN, lw=1.5, label=f"VM Signal > {th} %ile")
        )
        handles.append(
            Line2D(
                [], [], color=self.plot_palette.blue_text, ls="--", label=f"{th} %ile"
            )
        )
        if include_filtered:
            handles.append(
                Line2D(
                    [],
                    [],
                    marker="o",
                    color="none",
                    markerfacecolor="none",
                    markeredgecolor=fg,
                    label="Peaks of Filtered VM Signal",
                )  # fmt: skip
            )
        handles += [
            Line2D([], [], marker="o", ls="none", color=_RED, label="Odd R Peak"),
            Patch(
                facecolor=_RED, alpha=_WINDOW_ALPHA, label="Window Around Odd R Peaks"
            ),
            Line2D([], [], marker="o", ls="none", color=_BLUE, label="Even R Peak"),
            Patch(
                facecolor=_BLUE, alpha=_WINDOW_ALPHA, label="Window Around Even R Peaks"
            ),
            Patch(facecolor=_OVERLAP, label="Window Overlap"),
        ]
        ax.legend(
            handles=handles, loc="center left", bbox_to_anchor=(1.005, 0.5),
            fontsize=8, labelcolor=fg, facecolor=self.plot_palette.fig_bg, edgecolor=fg,
        )  # fmt: skip


__all__ = ["ThresholdCanvas"]
