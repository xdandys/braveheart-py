"""Summary figure — the main one-page report (``PORTING-GUI.md`` G2).

Port of ``summary_figure.m``, launched by the Section-7 **Summary** button. A 7-row
report: the top 3/7 is the median VCG beat (VM + X/Y/Z overlaid) with Qon/Qoff/Tend
vertical markers, ±0.05 mV horizontal lines, and a text block (X/Y/Z cross-correlation,
good-quality probability, QRS, QT); the bottom four rows are full-length X / Y / Z / VM
rhythm strips with R-peak scatter dots and ``PVC``/``Out`` labels at removed-beat
locations.

Pure view logic — every value is read straight from already-golden ``AppState`` data
(``median_vcg`` / ``medianbeat`` / ``vcg`` / ``beats`` / ``correlation_test`` /
``quality``); nothing is recomputed. The **drawing itself** lives in the Qt-free
:mod:`braveheart.pipeline.summary_figure` so the identical figure can be rendered
headlessly per-file during a batch (H5); this canvas only supplies the theme colors
and the current ``AppState``. The right-click Save-.png / Pop-Out contract is inherited
from :class:`MplCanvas`.

This is a *direct* ``MplCanvas`` subclass, **not** an :class:`EcgPaperCanvas`: the
Summary report is a plain multi-panel figure with no ECG-paper grid.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from braveheart.gui.plots.mpl_canvas import MplCanvas
from braveheart.pipeline.summary_figure import (
    SummaryColors,
    build_summary_axes,
    draw_summary,
)

if TYPE_CHECKING:
    from braveheart.gui.theme import Palette


def _colors(palette: Palette) -> SummaryColors:
    """Map the theme :class:`Palette` onto the renderer's color slots."""
    return SummaryColors(
        fg=palette.vert_lines,
        vm=palette.xyz_ecg,
        qrs_end=palette.blue_text,
        bg=palette.fig_bg,
        marker=palette.full_vcg_marker,
    )


class SummaryCanvas(MplCanvas):
    """The Summary report (``summary_figure.m``). Blank until Calculate has run."""

    _WINDOW_SIZE = (1200, 900)

    # export_name inherits MplCanvas's file-stem default (MATLAB saves "<name>.png",
    # no suffix), so no override is needed.

    def preferred_window_size(self) -> tuple[int, int]:
        return self._WINDOW_SIZE

    def window_title(self) -> str:
        stem = self.export_name()
        return f"{stem} — Summary"

    # -- drawing ---------------------------------------------------------------

    def _build(self) -> None:
        # Persistent axes (7-row layout); redrawn in place on refresh so the tests and
        # the pop-out share one axis set. The batch path builds its own via
        # render_summary_figure instead.
        self._ax_top, self._ax_strips = build_summary_axes(self._figure)
        self.refresh()

    def refresh(self) -> None:
        self._apply_bg()
        palette = self.plot_palette
        state = self.controller.state

        for ax in (self._ax_top, *self._ax_strips):
            ax.clear()
            ax.set_facecolor(palette.fig_bg)

        if not state.is_calculated:
            for ax in (self._ax_top, *self._ax_strips):
                ax.axis("off")
            self.draw()  # type: ignore[no-untyped-call]
            return

        assert state.median_vcg is not None  # is_calculated  # noqa: S101
        assert state.medianbeat is not None  # noqa: S101
        assert state.vcg is not None and state.beats is not None  # noqa: S101
        draw_summary(
            self._ax_top,
            self._ax_strips,
            median_vcg=state.median_vcg,
            medianbeat=state.medianbeat,
            vcg=state.vcg,
            beats=state.beats,
            correlation_test=state.correlation_test,
            quality=state.quality,
            title=Path(state.filename).name if state.filename else "",
            colors=_colors(palette),
        )
        self.draw()  # type: ignore[no-untyped-call]


__all__ = ["SummaryCanvas"]
