"""PVC Data diagnostic popup (``PORTING-GUI.md`` H1).

Port of ``pvc_data_visualization.m``, launched by the Section-9 **PVC Data** button. A
13-row stack: for each of the X/Y/Z leads, three rows — the reference beat's normalized
cross-correlation and normalized-RMSE values as text grids (each beat's value bolded red
when it crosses the PVC threshold) and a PVC-marker bar — then a final ≥2-of-3-lead
consensus marker bar.

Pure view logic — the per-lead reference rows and markers come from the golden
``com_or_rpeak`` + ``pvc_stats`` via the controller's
:meth:`~braveheart.gui.controller.Controller.pvc_diagnostics`; the canvas only lays them
out. The right-click Save-.png / Pop-Out contract is inherited from :class:`MplCanvas`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from braveheart.gui.plots.mpl_canvas import MplCanvas

if TYPE_CHECKING:
    from matplotlib.axes import Axes

    from braveheart.gui.diagnostics import PvcLeadStats

_RED = (1.0, 0.0, 0.0)
_TITLE_FONT = 9
_TEXT_FONT = 9  # per-beat value numbers
_FLAG_FONT = 10  # flagged (bold-red) values print a little larger so they stand out


class PvcDataCanvas(MplCanvas):
    """PVC cross-correlation / RMSE / marker board (``pvc_data_visualization.m``)."""

    _FIG_INCHES = (9.0, 10.0)
    _WINDOW_SIZE = (900, 1000)

    def preferred_window_size(self) -> tuple[int, int]:
        return self._WINDOW_SIZE

    def window_title(self) -> str:
        return f"{self.export_name()} — PVC Cross-Correlation & RMSE"

    def export_name(self) -> str:
        return f"{super().export_name()}_pvc_data"

    def _build(self) -> None:
        self._figure.set_size_inches(*self._FIG_INCHES)
        gs = self._figure.add_gridspec(13, 1, hspace=0.9)
        self._axes = [self._figure.add_subplot(gs[i]) for i in range(13)]
        self._figure.subplots_adjust(left=0.06, right=0.98, top=0.93, bottom=0.03)
        self.refresh()

    def refresh(self) -> None:
        self._apply_bg()
        for ax in self._axes:
            ax.clear()
            ax.set_facecolor(self.plot_palette.fig_bg)

        diag = self.controller.pvc_diagnostics()
        if diag is None:
            for ax in self._axes:
                ax.axis("off")
            self.draw()  # type: ignore[no-untyped-call]
            return

        fg = self.plot_palette.vert_lines
        corr_pct = round(100 * diag.corr_thresh)
        rmse = round(diag.rmse_thresh, 2)
        self._figure.suptitle(
            f"Normalized X-Correlation (Threshold = {corr_pct:3.1f}%)"
            f" & Normalized RMSE (Threshold = {rmse:0.2f})",
            fontweight="bold", fontsize=_TITLE_FONT + 1, color=fg,
        )  # fmt: skip

        n = diag.n_beats
        for k, lead in enumerate(diag.leads):
            base = 4 * k
            self._text_grid(
                self._axes[base], lead, lead.corr_row * 100.0,
                lead.corr_row > diag.corr_thresh, 1, n,
                f"Normalized Cross Correlation (Beat {lead.ind} Reference)", fg,
            )  # fmt: skip
            self._text_grid(
                self._axes[base + 1], lead, lead.rmse_row,
                lead.rmse_row <= diag.rmse_thresh, 2, n,
                f"Normalized RMSE (Beat {lead.ind} Reference)", fg,
            )  # fmt: skip
            self._bar(
                self._axes[base + 2], lead.marker, n,
                f"PVC Markers (Beat {lead.ind} Reference)", fg, ticks=True,
            )  # fmt: skip
            self._axes[base + 3].axis("off")  # spacer row

        self._bar(self._axes[12], diag.final, n, "Final PVC Markers", fg, ticks=True)
        self._axes[12].set_ylabel("PVCs", color=fg, fontsize=_TEXT_FONT)
        self.draw()  # type: ignore[no-untyped-call]

    def _text_grid(
        self,
        ax: Axes,
        lead: PvcLeadStats,
        values: np.ndarray,
        flagged: np.ndarray,
        decimals: int,
        n: int,
        title: str,
        fg: tuple[float, float, float],
    ) -> None:
        for j in range(values.size):
            v = values[j]
            txt = "NaN" if np.isnan(v) else f"{round(float(v), decimals):.{decimals}f}"
            is_flag = bool(flagged[j])
            ax.text(
                j + 1, 0.3, txt, va="bottom", ha="center",
                fontsize=_FLAG_FONT if is_flag else _TEXT_FONT,
                color=_RED if is_flag else fg,
                fontweight="bold" if is_flag else "normal",
            )  # fmt: skip
        ax.set_title(title, fontsize=_TITLE_FONT, color=fg)
        ax.set_ylim(0, 1)
        ax.set_xlim(0, n + 1)
        ax.set_ylabel(lead.name, rotation=0, ha="right", va="center", color=fg)
        ax.set_xticks(np.arange(1, n + 1))
        ax.set_xticklabels([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_color(fg)

    def _bar(
        self,
        ax: Axes,
        marker: np.ndarray,
        n: int,
        title: str,
        fg: tuple[float, float, float],
        ticks: bool,  # noqa: FBT001
    ) -> None:
        x = np.arange(1, marker.size + 1)
        ax.bar(x, marker, color=_RED)
        ax.set_title(title, fontsize=_TITLE_FONT, color=fg)
        ax.set_ylim(0, 1)
        ax.set_xlim(0, n + 1)
        ax.set_xticks(x)
        ax.set_xticklabels([str(i) for i in x] if ticks else [], fontsize=_TEXT_FONT)
        ax.set_yticks([])
        ax.tick_params(axis="x", colors=fg)
        for spine in ax.spines.values():
            spine.set_color(fg)


__all__ = ["PvcDataCanvas"]
