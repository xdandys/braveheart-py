"""Pacing-spike diagnostic popups (``PORTING-GUI.md`` H7).

The two figures of ``pacer_interpolation_button_Callback`` (``braveheart_gui.m:5999``),
both a 6×2 per-lead grid over the ECG12 fieldname-order leads:

* :class:`PacingDetectionCanvas` — the Pacemaker Spike Detection (Z-cutoff) figure
  (the callback's ``debug`` re-run, ``:6062``): per lead the |mod-Z-score| trace (red,
  left axis) with the dashed Z-cutoff guide, over the raw ECG (black, right axis) with
  blue on/off markers at the detected spike bounds. Shown whenever CWT spike removal is
  on — **independent of interpolation** — so the Z cutoff can be tuned on any ECG.
* :class:`PacingInterpCanvas` — the interpolation overlay (``:6021``): per lead the
  pre-spike signal (red), the cosh-interpolated final signal (black), and the
  interpolated segments (green). Shown only when interpolation is on and pacing found.

Pure view logic — the traces come from the controller's ``pacing_detection_diagnostics``
/ ``pacing_interp_diagnostics`` (the already-golden ``pacing_spike_detection_12L`` /
``find_and_interpolate_pacing_spikes_12L``); the canvases only lay them out. Save-.png /
Pop-Out is inherited from :class:`MplCanvas`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from matplotlib.lines import Line2D

from braveheart.gui.plots.mpl_canvas import MplCanvas

if TYPE_CHECKING:
    from matplotlib.axes import Axes

    from braveheart.gui.diagnostics import (
        PacingDetectionDiagnostics,
        PacingInterpDiagnostics,
    )

_RED = (1.0, 0.0, 0.0)
_GREEN = (0.0, 0.6, 0.0)

# The 6×2 panel order (row-major), = ECG12 fieldname order (avF/avL/avR before V1),
# matching MATLAB's ``fieldnames(prespike)`` after dropping hz/units.
_LEADS: tuple[str, ...] = (
    "I", "II", "III", "avF", "avL", "avR",
    "V1", "V2", "V3", "V4", "V5", "V6",
)  # fmt: skip


class PacingDetectionCanvas(MplCanvas):
    """|Mod-Z| + Z-cutoff over ECG, 6×2 dual-axis grid (Pacemaker Spike Detection)."""

    _FIG_INCHES = (11.0, 10.0)
    _WINDOW_SIZE = (1200, 1000)

    def preferred_window_size(self) -> tuple[int, int]:
        return self._WINDOW_SIZE

    def window_title(self) -> str:
        return f"{self.export_name()} — Pacemaker Spike Detection"

    def export_name(self) -> str:
        return f"{super().export_name()}_pacing_detection"

    def _build(self) -> None:
        self._figure.set_size_inches(*self._FIG_INCHES)
        gs = self._figure.add_gridspec(6, 2, hspace=0.5, wspace=0.14)
        # Left axis (|mod Z|) + a twinned right axis (ECG mV) per lead.
        self._axes = [
            self._figure.add_subplot(gs[i // 2, i % 2]) for i in range(len(_LEADS))
        ]
        self._twins = [ax.twinx() for ax in self._axes]
        # Wide right margin so the outside legend (eastoutside, MATLAB) clears the
        # twin's right-side y-tick labels with a gap, yet still fits without clipping.
        self._figure.subplots_adjust(left=0.05, right=0.72, top=0.93, bottom=0.04)
        self.refresh()

    def refresh(self) -> None:
        self._apply_bg()
        for lg in list(self._figure.legends):
            lg.remove()
        for ax in (*self._axes, *self._twins):
            ax.clear()
            ax.set_facecolor(self.plot_palette.fig_bg)

        diag = self.controller.pacing_detection_diagnostics()
        if diag is None:
            for ax in (*self._axes, *self._twins):
                ax.axis("off")
            self._figure.suptitle("")
            self.draw()  # type: ignore[no-untyped-call]
            return

        fg = self.plot_palette.vert_lines  # MATLAB "black" (right axis)
        blue = self.plot_palette.blue_text
        title = (
            f"Pacemaker Spike Detection — Z Cutoff/%Peak = "
            f"{diag.pacer_zcut:g}/{diag.pacer_zpk:g}%, Max Scale = "
            f"{diag.pacer_maxscale} ({diag.cutfreq:.1f} Hz)"
        )
        self._figure.suptitle(title, fontweight="bold", color=fg)

        has_spikes = False
        for ax_l, ax_r, name in zip(self._axes, self._twins, _LEADS, strict=True):
            has_spikes |= self._draw_detection_panel(ax_l, ax_r, diag, name, fg, blue)

        handles = [
            Line2D([], [], color=fg, lw=1.0, label="ECG Signal"),
            Line2D([], [], color=_RED, lw=1.0, label="|Mod Z Score|"),
            Line2D([], [], color=_RED, lw=1.5, ls="--", label="|Mod Z Score| Cutoff"),
        ]
        if has_spikes:
            handles.append(
                Line2D(
                    [], [], color=blue, lw=0, marker="o", label="On/Off Interpolation"
                )
            )
        # A single legend top-aligned in the right margin, past the twin's y-ticks
        # (MATLAB 'eastoutside'); figure coords so it never overlaps the tiles or clips.
        self._figure.legend(
            handles=handles, loc="upper left", bbox_to_anchor=(0.78, 0.92), fontsize=10,
            labelcolor=fg, facecolor=self.plot_palette.fig_bg, edgecolor=fg,
        )  # fmt: skip
        self.draw()  # type: ignore[no-untyped-call]

    def _draw_detection_panel(
        self,
        ax_l: Axes,
        ax_r: Axes,
        diag: PacingDetectionDiagnostics,
        name: str,
        fg: tuple[float, float, float],
        blue: tuple[float, float, float],
    ) -> bool:
        """Draw one lead; return whether any spike markers were plotted."""
        z = diag.z[name]
        ecg = diag.ecg[name]
        length = ecg.size

        # Left axis: |mod Z| (red) + the dashed Z-cutoff guide; ylim [0, 1.1*max].
        ax_l.plot(z, color=_RED, linewidth=1.0)
        ax_l.plot(
            [0, length], [diag.pacer_zcut, diag.pacer_zcut],
            color=_RED, linestyle="--", linewidth=1.5,
        )  # fmt: skip
        zmax = float(np.nanmax(z)) if z.size else 0.0
        top = 1.1 * max(zmax, float(diag.pacer_zcut))
        ax_l.set_ylim(0, top if top > 0 else 1.0)
        ax_l.set_xlim(0, length)
        ax_l.set_title(name, color=fg, fontsize=9)
        ax_l.set_xticks([])
        ax_l.tick_params(axis="y", colors=_RED, labelsize=6)

        # Right axis: raw ECG (black) + blue markers at the spike on/off bounds.
        ax_r.plot(ecg, color=fg, linewidth=0.8)
        idx = [i for i in (*diag.starts[name], *diag.ends[name]) if 0 <= i < length]
        drew = bool(idx)
        if drew:
            ax_r.scatter(idx, ecg[idx], s=20, color=blue, zorder=3)
        ax_r.set_xlim(0, length)
        ax_r.set_xticks([])
        ax_r.tick_params(axis="y", colors=fg, labelsize=6)

        for spine in (*ax_l.spines.values(), *ax_r.spines.values()):
            spine.set_color(fg)
        return drew


class PacingInterpCanvas(MplCanvas):
    """Pre-spike / interpolated / final 6×2 lead grid (pacing-spike interpolation)."""

    _FIG_INCHES = (11.0, 10.0)
    _WINDOW_SIZE = (1200, 1000)

    def preferred_window_size(self) -> tuple[int, int]:
        return self._WINDOW_SIZE

    def window_title(self) -> str:
        return f"{self.export_name()} — Pacing Spike Interpolation"

    def export_name(self) -> str:
        return f"{super().export_name()}_pacing_interp"

    def _build(self) -> None:
        self._figure.set_size_inches(*self._FIG_INCHES)
        gs = self._figure.add_gridspec(6, 2, hspace=0.5, wspace=0.1)
        self._axes = [
            self._figure.add_subplot(gs[i // 2, i % 2]) for i in range(len(_LEADS))
        ]
        # Leave a right margin for the outside legend (eastoutside, MATLAB).
        self._figure.subplots_adjust(left=0.05, right=0.80, top=0.95, bottom=0.04)
        self.refresh()

    def refresh(self) -> None:
        self._apply_bg()
        for lg in list(self._figure.legends):
            lg.remove()
        for ax in self._axes:
            ax.clear()
            ax.set_facecolor(self.plot_palette.fig_bg)

        diag = self.controller.pacing_interp_diagnostics()
        if diag is None:
            for ax in self._axes:
                ax.axis("off")
            self.draw()  # type: ignore[no-untyped-call]
            return

        fg = self.plot_palette.vert_lines  # MATLAB "black" -> theme foreground
        for ax, name in zip(self._axes, _LEADS, strict=True):
            self._draw_panel(ax, diag, name, fg)

        # A single legend top-aligned in the right margin, right of the whole grid
        # (MATLAB 'eastoutside'); figure coords so it never overlaps the tiles or clips.
        self._figure.legend(
            handles=[
                Line2D([], [], color=_RED, lw=1.0, label="Removed Spikes"),
                Line2D([], [], color=fg, lw=1.0, label="Final Signal"),
                Line2D([], [], color=_GREEN, lw=1.5, label="Interpolation"),
            ],
            loc="upper left", bbox_to_anchor=(0.83, 0.94), fontsize=10, labelcolor=fg,
            facecolor=self.plot_palette.fig_bg, edgecolor=fg,
        )  # fmt: skip
        self.draw()  # type: ignore[no-untyped-call]

    def _draw_panel(
        self,
        ax: Axes,
        diag: PacingInterpDiagnostics,
        name: str,
        fg: tuple[float, float, float],
    ) -> None:
        pre = diag.prespike[name]
        post = diag.postspike[name]
        spikes = diag.pacer_spikes[name]
        # Green overlay: the final signal sampled only where a spike was removed.
        only_interp = np.full(post.size, np.nan)
        idx = np.flatnonzero(~np.isnan(spikes))
        only_interp[idx] = post[idx]

        ax.plot(pre, color=_RED, linewidth=0.8)
        ax.plot(post, color=fg, linewidth=0.8)
        ax.plot(only_interp, color=_GREEN, linewidth=1.5)

        paced = bool(diag.lead_ispaced.get(name, 0))
        ax.set_title(
            "Pacing Detected" if paced else "Pacing Not Detected",
            color=_RED if paced else fg,
            fontsize=9,
        )
        ax.set_ylabel(name, color=fg, fontsize=9, rotation=0, ha="right", va="center")
        ax.set_xticks([])
        ax.set_xlim(0, post.size)
        ax.tick_params(axis="y", colors=fg, labelsize=7)
        for spine in ax.spines.values():
            spine.set_color(fg)


__all__ = ["PacingDetectionCanvas", "PacingInterpCanvas"]
