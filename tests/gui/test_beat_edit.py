"""F2: manual beat editing (delete / add / update) + Import(.anno) + recompute.

Every edit goes through the Controller, which recomputes via ``batch_calc(ovrbeats=…)``
+ ``module_output`` — the same path the CLI takes — so the numeric oracle (§6) holds:
the post-edit ``AppState`` metrics equal an independent library run over the edited
beats. These tests drive a bare (widget-less) Controller headlessly, which uses the
``Annoparams()`` defaults, and assert against that oracle.
"""

from __future__ import annotations

import dataclasses

import numpy as np

from braveheart.core import ECG12, Annoparams, Beats
from braveheart.gui.controller import Controller
from braveheart.metrics import ModuleFlags, Qualparams, module_output
from braveheart.pipeline import BatchOutput, batch_calc
from tests.golden import MUSE_DIR

_PATH = MUSE_DIR / "example1.xml"


def _calculated() -> Controller:
    c = Controller()
    c.load(str(_PATH), "muse_xml")
    c.calculate()
    return c


def _ovrbeats_oracle(
    edited: Beats,
) -> tuple[BatchOutput, object, object, object]:
    """Independent library run mirroring ``Controller._recompute_ovrbeats``."""
    ecg_raw = ECG12.from_file(_PATH, format="muse_xml")
    aps = Annoparams()
    calc_aps = dataclasses.replace(aps, pvc_removal=0, outlier_removal=0)
    batchout = batch_calc(ecg_raw, calc_aps, Qualparams(), ovrbeats=edited)
    geh, lead_morph, vcg_morph = module_output(
        batchout.median_12L,
        batchout.medianvcg1,
        batchout.medianbeat,
        aps,
        ModuleFlags(),
    )
    return batchout, geh, lead_morph, vcg_morph


def _assert_matches_oracle(c: Controller, edited: Beats) -> None:
    st = c.state
    batchout, geh, lead_morph, vcg_morph = _ovrbeats_oracle(edited)
    np.testing.assert_array_equal(st.beats.beatmatrix(), edited.beatmatrix())
    assert st.geh.cells() == geh.cells()
    assert st.lead_morph.cells() == lead_morph.cells()
    assert st.vcg_morph.cells() == vcg_morph.cells()
    assert (st.correlation_test.x, st.correlation_test.y, st.correlation_test.z) == (
        batchout.correlation_test.x,
        batchout.correlation_test.y,
        batchout.correlation_test.z,
    )
    assert st.beat_stats.qrs_median == batchout.beat_stats.qrs_median


# -- delete -------------------------------------------------------------------


def test_delete_drops_one_beat_and_recomputes(qapp: object) -> None:
    c = _calculated()
    before = c.state.beats
    n = before.length()
    removed_rpeak = int(before.QRS[0])  # selection defaults to 0 on a bare Controller

    fired: list[int] = []
    c.state_changed.connect(lambda: fired.append(1))
    c.delete_beat()

    assert fired == [1]  # exactly one redraw
    st = c.state
    assert st.beats.length() == n - 1
    assert st.is_calculated  # metrics repopulated
    # The deleted R-peak is logged into QRS_rem_manual for the summary figure (G2).
    assert removed_rpeak in st.beats.QRS_rem_manual.tolist()
    _assert_matches_oracle(c, before.delete(0))


def test_delete_guard_keeps_last_beat(qapp: object) -> None:
    """Deleting down to one beat then again is a no-op — never empties the set."""
    c = _calculated()
    while c.state.beats.length() > 1:
        c.delete_beat()
    assert c.state.beats.length() == 1

    fired: list[int] = []
    c.state_changed.connect(lambda: fired.append(1))
    c.delete_beat()  # already at one beat
    assert fired == []  # no signal, no crash
    assert c.state.beats.length() == 1


def test_delete_clamps_stale_selection(qapp: object) -> None:
    """With the last beat selected, delete lands the selection in range (not OOB)."""
    c = _calculated()
    last = c.state.beats.length() - 1
    c.select_beat(last)
    c.delete_beat()
    assert c.state.selection == c.state.beats.length() - 1


# -- add ----------------------------------------------------------------------


def test_add_appends_beat_unsorted(qapp: object) -> None:
    c = _calculated()
    before = c.state.beats
    n = before.length()
    # A new beat earlier than beat 0 — it must still land LAST (append, no sort).
    newbeat = before.beatmatrix()[0] - 20.0

    c.add_beat(newbeat)
    st = c.state
    assert st.beats.length() == n + 1
    np.testing.assert_allclose(st.beats.beatmatrix()[-1], newbeat)
    _assert_matches_oracle(c, before.add(newbeat))


