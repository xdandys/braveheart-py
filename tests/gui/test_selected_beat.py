"""F1: beat selection + the Selected-Beat Viewer (the read path of
``activebeats_list_Callback``).

Selection is controller-owned: the list drives ``Controller.select_beat`` and the
``selection_changed`` signal drives the textbox, the list row, and the highlight
redraws. These tests pin the controller clamp/emit contract, the default-to-first-beat
behaviour on Calculate, Prev/Next walking + clamping, the re-clamp after a removal
shrinks the beat set, and that the viewer canvas actually renders a windowed trace once
a beat is selected.

``example2.xml`` is the fixture (10 beats; beat 10 is a PVC, beats 5/9/10 outliers),
loaded with the Auto boxes off so nothing is removed and all 10 beats stay selectable.
"""

from __future__ import annotations

import dataclasses

from braveheart.core import Annoparams
from braveheart.gui.controller import Controller
from braveheart.gui.panels.beat_editor import BeatEditor
from tests.golden import MUSE_DIR


def _controller(*, auto_removal: bool = False) -> Controller:
    removal = 1 if auto_removal else 0
    c = Controller()
    c.set_params_provider(
        lambda: dataclasses.replace(
            Annoparams(), pvc_removal=removal, outlier_removal=removal
        )
    )
    c.load(str(MUSE_DIR / "example2.xml"), "muse_xml")
    return c


def _expected_textbox(c: Controller, index: int) -> str:
    """The 1-based ``[Qon Rpk Qoff Toff]`` string the textbox should show for a beat."""
    assert c.state.beats is not None
    row = c.state.beats.beatmatrix()[index]
    return " ".join(str(int(v) + 1) for v in row)


# -- controller: clamp + emit contract -----------------------------------------------


def test_select_beat_clamps_and_emits_only_on_change(qapp: object) -> None:
    c = _controller()
    c.calculate()
    assert c.state.beats is not None and c.state.beats.length() == 10

    emissions = []
    c.selection_changed.connect(lambda: emissions.append(c.state.selection))

    c.select_beat(5)
    assert c.state.selection == 5
    c.select_beat(5)  # unchanged → no emit
    assert emissions == [5]

    c.select_beat(100)  # clamps to the last beat
    assert c.state.selection == 9
    c.select_beat(-3)  # clamps to the first beat
    assert c.state.selection == 0
    assert emissions == [5, 9, 0]


def test_select_beat_is_inert_before_calculate(qapp: object) -> None:
    c = _controller()  # loaded, but no beats yet
    emissions = []
    c.selection_changed.connect(lambda: emissions.append(1))
    c.select_beat(3)
    assert c.state.selection is None
    assert emissions == []


# -- BeatEditor: default selection + textbox -----------------------------------------


def test_calculate_selects_first_beat_and_fills_textbox(qapp: object) -> None:
    c = _controller()
    editor = BeatEditor(c)
    c.calculate()

    assert c.state.selection == 0
    assert editor.beat_list.currentRow() == 0
    assert editor.beat_selection_edit.text() == _expected_textbox(c, 0)


def test_clicking_a_list_row_selects_that_beat(qapp: object) -> None:
    c = _controller()
    editor = BeatEditor(c)
    c.calculate()

    editor.beat_list.setCurrentRow(4)  # simulates a user click
    assert c.state.selection == 4
    assert editor.beat_selection_edit.text() == _expected_textbox(c, 4)


# -- Prev/Next walk + clamp ----------------------------------------------------------


def test_prev_next_walk_and_clamp_at_the_ends(qapp: object) -> None:
    c = _controller()
    editor = BeatEditor(c)
    c.calculate()  # selection 0

    editor.next_button.click()
    assert c.state.selection == 1
    assert editor.beat_selection_edit.text() == _expected_textbox(c, 1)

    editor.prev_button.click()
    assert c.state.selection == 0
    editor.prev_button.click()  # already at the first beat → stays
    assert c.state.selection == 0

    for _ in range(20):  # walk past the end
        editor.next_button.click()
    assert c.state.selection == 9
    assert editor.beat_list.currentRow() == 9


# -- selection survives a removal ----------------------------------------------------


def test_selection_resets_to_first_beat_after_removal(qapp: object) -> None:
    """F4 stale-selection guard: a batch removal lands on beat 1 (MATLAB
    ``active_beat_number = 1``), and the list row + textbox follow it."""
    c = _controller()
    editor = BeatEditor(c)
    c.calculate()
    c.select_beat(9)  # the last beat (the PVC)
    assert c.state.selection == 9

    c.remove_pvcs()  # drops beat 10 → 9 beats (indices 0..8)
    assert c.state.beats is not None and c.state.beats.length() == 9
    assert c.state.selection == 0  # reset to the first beat, not stranded OOB
    assert editor.beat_list.currentRow() == 0
    assert editor.beat_selection_edit.text() == _expected_textbox(c, 0)


# -- the viewer canvas renders -------------------------------------------------------


def test_viewer_blank_before_calculate_then_windows_the_beat(qapp: object) -> None:
    c = _controller()
    editor = BeatEditor(c)
    viewer = editor.selected_beat_plot

    assert len(viewer._ax.lines) == 0  # nothing to draw pre-Calculate

    c.calculate()  # selects beat 0
    # One VM trace line plus up to four fiducial verticals (all present for beat 0).
    assert len(viewer._ax.lines) >= 1
    xlo, xhi = viewer._ax.get_xlim()
    assert xhi > xlo  # a real window, not the empty default
    assert viewer.export_name().endswith("_selectedbeat")


def test_selection_change_repaints_the_viewer(qapp: object) -> None:
    c = _controller()
    editor = BeatEditor(c)
    viewer = editor.selected_beat_plot
    c.calculate()

    c.select_beat(0)
    first = viewer._ax.get_xlim()
    c.select_beat(7)
    later = viewer._ax.get_xlim()
    assert first != later  # the window moved to the newly selected beat
