"""D2: the Annotated-Beats list, the PVC/outlier flags, and the removal path.

Calculate is *not* the CLI's call sequence (see ``Controller.calculate``): it runs
``batch_calc`` with removal forced off, **flags** the PVCs/outliers on the full beat
set, and only then removes them if the Section-9 "Auto" boxes are checked. Two claims
therefore need proving, and they are the backbone of this module:

1. With Auto **on** (the default) the flag-then-remove path converges *exactly* on
   ``batch_calc``'s own internal removal — so the numeric oracle (PORTING-GUI.md §6)
   still holds and the GUI shows what ``braveheart analyze`` prints.
2. With Auto **off** the flagged beats survive, carry their ``**``/``#`` marks, and the
   Remove buttons walk them down to that same beat set.

``example2.xml`` is the fixture: 10 beats, of which beat 10 is a PVC and beats 5, 9 and
10 are outliers. (``example1.xml``, D1's fixture, has neither.)
"""

from __future__ import annotations

import dataclasses

import numpy as np

from braveheart.core import ECG12, Annoparams, Beats
from braveheart.gui.controller import Controller
from braveheart.gui.panels.beat_editor import BeatEditor
from braveheart.metrics import Qualparams
from braveheart.pipeline import batch_calc
from tests.golden import MUSE_DIR

#: 0-based beat indices example2.xml's flags land on (see the module docstring).
_PVC_BEATS = [9]
_OUTLIER_BEATS = [4, 8, 9]


def _controller(*, auto_removal: bool) -> Controller:
    """A loaded Controller whose widget params have the two Auto boxes set as given.

    The Auto checkboxes *are* ``aps.pvc_removal`` / ``aps.outlier_removal``
    (``pull_guiparams.m:37-38``, mirrored in ``gui/params.py``), so a params provider
    standing in for the widgets is all a headless test needs.
    """
    removal = 1 if auto_removal else 0
    c = Controller()
    c.set_params_provider(
        lambda: dataclasses.replace(
            Annoparams(), pvc_removal=removal, outlier_removal=removal
        )
    )
    c.load(str(MUSE_DIR / "example2.xml"), "muse_xml")
    return c


def _cli_beats() -> Beats:
    """The beat set ``braveheart analyze`` reports: batch_calc doing its own removal."""
    ecg_raw = ECG12.from_file(MUSE_DIR / "example2.xml", format="muse_xml")
    return batch_calc(ecg_raw, Annoparams(), Qualparams()).beats_final


def _rows(c: Controller) -> list[str]:
    editor = BeatEditor(c)
    editor.refresh_beats()
    return [editor.beat_list.item(i).text() for i in range(editor.beat_list.count())]


# -- Auto on (the default): flag, then remove -> the CLI's beat set -------------------


def test_auto_removal_converges_on_the_cli_beat_set(qapp: object) -> None:
    """The whole point: flag-then-remove lands where batch_calc's own removal does."""
    c = _controller(auto_removal=True)
    c.calculate()

    cli = _cli_beats()
    assert c.state.beats is not None
    np.testing.assert_array_equal(c.state.beats.QRS, cli.QRS)
    np.testing.assert_array_equal(c.state.beats.Q, cli.Q)
    np.testing.assert_array_equal(c.state.beats.Tend, cli.Tend)
    # 10 annotated beats, less 1 PVC and the 2 outliers that survive its removal.
    assert c.state.beats.length() == 7


def test_auto_removal_leaves_no_flags_to_draw(qapp: object) -> None:
    """Removed beats are gone, not marked: no **/#, no glyph, no R-star."""
    c = _controller(auto_removal=True)
    c.calculate()
    assert c.state.beats is not None
    assert not c.state.beats.pvc.any()
    assert not c.state.beats.outlier.any()
    assert all(row.strip().endswith(tuple("0123456789N")) for row in _rows(c))


# -- Auto off: the flags survive and the list marks them ------------------------------


def test_flags_survive_when_auto_removal_is_off(qapp: object) -> None:
    c = _controller(auto_removal=False)
    c.calculate()

    beats = c.state.beats
    assert beats is not None
    assert beats.length() == 10  # nothing removed
    assert np.flatnonzero(beats.pvc).tolist() == _PVC_BEATS
    assert np.flatnonzero(beats.outlier).tolist() == _OUTLIER_BEATS


def test_beat_list_marks_pvcs_and_outliers(qapp: object) -> None:
    """`**` on every outlier, `#` on every PVC (= graph_outliers_pvcs.m's suffixes)."""
    c = _controller(auto_removal=False)
    c.calculate()
    rows = _rows(c)

    assert len(rows) == 10
    for i, row in enumerate(rows):
        assert ("**" in row) == (i in _OUTLIER_BEATS), row
        assert ("#" in row) == (i in _PVC_BEATS), row
    # Beat 10 is both, and the outlier mark precedes the PVC mark.
    assert rows[9].endswith("** #")


