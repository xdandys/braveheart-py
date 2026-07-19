"""F5: draggable fiducial lines in the Selected-Beat Viewer.

Ports ``draggable.m`` + ``update_drag_*`` (``braveheart_gui.m:1099-1102``): dragging a
fiducial line horizontally snaps it to an integer sample within ``[Qon-50, Toff+50]``
and, on release, writes that sample into the matching Beat-Selection textbox column.
The drag never touches ``state.beats`` — the F2 Update button commits + recomputes (the
deliberate drag→textbox→Update decoupling).

F1 built the viewer as a matplotlib ``MplCanvas`` (not ``pg.InfiniteLine``), so the drag
is matplotlib mouse events; the handlers read only ``inaxes``/``xdata``/``button``, so a
drag is driven here with lightweight ``SimpleNamespace`` stand-in events (no renderer).

``example2.xml`` fixture (10 beats), Auto boxes off so all beats stay selectable.
"""

from __future__ import annotations

import dataclasses
from types import SimpleNamespace

from braveheart.core import Annoparams
from braveheart.gui.controller import Controller
from braveheart.gui.panels.beat_editor import BeatEditor
from braveheart.gui.plots.selected_beat import SelectedBeatViewer
from tests.golden import MUSE_DIR


def _controller() -> Controller:
    c = Controller()
    c.set_params_provider(
        lambda: dataclasses.replace(Annoparams(), pvc_removal=0, outlier_removal=0)
    )
    c.load(str(MUSE_DIR / "example2.xml"), "muse_xml")
    return c


def _press(viewer: SelectedBeatViewer, x: float) -> None:
    viewer._on_press(SimpleNamespace(inaxes=viewer._ax, xdata=x, button=1))


def _motion(viewer: SelectedBeatViewer, x: float) -> None:
    viewer._on_motion(SimpleNamespace(inaxes=viewer._ax, xdata=x, button=1))


def _release(viewer: SelectedBeatViewer) -> None:
    viewer._on_release(SimpleNamespace(inaxes=viewer._ax, xdata=None, button=1))


def _drag(viewer: SelectedBeatViewer, key: str, to_x: float) -> None:
    """Grab ``key``'s line at its current position and drag it to ``to_x``."""
    start = float(viewer._fid_lines[key].get_xdata()[0])
    _press(viewer, start)
    _motion(viewer, to_x)
    _release(viewer)


# -- snap + clamp --------------------------------------------------------------------


def test_clamp_snap_rounds_and_clamps_to_the_window(qapp: object) -> None:
    c = _controller()
    viewer = SelectedBeatViewer(c)
    c.calculate()
    c.select_beat(0)  # no BeatEditor here, so drive selection directly → _bounds set

    assert viewer._bounds is not None
    lo, hi = viewer._bounds
    mid = round((lo + hi) / 2)  # an integer well inside the window

    assert viewer._clamp_snap(mid + 0.4) == mid  # rounds down
    assert viewer._clamp_snap(mid + 0.6) == mid + 1  # rounds up
    assert viewer._clamp_snap(hi + 1000) == int(round(hi))  # clamps to the right edge
    assert viewer._clamp_snap(lo - 1000) == int(round(lo))  # clamps to the left edge


def test_lines_and_bounds_populated_after_select(qapp: object) -> None:
    c = _controller()
    viewer = SelectedBeatViewer(c)

    assert viewer._fid_lines == {}  # nothing draggable pre-Calculate
    assert viewer._bounds is None

    c.calculate()
    c.select_beat(0)  # no BeatEditor here, so drive selection directly
    # Beat 0 has all four fiducials → all four draggable lines.
    assert set(viewer._fid_lines) == {"qon", "rpk", "qoff", "toff"}
    assert viewer._bounds is not None and viewer._bounds[1] > viewer._bounds[0]


# -- drag emits the snapped sample ---------------------------------------------------


