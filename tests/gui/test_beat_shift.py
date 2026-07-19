"""F3: shift fiducials (individual + median) via the Controller.

Two modes, two oracles (§6):

- **Individual** (``median=False``) shifts every beat and recomputes through the
  same ``batch_calc(ovrbeats=…)`` path as an F2 edit, so the F2 oracle
  (``_assert_matches_oracle``) holds verbatim.
- **Median** (``median=True``) shifts only the median beat, recomputes its T-peak
  via ``twave_values``, then re-derives the median-only metrics **without**
  re-averaging. There is no "shift median" CLI verb, so the oracle replays the
  same library calls independently (``_median_oracle``) and the post-shift
  ``AppState`` must equal it — while ``beats``/``beat_stats`` stay untouched.

All tests drive a bare (widget-less) Controller headlessly (``Annoparams()``
defaults), exactly as the F2 suite does.
"""

from __future__ import annotations

import dataclasses

import numpy as np

from braveheart.annotate import median_fit
from braveheart.core import Beats
from braveheart.metrics import (
    ModuleFlags,
    Quality,
    Qualparams,
    module_output,
    twave_values,
)
from tests.gui.test_beat_edit import _PATH, _assert_matches_oracle, _calculated

_METHOD = {"Q": "shift_q", "R": "shift_r", "S": "shift_s", "Tend": "shift_tend"}


# -- individual mode (reuses the F2 ovrbeats oracle) --------------------------


def test_individual_shift_q_moves_all_beats(qapp: object) -> None:
    c = _calculated()
    before = c.state.beats
    n = before.length()

    fired: list[int] = []
    c.state_changed.connect(lambda: fired.append(1))
    c.shift_fiducial("Q", 3, median=False)

    assert fired == [1]  # exactly one redraw
    st = c.state
    assert st.beats.length() == n  # a shift never adds/deletes beats
    np.testing.assert_array_equal(st.beats.Q, before.Q + 3)
    _assert_matches_oracle(c, before.shift_q(3))


def test_individual_shift_qoff_maps_to_s(qapp: object) -> None:
    """The Qoff button carries pt='S' — it must move the S (Qoff) field."""
    c = _calculated()
    before = c.state.beats
    c.shift_fiducial("S", -2, median=False)
    np.testing.assert_array_equal(c.state.beats.S, before.S - 2)
    _assert_matches_oracle(c, before.shift_s(-2))


def test_individual_shift_toff_maps_to_tend(qapp: object) -> None:
    c = _calculated()
    before = c.state.beats
    c.shift_fiducial("Tend", 4, median=False)
    np.testing.assert_array_equal(c.state.beats.Tend, before.Tend + 4)
    _assert_matches_oracle(c, before.shift_tend(4))


def test_individual_shift_r_moves_qrs(qapp: object) -> None:
    c = _calculated()
    before = c.state.beats
    c.shift_fiducial("R", 1, median=False)
    np.testing.assert_array_equal(c.state.beats.QRS, before.QRS + 1)
    _assert_matches_oracle(c, before.shift_r(1))


# -- median mode --------------------------------------------------------------


def _median_oracle(
    st: object, pt: str, shift: int
) -> tuple[Beats, object, object, object, object, object]:
    """Independent replay of the median-shift recompute over a pre-shift snapshot.

    ``st`` is the controller state captured *before* the shift; every field it reads
    (median VCG/12L/beatsig, beats, hr, noise) is untouched by a median shift, so the
    captured references stay valid.
    """
    mb = getattr(st.medianbeat, _METHOD[pt])(shift)
    q, s, tend = float(mb.Q[0]), float(mb.S[0]), float(mb.Tend[0])
    _, new_t = twave_values(
        st.median_vcg.VM, st.median_vcg.hz, [q + 1.0, 0.0, s + 1.0, tend + 1.0], 0.0
    )
    if not np.isnan(new_t):
        delta = (new_t - 1.0) - float(mb.T[0])
        if delta != 0:
            mb = mb.shift_t(delta)
    calc_aps = dataclasses.replace(_APS(), pvc_removal=0, outlier_removal=0)
    bs = st.beatsig_vcg
    corr = median_fit(
        {"X": bs.X, "Y": bs.Y, "Z": bs.Z},
        float(mb.Q[0]),
        float(mb.S[0]),
        float(mb.Tend[0]),
    )
    geh, lead_morph, vcg_morph = module_output(
        st.median_12l, st.median_vcg, mb, calc_aps, ModuleFlags()
    )
    quality = Quality.from_beats(
        st.median_vcg, st.ecg_raw, st.beats, mb, st.hr, st.nqrs_orig, corr, st.noise,
        calc_aps, Qualparams(),
    )  # fmt: skip
    return mb, corr, geh, lead_morph, vcg_morph, quality


def _APS() -> object:  # noqa: N802 - matches the module's Annoparams()-default oracle
    from braveheart.core import Annoparams

    return Annoparams()