def test_add_noop_before_calculate(qapp: object) -> None:
    c = Controller()
    c.load(str(_PATH), "muse_xml")  # loaded but not calculated → no beats
    fired: list[int] = []
    c.state_changed.connect(lambda: fired.append(1))
    c.add_beat(np.array([1.0, 2.0, 3.0, 4.0]))
    assert fired == []
    assert c.state.beats is None


# -- update -------------------------------------------------------------------


def test_update_replaces_selected_beat(qapp: object) -> None:
    c = _calculated()
    before = c.state.beats
    c.select_beat(1)
    newbeat = before.beatmatrix()[1] + np.array([-2.0, 0.0, 2.0, 3.0])
    old_tpeak = float(before.T[1])

    c.update_beat(newbeat)
    st = c.state
    np.testing.assert_allclose(st.beats.beatmatrix()[1], newbeat)
    assert float(st.beats.T[1]) == old_tpeak  # T-peak untouched (Beats.change)
    _assert_matches_oracle(c, before.change(1, newbeat))


def test_update_noop_without_selection(qapp: object) -> None:
    c = _calculated()
    assert c.state.selection is None  # bare Controller never set one
    fired: list[int] = []
    c.state_changed.connect(lambda: fired.append(1))
    c.update_beat(np.array([1.0, 2.0, 3.0, 4.0]))
    assert fired == []


# -- Import(.anno) ------------------------------------------------------------


def test_read_anno_forces_removal_off(qapp: object, tmp_path: object) -> None:
    c = _calculated()
    beats = c.state.beats
    path = tmp_path / "manual.anno"
    Annoparams().to_file(path, beats=beats)

    aps, loaded = c.read_anno(str(path))
    assert aps.outlier_removal == 0
    assert aps.pvc_removal == 0
    assert loaded is not None
    # Round-trip: 0-based beatmatrix survives the +1/-1 on-disk conversion.
    np.testing.assert_array_equal(loaded.beatmatrix(), beats.beatmatrix())


def test_import_with_beats_recomputes(qapp: object, tmp_path: object) -> None:
    c = _calculated()
    beats = c.state.beats
    path = tmp_path / "manual.anno"
    Annoparams().to_file(path, beats=beats)

    _aps, loaded = c.read_anno(str(path))
    fired: list[int] = []
    c.state_changed.connect(lambda: fired.append(1))
    c.set_manual_beats(loaded)

    assert fired == [1]
    assert c.state.is_calculated
    _assert_matches_oracle(c, loaded)


def test_import_params_only_clears_results(qapp: object, tmp_path: object) -> None:
    c = _calculated()
    assert c.state.is_calculated
    path = tmp_path / "params.anno"
    Annoparams().to_file(path)  # no fiducial rows

    _aps, loaded = c.read_anno(str(path))
    assert loaded is None
    fired: list[int] = []
    c.state_changed.connect(lambda: fired.append(1))
    c.set_manual_beats(loaded)

    assert fired == [1]
    assert not c.state.is_calculated  # stale results dropped


# -- MainWindow wiring --------------------------------------------------------


def test_import_button_unchecks_auto_boxes(
    qapp: object, tmp_path: object, monkeypatch: object
) -> None:
    """Clicking Import pushes params, unchecks All-Auto + both Section-9 Auto boxes."""
    from braveheart.gui import main_window as mw_module
    from braveheart.gui.main_window import MainWindow

    w = MainWindow()
    w.controller.load(str(MUSE_DIR / "example2.xml"), "muse_xml")
    w.controller.calculate()

    path = tmp_path / "manual.anno"
    Annoparams().to_file(path, beats=w.controller.state.beats)
    monkeypatch.setattr(
        mw_module.QFileDialog,
        "getOpenFileName",
        staticmethod(lambda *a, **k: (str(path), "")),
    )

    assert w.annotation_panel.all_auto_check.isChecked()  # default on
    w.annotation_panel.import_button.click()

    assert not w.annotation_panel.all_auto_check.isChecked()
    assert not w.removal_panel.auto_outliers_check.isChecked()
    assert not w.removal_panel.auto_pvc_check.isChecked()
    assert w.controller.state.is_calculated
