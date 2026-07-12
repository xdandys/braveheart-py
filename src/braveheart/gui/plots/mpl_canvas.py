"""``MplCanvas`` — the themed base for every embedded 2D plot.

A thin ``FigureCanvasQTAgg`` subclass that owns a bare matplotlib ``Figure`` (the
object-oriented API only — never ``pyplot``, which would spawn a competing figure
manager under Qt), tracks the app :class:`~braveheart.gui.controller.Controller`,
and paints its background from the active :class:`~braveheart.gui.theme.Palette`.

Subclasses build their axes once in ``_build`` and repaint data in ``refresh``;
both a ``state_changed`` (new data) and a ``theme_changed`` (recolor) trigger a
``refresh``. The chart-interaction contract (right-click Save/Pop-Out, pan/zoom,
data cursor) is intentionally *not* here yet — it arrives with the second canvas
type in D1/G1, once there is something to abstract against.

Import order matters: PySide6 is imported before matplotlib so the Agg-Qt backend
binds the already-loaded Qt (see ``tests/gui/conftest.py`` ``QT_API`` guard).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtGui import QColor, QPainter

import matplotlib as mpl  # isort: skip
from matplotlib.backends.backend_qtagg import (  # isort: skip
    FigureCanvasQTAgg,
)
from matplotlib.figure import Figure  # isort: skip

from braveheart.gui.theme import palette_for

# Inward ticks (MATLAB's TickDir='in'): labels sit against the axis line, so traces
# reclaim the margin an outward tick wastes. App-wide default; margins stay per-canvas.
mpl.rcParams["xtick.direction"] = "in"
mpl.rcParams["ytick.direction"] = "in"

if TYPE_CHECKING:
    from PySide6.QtGui import QPaintEvent

    from braveheart.gui.controller import Controller
    from braveheart.gui.theme import Palette

#: How many outer pixels of the canvas to repaint with the background after every
#: draw. Covers matplotlib's fractional-DPI edge gap (< 1 device px); stays well
#: inside the figure's right/bottom margins, so it never touches plot ink.
_EDGE_COVER_PX = 2


class MplCanvas(FigureCanvasQTAgg):
    """A palette-aware matplotlib canvas embedded in a Qt widget.

    Note the plot-signifier palette is exposed as :attr:`plot_palette`, *not*
    ``palette`` — the latter stays ``QWidget.palette()``.
    """

    def __init__(self, controller: Controller) -> None:
        self.controller = controller
        self._figure = Figure()
        self._bg_qcolor = QColor.fromRgbF(*palette_for(controller.state.theme).fig_bg)
        super().__init__(self._figure)  # type: ignore[no-untyped-call]
        self._build()
        # Redraw on new data; recolor on theme toggle.
        controller.state_changed.connect(self.refresh)
        controller.theme_changed.connect(self.retheme)

    # -- palette ---------------------------------------------------------------

    @property
    def plot_palette(self) -> Palette:
        """The plot-signifier palette for the controller's active theme."""
        return palette_for(self.controller.state.theme)

    def _apply_bg(self) -> None:
        """Paint the figure and every axes with the theme background."""
        bg = self.plot_palette.fig_bg
        self._figure.set_facecolor(bg)
        self._figure.set_edgecolor(bg)
        for ax in self._figure.axes:
            ax.set_facecolor(bg)
        self._bg_qcolor = QColor.fromRgbF(*bg)

    def paintEvent(self, event: QPaintEvent) -> None:
        """Draw the figure, then cover matplotlib's fractional-DPI edge gap.

        On a display with fractional scaling, the Agg buffer can be a hair narrower
        than the widget, so matplotlib never paints the last device column/row and
        it shows stale backing-store pixels (a shifting, multicolor strip). Painting
        the thin outer margin with the plot background after the figure draws hides
        it; the margin holds no plot ink, so nothing real is overwritten.
        """
        super().paintEvent(event)  # type: ignore[no-untyped-call]
        w, h, e = self.width(), self.height(), _EDGE_COVER_PX
        painter = QPainter(self)
        painter.fillRect(w - e, 0, e, h, self._bg_qcolor)
        painter.fillRect(0, h - e, w, e, self._bg_qcolor)
        painter.end()

    # -- subclass hooks --------------------------------------------------------

    def _build(self) -> None:
        """Create the axes once (subclasses override)."""

    def refresh(self) -> None:
        """Repaint from ``controller.state`` (subclasses override)."""

    def retheme(self) -> None:
        """Recolor for the active theme; a full ``refresh`` is the simplest path."""
        self.refresh()


__all__ = ["MplCanvas"]
