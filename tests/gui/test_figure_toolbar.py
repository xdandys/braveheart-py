"""The native navigation toolbar + mplcursors data cursor on standalone figure windows.

Every 2D figure opened in its own window (right-click *Pop Out* or a Section-7 / figure-
bar launcher) is hosted by ``_MplWindow`` via ``open_figure_window``. It carries a full
matplotlib ``NavigationToolbar2QT`` and — unless the canvas opts out via
``enable_data_cursor`` — an ``mplcursors`` click-to-annotate cursor.
``SelectedBeatViewer`` opts out: it hand-drags fiducial lines, which the always-on
cursor would collide with.
"""

from __future__ import annotations

import mplcursors
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT

from braveheart.gui.controller import Controller
from braveheart.gui.plots.mpl_canvas import MplCanvas, open_figure_window
from braveheart.gui.plots.selected_beat import SelectedBeatViewer
from braveheart.gui.plots.summary import SummaryCanvas
from tests.golden import MUSE_DIR

_ECG = "example2.xml"  # the ECG the MATLAB GUI references were captured on


def _calculated() -> Controller:
    c = Controller()
    c.load(str(MUSE_DIR / _ECG), "muse_xml")
    c.calculate()
    return c


def test_default_canvas_enables_the_data_cursor() -> None:
    """The opt-out flag defaults on, so ordinary canvases get a cursor."""
    assert MplCanvas.enable_data_cursor is True
    assert SummaryCanvas.enable_data_cursor is True


def test_figure_window_carries_the_native_toolbar(qapp: object) -> None:
    """A standalone figure window hosts a full ``NavigationToolbar2QT``."""
    window = open_figure_window(SummaryCanvas(_calculated()))
    assert isinstance(window.toolbar, NavigationToolbar2QT)


def test_figure_window_attaches_a_data_cursor(qapp: object) -> None:
    """A cursor-enabled canvas gets a live ``mplcursors`` cursor in its window."""
    window = open_figure_window(SummaryCanvas(_calculated()))
    assert isinstance(window.data_cursor, mplcursors.Cursor)


def test_selected_beat_viewer_opts_out_of_the_cursor(qapp: object) -> None:
    """The fiducial-dragging viewer keeps the toolbar but suppresses the cursor."""
    assert SelectedBeatViewer.enable_data_cursor is False
    window = open_figure_window(SelectedBeatViewer(_calculated()))
    assert isinstance(window.toolbar, NavigationToolbar2QT)
    assert window.data_cursor is None


def test_cursor_reattaches_after_a_refresh(qapp: object) -> None:
    """A refresh rebuilds the canvas artists; the cursor must rebind to the new set."""
    controller = _calculated()
    window = open_figure_window(SummaryCanvas(controller))
    first = window.data_cursor
    controller.state_changed.emit()  # forces a canvas refresh() → artists replaced
    assert isinstance(window.data_cursor, mplcursors.Cursor)
    assert window.data_cursor is not first