def test_drag_emits_snapped_clamped_sample(qapp: object) -> None:
    c = _controller()
    viewer = SelectedBeatViewer(c)
    c.calculate()
    c.select_beat(0)

    seen: list[tuple[str, int]] = []
    viewer.fiducial_dragged.connect(lambda key, s: seen.append((key, s)))

    lo, hi = viewer._bounds
    target = round((lo + hi) / 2)
    _drag(viewer, "qoff", target + 0.4)
    assert seen == [("qoff", target)]  # snapped to the nearest sample

    seen.clear()
    _drag(viewer, "toff", hi + 500)  # dragged past the right edge → clamped
    assert seen == [("toff", int(round(hi)))]


def test_click_off_a_line_grabs_nothing(qapp: object) -> None:
    c = _controller()
    viewer = SelectedBeatViewer(c)
    c.calculate()
    c.select_beat(0)

    seen: list[tuple[str, int]] = []
    viewer.fiducial_dragged.connect(lambda key, s: seen.append((key, s)))

    lo, hi = viewer._bounds
    # A press far from every line (mid-window, away from the QRS complex) grabs none.
    empty = hi - 1  # near the right padding, well clear of the fiducials
    _press(viewer, empty)
    assert viewer._drag_key is None
    _motion(viewer, empty - 5)
    _release(viewer)
    assert seen == []


# -- write-back to the textbox (F2 seam), commit only via Update ---------------------


def _textbox(editor: BeatEditor) -> list[int]:
    return [int(t) for t in editor.beat_selection_edit.text().split()]


def test_drag_writes_only_its_textbox_column(qapp: object) -> None:
    c = _controller()
    editor = BeatEditor(c)
    viewer = editor.selected_beat_plot
    c.calculate()  # selects beat 0, fills the textbox

    before = _textbox(editor)
    lo, hi = viewer._bounds
    target = round((lo + hi) / 2)
    _drag(viewer, "qoff", target)  # qoff → column index 2

    after = _textbox(editor)
    assert after[2] == target + 1  # 0-based sample → 1-based textbox
    assert after[0] == before[0] and after[1] == before[1] and after[3] == before[3]


def test_drag_out_of_range_clamps_textbox_to_signal_length(qapp: object) -> None:
    c = _controller()
    editor = BeatEditor(c)
    viewer = editor.selected_beat_plot
    c.calculate()

    assert c.state.vcg is not None
    n = len(c.state.vcg.VM)
    lo, hi = viewer._bounds
    _drag(viewer, "toff", hi + 500)  # snaps to round(hi); textbox clamps to [1, n]
    assert _textbox(editor)[3] <= n


def test_drag_does_not_touch_beats_until_update(qapp: object) -> None:
    c = _controller()
    editor = BeatEditor(c)
    viewer = editor.selected_beat_plot
    c.calculate()

    assert c.state.beats is not None
    original = c.state.beats.beatmatrix()[0].copy()

    lo, hi = viewer._bounds
    target = round((lo + hi) / 2)
    _drag(viewer, "qoff", target)  # stages the value in the textbox only

    # The beat set is untouched by the drag alone.
    assert c.state.beats.beatmatrix()[0][2] == original[2]

    editor.update_beat_button.click()  # F2 commit + recompute
    assert c.state.beats is not None
    assert int(c.state.beats.beatmatrix()[0][2]) == target  # committed (0-based)


# -- pop-out window stays a live editor (better than MATLAB) --------------------------


def test_popout_drag_also_updates_the_textbox(qapp: object) -> None:
    """A drag in the popped-out standalone window relays back to the Beat-Selection
    textbox (MATLAB's popped-out figure is dead; the port keeps it editable)."""
    c = _controller()
    editor = BeatEditor(c)
    c.calculate()  # selects beat 0

    twin = editor.selected_beat_plot._make_twin()  # the pop-out canvas (drag-relayed)
    assert isinstance(twin, SelectedBeatViewer)
    assert set(twin._fid_lines) == {"qon", "rpk", "qoff", "toff"}  # live from state

    before = _textbox(editor)
    lo, hi = twin._bounds
    target = round((lo + hi) / 2)
    _drag(twin, "qon", target)  # dragging in the pop-out window

    after = _textbox(editor)
    assert after[0] == target + 1  # the embedded panel's textbox updated
    assert after[1:] == before[1:]