class _Snapshot:
    """Freeze the controller-state fields the median oracle needs (pre-shift)."""

    def __init__(self, st: object) -> None:
        for name in (
            "medianbeat", "median_vcg", "median_12l", "beatsig_vcg", "beats",
            "ecg_raw", "hr", "nqrs_orig", "noise",
        ):  # fmt: skip
            setattr(self, name, getattr(st, name))


def test_median_shift_recomputes_metrics_only(qapp: object) -> None:
    c = _calculated()
    snap = _Snapshot(c.state)
    beats_before = c.state.beats  # untouched in median mode
    stats_before = c.state.beat_stats

    fired: list[int] = []
    c.state_changed.connect(lambda: fired.append(1))
    c.shift_fiducial("S", 2, median=True)

    assert fired == [1]
    mb, corr, geh, lead_morph, vcg_morph, quality = _median_oracle(snap, "S", 2)
    st = c.state
    # median beat shifted (S += 2) and the metrics track the oracle
    np.testing.assert_array_equal(st.medianbeat.beatmatrix(), mb.beatmatrix())
    assert st.geh.cells() == geh.cells()
    assert st.lead_morph.cells() == lead_morph.cells()
    assert st.vcg_morph.cells() == vcg_morph.cells()
    assert (st.correlation_test.x, st.correlation_test.y, st.correlation_test.z) == (
        corr.x, corr.y, corr.z,
    )  # fmt: skip
    np.testing.assert_array_equal(
        dataclasses.astuple(st.quality), dataclasses.astuple(quality)
    )
    # median mode leaves the beat set + per-beat stats alone (no re-averaging)
    assert st.beats is beats_before
    assert st.beat_stats is stats_before


def test_median_shift_tpeak_follows(qapp: object) -> None:
    """Shifting Toff on the median re-runs twave_values; T lands on its location."""
    c = _calculated()
    snap = _Snapshot(c.state)
    c.shift_fiducial("Tend", 6, median=True)

    mb, *_ = _median_oracle(snap, "Tend", 6)
    st = c.state
    np.testing.assert_array_equal(st.medianbeat.Tend, snap.medianbeat.Tend + 6)
    # T-peak equals the oracle's twave-derived location (0-based).
    assert float(st.medianbeat.T[0]) == float(mb.T[0])


def test_median_and_individual_diverge(qapp: object) -> None:
    """The same button in the two modes touches different state (sanity guard)."""
    ci = _calculated()
    ci.shift_fiducial("Q", 3, median=False)
    cm = _calculated()
    before_beats = cm.state.beats
    cm.shift_fiducial("Q", 3, median=True)
    # individual moved the beat set; median left it and moved only the median beat
    assert not np.array_equal(ci.state.beats.Q, before_beats.Q)
    assert np.array_equal(cm.state.beats.Q, before_beats.Q)


# -- guards -------------------------------------------------------------------


def test_shift_noop_before_calculate(qapp: object) -> None:
    from braveheart.gui.controller import Controller

    c = Controller()
    c.load(str(_PATH), "muse_xml")  # loaded, not calculated → no beats/median
    fired: list[int] = []
    c.state_changed.connect(lambda: fired.append(1))
    c.shift_fiducial("Q", 2, median=True)
    c.shift_fiducial("Q", 2, median=False)
    assert fired == []
    assert c.state.medianbeat is None


def test_zero_shift_is_noop(qapp: object) -> None:
    c = _calculated()
    fired: list[int] = []
    c.state_changed.connect(lambda: fired.append(1))
    c.shift_fiducial("Q", 0, median=True)
    c.shift_fiducial("Q", 0, median=False)
    assert fired == []


def test_unknown_fiducial_is_noop(qapp: object) -> None:
    c = _calculated()
    fired: list[int] = []
    c.state_changed.connect(lambda: fired.append(1))
    c.shift_fiducial("bogus", 3, median=True)
    assert fired == []


# -- MainWindow wiring --------------------------------------------------------


def test_shift_button_individual_moves_beats(qapp: object) -> None:
    """Median off + Qoff shift-by-N button → every S moves by the textbox amount."""
    from braveheart.gui.main_window import MainWindow

    w = MainWindow()
    w.controller.load(str(_PATH), "muse_xml")
    w.controller.calculate()
    before = w.controller.state.beats

    editor = w.beat_editor
    editor.shift_median_check.setChecked(False)
    editor.shift_edit.setText("1")
    editor.qoff_shift_button.click()

    np.testing.assert_array_equal(w.controller.state.beats.S, before.S + 1)


def test_median_toggle_disables_rpeak_controls(qapp: object) -> None:
    from braveheart.gui.main_window import MainWindow

    w = MainWindow()
    editor = w.beat_editor
    editor.shift_median_check.setChecked(True)
    assert not editor.rpk_shift_button.isEnabled()
    assert not editor.rpk_minus_button.isEnabled()
    assert not editor.rpk_plus_button.isEnabled()
    editor.shift_median_check.setChecked(False)
    assert editor.rpk_shift_button.isEnabled()
