"""``MplCanvas`` — the themed base for every embedded 2D plot.

A thin ``FigureCanvasQTAgg`` subclass that owns a bare matplotlib ``Figure`` (the
object-oriented API only — never ``pyplot``, which would spawn a competing figure
manager under Qt), tracks the app :class:`~braveheart.gui.controller.Controller`,
and paints its background from the active :class:`~braveheart.gui.theme.Palette`.

Subclasses build their axes once in ``_build`` and repaint data in ``refresh``;
both a ``state_changed`` (new data) and a ``theme_changed`` (recolor) trigger a
``refresh``. The chart-interaction contract's matplotlib half (right-click Save
as .png / Pop Out via :class:`~braveheart.gui.plots.chart_menu.ChartMenuMixin`)
lives here now — E3 brought it forward, mirroring how E1 shipped the GL half, so
every 2D canvas (speed graph, median beats, lead panel) carries it uniformly.

Import order matters: PySide6 is imported before matplotlib so the Agg-Qt backend
binds the already-loaded Qt (see ``tests/gui/conftest.py`` ``QT_API`` guard).
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QVBoxLayout, QWidget

import matplotlib as mpl  # isort: skip
import mplcursors  # isort: skip
from matplotlib.backends.backend_qtagg import (  # type: ignore[attr-defined]  # isort: skip
    FigureCanvasQTAgg,
    NavigationToolbar2QT,
)
from matplotlib.figure import Figure  # isort: skip

from braveheart.gui.plots.chart_menu import ChartMenuMixin
from braveheart.gui.plots.save_png import render_figure_qimage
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


class MplCanvas(ChartMenuMixin, FigureCanvasQTAgg):
    """A palette-aware matplotlib canvas embedded in a Qt widget.

    Note the plot-signifier palette is exposed as :attr:`plot_palette`, *not*
    ``palette`` — the latter stays ``QWidget.palette()``. ``ChartMenuMixin`` comes
    first in the MRO so its ``contextMenuEvent`` (right-click Save/Pop-Out) wins.
    """

    #: Whether a standalone window hosting this canvas attaches an ``mplcursors``
    #: click-to-annotate data cursor. Off for canvases that own the mouse for their
    #: own interaction (e.g. ``SelectedBeatViewer``'s draggable fiducial lines).
    enable_data_cursor: bool = True

    def __init__(self, controller: Controller) -> None:
        self.controller = controller
        self._figure = Figure()
        self._bg_qcolor = QColor.fromRgbF(*palette_for(controller.state.theme).fig_bg)
        self._popped: QWidget | None = None
        # Call the canvas base explicitly: with ChartMenuMixin ahead in the MRO, a bare
        # super().__init__(figure) type-checks against QWidget.__init__.
        FigureCanvasQTAgg.__init__(self, self._figure)  # type: ignore[no-untyped-call]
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
        # Explicit base call: ChartMenuMixin sits ahead of the canvas in the MRO.
        FigureCanvasQTAgg.paintEvent(self, event)  # type: ignore[no-untyped-call]
        w, h, e = self.width(), self.height(), _EDGE_COVER_PX
        painter = QPainter(self)
        painter.fillRect(w - e, 0, e, h, self._bg_qcolor)
        painter.fillRect(0, h - e, w, e, self._bg_qcolor)
        painter.end()

    # -- the chart-interaction contract ----------------------------------------

    def export_name(self) -> str:
        """Default PNG stem = the loaded file's stem; subclasses append a suffix."""
        filename = self.controller.state.filename
        return Path(filename).stem if filename else "figure"

    def export_image(self) -> QImage | None:
        """Re-render the figure at 600 DPI for export (see ``save_png.py``)."""
        image = render_figure_qimage(self._figure)
        return image if not image.isNull() else None

    def pop_out(self) -> None:
        """Reopen this exact canvas type in its own resizable window (same menu)."""
        self._popped = open_figure_window(self._make_twin())

    # -- standalone-window sizing (Section-7 launch + pop-out share this) -------

    def preferred_window_size(self) -> tuple[int, int]:
        """Default standalone-window size; figure subclasses override per figure."""
        return (1000, 600)

    def window_title(self) -> str:
        """Title of the standalone window (defaults to the export stem)."""
        return self.export_name()

    def _make_twin(self) -> MplCanvas:
        """Build the popped-out copy. Subclasses override to seed it with the current
        display toggles (a plain canvas has none, so a fresh instance suffices)."""
        return type(self)(self.controller)

    # -- subclass hooks --------------------------------------------------------

    def _build(self) -> None:
        """Create the axes once (subclasses override)."""

    def refresh(self) -> None:
        """Repaint from ``controller.state`` (subclasses override)."""

    def retheme(self) -> None:
        """Recolor for the active theme; a full ``refresh`` is the simplest path."""
        self.refresh()


class _MplWindow(QWidget):
    """A standalone window hosting a 2D canvas (same right-click menu, bigger surface).

    Used both by ``MplCanvas.pop_out`` and by the Section-7 figure launchers (G1),
    which is why the size + title come from the canvas rather than being hard-coded.

    Above the canvas sits matplotlib's native :class:`NavigationToolbar2QT` (Home /
    Back / Forward / Pan / Zoom / Save / live coordinate readout); its icons recolor
    from the app's Fusion palette automatically, so it themes without extra styling.
    Unless the canvas opts out (``enable_data_cursor``), an ``mplcursors`` cursor pins
    the nearest data point's value on click.
    """

    def __init__(self, canvas: MplCanvas) -> None:
        super().__init__(None, Qt.WindowType.Window)
        self.setWindowTitle(canvas.window_title())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.toolbar = NavigationToolbar2QT(canvas, self)  # type: ignore[no-untyped-call]
        layout.addWidget(self.toolbar)
        layout.addWidget(canvas)
        # preferred_window_size() describes the *canvas* area (it predates the toolbar,
        # tuned per figure), so add the toolbar height on top — else the toolbar steals
        # vertical space and short figures (Normal Ranges, Polar SVG) collide/crop their
        # titles. Compensating here fixes every figure at once, no per-figure edits.
        w, h = canvas.preferred_window_size()
        self.resize(w, h + self.toolbar.sizeHint().height())

        # A click-to-annotate data cursor, unless the canvas drives the mouse itself.
        # The canvas rebuilds its artists on every refresh() (ax.clear()); mplcursors
        # binds to the artists it sees at creation, so re-attach after each redraw.
        # MplCanvas.__init__ wires refresh to state_changed/theme_changed before this
        # window exists, so the slots below (connected later) fire after that refresh.
        self._canvas = canvas
        self.data_cursor: mplcursors.Cursor | None = None
        if canvas.enable_data_cursor:
            self._attach_cursor()
            canvas.controller.state_changed.connect(self._attach_cursor)
            canvas.controller.theme_changed.connect(self._attach_cursor)

    def _attach_cursor(self) -> None:
        """(Re)bind the click-to-annotate cursor to the canvas's current artists."""
        if self.data_cursor is not None:
            self.data_cursor.remove()
        self.data_cursor = mplcursors.cursor(self._canvas.figure)


def open_figure_window(canvas: MplCanvas) -> _MplWindow:
    """Host ``canvas`` in a standalone window at its preferred size and show it.

    The shared launch path for the Section-7 viewers and the right-click Pop Out;
    the caller must retain the returned window (Qt drops a widget with no reference).
    """
    window = _MplWindow(canvas)
    window.show()
    return window


__all__ = ["MplCanvas", "open_figure_window"]
