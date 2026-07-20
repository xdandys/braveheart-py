"""Offsets diagnostic popup (``PORTING-GUI.md`` H1).

Port of ``median_offset_measure_GUI.m``, launched by the Section-1 **Offsets** button.
MATLAB builds two figures, ported here as two canvases opened together:

* :class:`OffsetCorrectionCanvas` — an 8×2 grid of the 12 ECG leads + X/Y/Z/VM, each
  overlaying the raw (uncorrected) trace on the baseline-corrected trace with a zero
  line, so the DC baseline shift is visible per lead.
* :class:`OffsetVmCanvas` — a single wide VM panel with the same raw/corrected overlay
  plus a dashed 0.05 mV reference line.

Pure view logic — the traces come from the controller's
:meth:`~braveheart.gui.controller.Controller.offset_diagnostics` (the only recompute is
the golden ``VCG.from_ecg`` for the uncorrected VCG); the canvases only lay them out.
The right-click Save-.png / Pop-Out contract is inherited from :class:`MplCanvas`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from matplotlib.lines import Line2D

from braveheart.gui.plots.mpl_canvas import MplCanvas

if TYPE_CHECKING:
    from matplotlib.axes import Axes

    from braveheart.gui.diagnostics import OffsetDiagnostics

_RED = (1.0, 0.0, 0.0)

# The 8×2 panel order (row-major, = MATLAB subplot(8,2,i)): 12 ECG leads then X/Y/Z/VM.
_ECG_LEADS: tuple[str, ...] = (
    "I", "II", "III", "avR", "avF", "avL",
    "V1", "V2", "V3", "V4", "V5", "V6",
)  # fmt: skip
_VCG_LEADS: tuple[str, ...] = ("X", "Y", "Z", "VM")
_PANELS: tuple[str, ...] = _ECG_LEADS + _VCG_LEADS


def _ylim(raw: np.ndarray, corr: np.ndarray) -> tuple[float, float]:
    """Combined min/max of both traces, with a ±0.01 fallback for a flat lead."""
    both = np.concatenate([raw, corr])
    both = both[np.isfinite(both)]
    if both.size == 0:
        return -0.01, 0.01
    lo, hi = float(both.min()), float(both.max())
    if lo == hi:
        return lo - 0.01, hi + 0.01
    return lo, hi


class OffsetCorrectionCanvas(MplCanvas):
    """Raw-vs-corrected 12-lead + VCG grid (``median_offset_measure_GUI.m`` fig A)."""

    _FIG_INCHES = (13.0, 10.0)
    _WINDOW_SIZE = (1400, 1000)

    def preferred_window_size(self) -> tuple[int, int]:
        return self._WINDOW_SIZE

    def window_title(self) -> str:
        return f"{self.export_name()} — Lead Baseline Offset Correction"

    def export_name(self) -> str:
        return f"{super().export_name()}_offsets"

    def _build(self) -> None:
        self._figure.set_size_inches(*self._FIG_INCHES)
        gs = self._figure.add_gridspec(8, 2, hspace=0.55, wspace=0.12)
        self._axes = [
            self._figure.add_subplot(gs[i // 2, i % 2]) for i in range(len(_PANELS))
        ]
        self._figure.subplots_adjust(left=0.05, right=0.99, top=0.94, bottom=0.04)
        self.refresh()

    def refresh(self) -> None:
        self._apply_bg()
        for ax in self._axes:
            ax.clear()
            ax.set_facecolor(self.plot_palette.fig_bg)

        diag = self.controller.offset_diagnostics()
        if diag is None:
            for ax in self._axes:
                ax.axis("off")
            self.draw()  # type: ignore[no-untyped-call]
            return

        fg = self.plot_palette.vert_lines
        blue = self.plot_palette.blue_text
        title = "Results of Filtering and Baseline Correction"
        if not diag.baseline_on:
            title += "  (Baseline Correction Off)"
        self._figure.suptitle(title, fontweight="bold", color=fg)

        for ax, name in zip(self._axes, _PANELS, strict=True):
            raw, corr = self._lead(diag, name)
            self._draw_panel(ax, name, raw, corr, fg, blue)

        # Legend on the first ECG panel and the VM panel (= MATLAB panels 1 and 16).
        self._axes[0].legend(
            handles=[
                Line2D([], [], color=fg, lw=1.0, label="Original"),
                Line2D([], [], color=_RED, lw=1.0, label="Corrected"),
                Line2D([], [], color=blue, lw=1.0, label="Zero Line"),
            ],
            loc="upper right", fontsize=7, labelcolor=fg,
            facecolor=self.plot_palette.fig_bg, edgecolor=fg,
        )  # fmt: skip
        self._axes[-1].legend(
            handles=[
                Line2D([], [], color=fg, lw=1.0, label="Uncorrected VM"),
                Line2D([], [], color=_RED, lw=1.0, label="Corrected VM"),
            ],
            loc="upper right", fontsize=7, labelcolor=fg,
            facecolor=self.plot_palette.fig_bg, edgecolor=fg,
        )  # fmt: skip
        self.draw()  # type: ignore[no-untyped-call]

    @staticmethod
    def _lead(diag: OffsetDiagnostics, name: str) -> tuple[np.ndarray, np.ndarray]:
        if name in _VCG_LEADS:
            return diag.raw_vcg[name], diag.corr_vcg[name]
        return diag.raw_12l[name], diag.corr_12l[name]

    def _draw_panel(
        self,
        ax: Axes,
        name: str,
        raw: np.ndarray,
        corr: np.ndarray,
        fg: tuple[float, float, float],
        blue: tuple[float, float, float],
    ) -> None:
        ax.plot(raw, color=fg, linewidth=0.8)
        ax.plot(corr, color=_RED, linewidth=0.8)
        length = max(raw.size, corr.size)
        ax.plot([0, length], [0, 0], color=blue, linewidth=0.8)
        ax.set_ylim(*_ylim(raw, corr))
        ax.set_xlim(0, length)
        ax.set_ylabel(name, color=fg, fontsize=9, rotation=0, ha="right", va="center")
        ax.set_xticks([])
        ax.tick_params(axis="y", colors=fg, labelsize=7)
        for spine in ax.spines.values():
            spine.set_color(fg)


class OffsetVmCanvas(MplCanvas):
    """Raw-vs-corrected VM + 0.05 mV line (``median_offset_measure_GUI.m`` fig B)."""

    _FIG_INCHES = (14.0, 4.0)
    _WINDOW_SIZE = (1500, 440)

    def preferred_window_size(self) -> tuple[int, int]:
        return self._WINDOW_SIZE

    def window_title(self) -> str:
        return f"{self.export_name()} — Baseline Offset Correction on VM"

    def export_name(self) -> str:
        return f"{super().export_name()}_offsets_vm"

    def _build(self) -> None:
        self._figure.set_size_inches(*self._FIG_INCHES)
        self._ax = self._figure.add_subplot(111)
        self._figure.subplots_adjust(left=0.05, right=0.99, top=0.9, bottom=0.14)
        self.refresh()

    def refresh(self) -> None:
        self._apply_bg()
        ax = self._ax
        ax.clear()
        ax.set_facecolor(self.plot_palette.fig_bg)

        diag = self.controller.offset_diagnostics()
        if diag is None:
            ax.axis("off")
            self.draw()  # type: ignore[no-untyped-call]
            return

        fg = self.plot_palette.vert_lines
        blue = self.plot_palette.blue_text
        raw = diag.raw_vcg["VM"]
        corr = diag.corr_vcg["VM"]
        length = max(raw.size, corr.size)
        ax.plot(raw, color=fg, linewidth=0.8, label="Uncorrected VM")
        ax.plot(corr, color=_RED, linewidth=0.8, label="Corrected VM")
        ax.plot([0, length], [0.05, 0.05], color=blue, linewidth=0.8,
                linestyle="--", label="0.05 mV")  # fmt: skip
        ax.plot([0, length], [0, 0], color=blue, linewidth=0.8)
        ax.set_xlim(0, length)
        ax.set_xlabel("Samples", color=fg)
        ax.set_ylabel("VM (mV)", color=fg)
        title = "Results of Filtering and Baseline Correction on VM Lead"
        if not diag.baseline_on:
            title += "  (Baseline Correction Off)"
        ax.set_title(title, fontweight="bold", color=fg)
        ax.tick_params(axis="both", colors=fg)
        for spine in ax.spines.values():
            spine.set_color(fg)
        ax.legend(
            loc="upper right", labelcolor=fg,
            facecolor=self.plot_palette.fig_bg, edgecolor=fg,
        )  # fmt: skip
        self.draw()  # type: ignore[no-untyped-call]


__all__ = ["OffsetCorrectionCanvas", "OffsetVmCanvas"]