def test_beat_list_columns_are_the_1_based_beatmatrix(qapp: object) -> None:
    """Rows are [Qon Rpk Qoff Toff], 1-based: MATLAB's and the .anno export's base."""
    c = _controller(auto_removal=False)
    c.calculate()
    beats = c.state.beats
    assert beats is not None

    for row, fiducials in zip(_rows(c), beats.beatmatrix(), strict=True):
        shown = [int(cell) for cell in row.split() if cell.isdigit()]
        np.testing.assert_array_equal(shown, np.asarray(fiducials, dtype=int) + 1)


def test_beat_list_title_counts_the_beats(qapp: object) -> None:
    c = _controller(auto_removal=False)
    editor = BeatEditor(c)
    assert editor.title() == "Annotated Beats"  # nothing calculated yet

    c.calculate()
    assert editor.title() == "Annotated Beats (10)"


def test_load_clears_the_beat_list(qapp: object) -> None:
    """Load/Reload drops the results, so the list empties (clear_beat_listbox_GUI.m)."""
    c = _controller(auto_removal=False)
    editor = BeatEditor(c)
    c.calculate()
    assert editor.beat_list.count() == 10

    c.reload()
    assert c.state.beats is None
    assert editor.beat_list.count() == 0
    assert editor.title() == "Annotated Beats"


# -- the Remove buttons ---------------------------------------------------------------


def test_remove_buttons_reach_the_same_beat_set(qapp: object) -> None:
    """Remove PVCs then Remove Outliers by hand == what Auto does during Calculate."""
    c = _controller(auto_removal=False)
    c.calculate()

    c.remove_pvcs()
    assert c.state.beats is not None
    assert c.state.beats.length() == 9

    c.remove_outliers()
    assert c.state.beats is not None
    np.testing.assert_array_equal(c.state.beats.QRS, _cli_beats().QRS)


def test_remove_recomputes_the_metrics(qapp: object) -> None:
    """Removal re-runs batch_calc on the survivors, so the metrics follow the beats."""
    c = _controller(auto_removal=False)
    c.calculate()
    flagged_prob = c.state.quality.prob_value if c.state.quality else None

    c.remove_pvcs()
    c.remove_outliers()

    oracle = batch_calc(
        ECG12.from_file(MUSE_DIR / "example2.xml", format="muse_xml"),
        Annoparams(),
        Qualparams(),
    )
    assert c.state.quality is not None
    assert (
        c.state.quality.prob_value != flagged_prob
    )  # the flagged beats dragged it down
    np.testing.assert_allclose(
        c.state.quality.prob_value, oracle.quality.prob_value, equal_nan=True
    )
    assert c.state.quality.counter() == oracle.quality.counter()


def test_remove_with_nothing_flagged_is_inert(qapp: object) -> None:
    """A second click has nothing to remove: no state change, and no redraw signal."""
    c = _controller(auto_removal=False)
    c.calculate()
    c.remove_pvcs()

    fired: list[int] = []
    c.state_changed.connect(lambda: fired.append(1))
    c.remove_pvcs()  # already gone
    assert fired == []

    beats = c.state.beats
    assert beats is not None
    assert beats.length() == 9


def test_remove_before_calculate_is_a_no_op(qapp: object) -> None:
    c = _controller(auto_removal=False)  # loaded, never calculated
    fired: list[int] = []
    c.state_changed.connect(lambda: fired.append(1))
    c.remove_pvcs()
    c.remove_outliers()
    assert fired == []
    assert c.state.beats is None


def test_remove_accumulates_removed_qrs(qapp: object) -> None:
    """Remove PVCs then outliers: both removed-R-peak lists accumulate on state.beats.

    ``Beats.delete`` logs the removed R-peaks into ``QRS_rem_pvc`` / ``QRS_rem_outlier``
    and the ``ovrbeats`` round-trip preserves them, so the summary figure (G2) sees the
    full history of a repeated removal.
    """
    c = _controller(auto_removal=False)
    c.calculate()
    assert c.state.beats is not None

    pvc_qrs = c.state.beats.QRS[np.flatnonzero(c.state.beats.pvc)].tolist()
    c.remove_pvcs()
    assert c.state.beats is not None
    assert all(q in c.state.beats.QRS_rem_pvc.tolist() for q in pvc_qrs)

    outlier_qrs = c.state.beats.QRS[np.flatnonzero(c.state.beats.outlier)].tolist()
    c.remove_outliers()
    assert c.state.beats is not None
    # The PVC removals survive the second pass; the outlier R-peaks now accumulate too.
    assert all(q in c.state.beats.QRS_rem_pvc.tolist() for q in pvc_qrs)
    assert all(q in c.state.beats.QRS_rem_outlier.tolist() for q in outlier_qrs)
    assert pvc_qrs and outlier_qrs  # both kinds were actually flagged
