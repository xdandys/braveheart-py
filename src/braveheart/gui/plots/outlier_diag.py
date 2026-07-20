"""Outlier diagnostic popup (``PORTING-GUI.md`` H1).

Port of ``outlier_figure.m``, launched by the Section-9 **Outlier Data** button. Six
stacked bar rows — QR / RT (flagged in red) then RS / JT / QT / Area — each showing the
per-beat outlier flag (a height-1 bar where the modified-Z score of that interval/area
exceeds the cutoff) with the interval value printed over every beat, bolded on the
flagged beats. The title carries the modified-Z cutpoint.

Pure view logic — the ``6 x N`` flag matrix and the interval/area values come from the
controller's :meth:`~braveheart.gui.controller.Controller.outlier_diagnostics` (which
calls the golden ``find_outliers``); the canvas only lays them out. The right-click
Save-.png / Pop-Out contract is inherited from :class:`MplCanvas`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from braveheart.gui.plots.mpl_canvas import MplCanvas

if TYPE_CHECKING:
    from matplotlib.axes import Axes

    from braveheart.gui.diagnostics import OutlierDiagnostics

# The six rows top-to-bottom (outlier_figure.m subplot order): (matrix row index into
# the find_outliers 6xN result, OutlierDiagnostics interval attr, title, red?). Note the
# figure order differs from the matrix's QR/RS/JT/RT/QT/Area order — QR then RT lead.
_ROWS: tuple[tuple[int, str, str, bool], ...] = (
    (0, "qr", "QR Interval Outliers (**)", True),
    (3, "rt", "RT Interval Outliers (**)", True),
    (1, "rs", "RS Interval Outliers", False),
    (2, "jt", "JT Interval Outliers", False),
    (4, "qt", "QT Interval Outliers", False),
    (5, "area", "Area Outliers", False),
)

_RED = (1.0, 0.0, 0.0)
_TEXT_FONT = 8
_TITLE_FONT = 10


def _fmt(v: float) -> str:
    """MATLAB ``num2str`` for an integer-valued sample count (NaN → "NaN")."""
    return "NaN" if np.isnan(v) else str(int(round(v)))


class OutlierCanvas(MplCanvas):
    """The outlier interval/area dashboard (``outlier_figure.m``); blank until Calc."""

    _FIG_INCHES = (9.0, 7.0)
    _WINDOW_SIZE = (960, 720)

    def preferred_window_size(self) -> tuple[int, int]:
        return self._WINDOW_SIZE

    def window_title(self) -> str:
        return f"{self.export_name()} — Outlier Beat Analysis"

    def export_name(self) -> str:
        return f"{super().export_name()}_outliers"

    def _build(self) -> None:
        self._figure.set_size_inches(*self._FIG_INCHES)
        gs = self._figure.add_gridspec(6, 1, hspace=0.7)
        self._axes = [self._figure.add_subplot(gs[i]) for i in range(6)]
        self._figure.subplots_adjust(left=0.04, right=0.99, top=0.92, bottom=0.06)
        self.refresh()

    def refresh(self) -> None:
        self._apply_bg()
        palette = self.plot_palette
        fg = palette.vert_lines
        for ax in self._axes:
            ax.clear()
            ax.set_facecolor(palette.fig_bg)

        diag = self.controller.outlier_diagnostics()
        if diag is None:
            for ax in self._axes:
                ax.axis("off")
            self.draw()  # type: ignore[no-untyped-call]
            return

        self._figure.suptitle(
            "Beat & Intervals (in Samples) for VM Lead "
            f"with Mod Z-Score Cutpoint = {diag.cutpt:2.1f}",
            fontweight="bold",
            fontsize=_TITLE_FONT + 2,
            color=fg,
        )
        for ax, (row, attr, title, is_red) in zip(self._axes, _ROWS, strict=True):
            self._draw_row(ax, diag, row, attr, title, is_red, fg)
        self._axes[-1].set_xlabel("Beat #", color=fg)
        self.draw()  # type: ignore[no-untyped-call]

    def _draw_row(
        self,
        ax: Axes,
        diag: OutlierDiagnostics,
        row: int,
        attr: str,
        title: str,
        is_red: bool,  # noqa: FBT001
        fg: tuple[float, float, float],
    ) -> None:
        flags = np.asarray(diag.outlier_matrix[row], dtype=float)
        values = getattr(diag, attr)
        n = flags.size
        beats = np.arange(1, n + 1)
        bar_color = _RED if is_red else fg
        ax.bar(beats, flags, color=bar_color)

        for i in range(n):
            flagged = flags[i] != 0
            # On a flagged black/fg bar the value must contrast against the bar, so it
            # flips to the background color (= MATLAB's white-on-black). Red-bar rows
            # keep the foreground color throughout (MATLAB never whitens those).
            if flagged and not is_red:
                color = self.plot_palette.fig_bg
            else:
                color = fg
            ax.text(
                beats[i], 0.3, _fmt(values[i]), va="bottom", ha="center",
                fontsize=_TEXT_FONT, color=color,
                fontweight="bold" if flagged else "normal",
            )  # fmt: skip

        ax.set_title(title, color=fg, fontsize=_TITLE_FONT)
        ax.set_ylim(0, 1)
        ax.set_xlim(0, n + 1)
        ax.set_xticks(beats)
        ax.set_yticks([0, 1])
        ax.set_yticklabels([])
        for spine in ax.spines.values():
            spine.set_color(fg)
        ax.tick_params(axis="both", colors=fg)


__all__ = ["OutlierCanvas"]
