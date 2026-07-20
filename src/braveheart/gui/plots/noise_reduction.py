"""Noise Reduction diagnostic popup (``PORTING-GUI.md`` H1).

Port of ``noise_reduction_figure.m``, launched by the Section-1 **Filtering** button.
MATLAB builds two figures, ported here as two canvases opened together:

* :class:`NoiseReductionCanvas` — the raw (black) vs. filtered (red) 12-lead overlay,
  leads stacked at fixed offsets, with the blue-dashed baseline-wander trend when the
  highpass filter is on.
* :class:`NoiseBarsCanvas` — the HF (signal-to-noise) and LF (baseline-wander) pass/fail
  bar charts, one green/red cell per lead with the estimate printed over it.

Pure view logic — the traces, noise matrices and the wander trend all come from the
controller's :meth:`~braveheart.gui.controller.Controller.noise_diagnostics` (golden
``noise_test`` + ``baseline_wander_trend``); the canvases only lay them out. The
right-click Save-.png / Pop-Out contract is inherited from :class:`MplCanvas`.
"""

from __future__ import annotations

import numpy as np
from matplotlib.lines import Line2D

from braveheart.gui.plots.mpl_canvas import MplCanvas

# Display gain shared by raw/filtered/wander (noise_reduction_figure.m: scale=10).
_SCALE = 10.0
_RED = (1.0, 0.0, 0.0)

# The 12-lead overlay stacking, bottom → top: (ECG12 lead key, offset multiple of k).
# The label is the key itself (matching MATLAB's V6…I text labels).
_STACK: tuple[tuple[str, int], ...] = (
    ("V6", 1), ("V5", 2), ("V4", 3), ("V3", 4), ("V2", 5), ("V1", 6),
    ("avF", 7), ("avL", 8), ("avR", 9), ("III", 10), ("II", 11), ("I", 12),
)  # fmt: skip

# Bar-chart lead labels, aligned to NOISE_LEAD_ORDER (MATLAB L1/L2/L3 = I/II/III).
_BAR_LABELS: tuple[str, ...] = (
    "L1", "L2", "L3", "avR", "avL", "avF", "V1", "V2", "V3", "V4", "V5", "V6",
)  # fmt: skip

_LABEL_COLOR = (0.0, 0.0, 0.0)  # black over the bright bars, both themes (MATLAB 'k')


class NoiseReductionCanvas(MplCanvas):
    """Raw-vs-filtered 12-lead overlay (``noise_reduction_figure.m`` figure A)."""

    _FIG_INCHES = (13.0, 9.0)
    _WINDOW_SIZE = (1400, 950)

    def preferred_window_size(self) -> tuple[int, int]:
        return self._WINDOW_SIZE

    def window_title(self) -> str:
        return f"{self.export_name()} — Noise Reduction"

    def export_name(self) -> str:
        return f"{super().export_name()}_noise_reduction"

    def _build(self) -> None:
        self._figure.set_size_inches(*self._FIG_INCHES)
        self._ax = self._figure.add_subplot(111)
        self._figure.subplots_adjust(left=0.03, right=0.99, top=0.95, bottom=0.02)
        self.refresh()

    def refresh(self) -> None:
        self._apply_bg()
        ax = self._ax
        ax.clear()
        ax.set_facecolor(self.plot_palette.fig_bg)
        ax.axis("off")

        diag = self.controller.noise_diagnostics()
        if diag is None:
            self.draw()  # type: ignore[no-untyped-call]
            return

        fg = self.plot_palette.vert_lines
        # k = max lead peak-to-peak span (scaled), the inter-lead spacing.
        spans = [
            float(np.nanmax(s) + abs(np.nanmin(s)))
            for lead, _ in _STACK
            for s in (diag.raw[lead] * _SCALE,)
        ]
        k = round(max(spans))

        length = 0
        h_raw = h_filt = h_wander = None
        for lead, mult in _STACK:
            offset = mult * k
            raw = diag.raw[lead] * _SCALE + offset
            filt = diag.filtered[lead] * _SCALE + offset
            length = max(length, raw.size)
            (h_raw,) = ax.plot(raw, color=fg, linewidth=1.0)
            (h_filt,) = ax.plot(filt, color=_RED, linewidth=1.0)
            if diag.wander is not None:
                trend = diag.wander[lead] * _SCALE + offset
                (h_wander,) = ax.plot(
                    trend,
                    color=self.plot_palette.blue_text,
                    linestyle="--",
                    linewidth=1.0,
                )
            ax.text(-250, offset, lead, va="center", ha="right", color=fg)

        ax.set_xlim(-300, length)
        ax.set_ylim(0, 13 * k)
        ax.set_title(self.export_name().removesuffix("_noise_reduction"), color=fg)
        handles = [
            Line2D([], [], color=fg, lw=1.0, label="Original"),
            Line2D([], [], color=_RED, lw=1.0, label="Filtered"),
        ]
        if h_wander is not None:
            handles.append(
                Line2D(
                    [],
                    [],
                    color=self.plot_palette.blue_text,
                    ls="--",
                    lw=1.0,
                    label="Baseline Wander",
                )  # fmt: skip
            )
        ax.legend(
            handles=handles, loc="upper right", labelcolor=fg,
            facecolor=self.plot_palette.fig_bg, edgecolor=fg,
        )  # fmt: skip
        self.draw()  # type: ignore[no-untyped-call]


class NoiseBarsCanvas(MplCanvas):
    """HF/LF noise pass-fail bars (``noise_reduction_figure.m`` figure B)."""

    _FIG_INCHES = (9.0, 4.0)
    _WINDOW_SIZE = (900, 400)

    def preferred_window_size(self) -> tuple[int, int]:
        return self._WINDOW_SIZE

    def window_title(self) -> str:
        return f"{self.export_name()} — ECG Noise/Wander Estimates"

    def export_name(self) -> str:
        return f"{super().export_name()}_noise_estimates"

    def _build(self) -> None:
        self._figure.set_size_inches(*self._FIG_INCHES)
        gs = self._figure.add_gridspec(2, 1, hspace=0.6)
        self._ax_hf = self._figure.add_subplot(gs[0])
        self._ax_lf = self._figure.add_subplot(gs[1])
        self._figure.subplots_adjust(left=0.03, right=0.99, top=0.9, bottom=0.04)
        self.refresh()

    def refresh(self) -> None:
        self._apply_bg()
        for ax in (self._ax_hf, self._ax_lf):
            ax.clear()
            ax.set_facecolor(self.plot_palette.fig_bg)

        diag = self.controller.noise_diagnostics()
        if diag is None:
            for ax in (self._ax_hf, self._ax_lf):
                ax.axis("off")
            self.draw()  # type: ignore[no-untyped-call]
            return

        self._draw_bars(
            self._ax_hf,
            diag.hf_noise_matrix,
            [str(int(round(v))) for v in diag.sig_noise_ratio],
            f"ECG Signal to Noise Ratio Estimates (Cutoff < {diag.hf_thresh:g})",
        )
        self._draw_bars(
            self._ax_lf,
            diag.lf_noise_matrix,
            [f"{round(float(v) * 1000, 2):g}" for v in diag.lf_noise_var],
            "ECG Baseline Wander Noise Estimates "
            f"(Cutoff > {diag.lf_thresh * 1000:1.2f} µV)",
        )
        self.draw()  # type: ignore[no-untyped-call]

    def _draw_bars(
        self, ax: object, matrix: np.ndarray, values: list[str], title: str
    ) -> None:
        from matplotlib.axes import Axes

        assert isinstance(ax, Axes)
        good = self.plot_palette.quality_good
        bad = self.plot_palette.quality_bad
        fg = self.plot_palette.vert_lines
        n = len(_BAR_LABELS)
        for i in range(n):
            passed = float(matrix[i]) == 0.0
            x = i + 1
            ax.bar(x, 1.0, color=good if passed else bad)
            ax.text(
                x, 0.4, _BAR_LABELS[i], va="bottom", ha="center",
                fontweight="bold", color=_LABEL_COLOR,
            )  # fmt: skip
            ax.text(x, 0.7, values[i], va="bottom", ha="center", color=_LABEL_COLOR)
        ax.set_title(title, color=fg)
        ax.set_ylim(0, 1)
        ax.set_xlim(0, n + 1)
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_color(fg)


__all__ = ["NoiseReductionCanvas", "NoiseBarsCanvas"]
