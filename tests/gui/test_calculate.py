"""D1: the Calculate driver and Section-4 median panel.

The numeric oracle (PORTING-GUI.md §6): every value the GUI shows after Calculate must
equal the headless library run for the same file + params — because Calculate goes
through the very same ``batch_calc`` + ``module_output`` the CLI does. These tests drive
the Controller headlessly and assert ``AppState`` equals an independent library run.
"""

from __future__ import annotations

import numpy as np

from braveheart.core import ECG12, Annoparams
from braveheart.gui.controller import Controller
from braveheart.gui.state import AppState
from braveheart.metrics import ModuleFlags, Qualparams, module_output
from braveheart.pipeline import batch_calc
from tests.golden import MUSE_DIR


def _loaded_and_calculated() -> tuple[Controller, list[int]]:
    path = MUSE_DIR / "example1.xml"
    c = Controller()
    c.load(str(path), "muse_xml")
    fired: list[int] = []
    c.state_changed.connect(lambda: fired.append(1))
    c.calculate()
    return c, fired


def _oracle() -> tuple[object, object, object, object]:
    """Independent library run with the same default params a bare Controller uses."""
    ecg_raw = ECG12.from_file(MUSE_DIR / "example1.xml", format="muse_xml")
    aps = Annoparams()
    batchout = batch_calc(ecg_raw, aps, Qualparams())
    geh, lead_morph, vcg_morph = module_output(
        batchout.median_12L,
        batchout.medianvcg1,
        batchout.medianbeat,
        aps,
        ModuleFlags(),
    )
    return batchout, geh, lead_morph, vcg_morph


def test_calculate_emits_once_and_flips_calculated(qapp: object) -> None:
    c, fired = _loaded_and_calculated()
    assert fired == [1]  # exactly one redraw signal
    assert c.state.is_calculated
    st = c.state
    assert st.beats is not None
    assert st.medianbeat is not None
    assert st.median_vcg is not None
    assert st.beatsig_vcg is not None
    assert st.geh is not None
    assert st.lead_morph is not None
    assert st.vcg_morph is not None
    assert st.module_flags is not None


def test_calculate_matches_library_run(qapp: object) -> None:
    """AppState correlation / quality / median match a direct library run (parity)."""
    c, _ = _loaded_and_calculated()
    st = c.state
    batchout, geh, lead_morph, vcg_morph = _oracle()

    # X-Corr readouts (Section 4).
    assert (st.correlation_test.x, st.correlation_test.y, st.correlation_test.z) == (
        batchout.correlation_test.x,
        batchout.correlation_test.y,
        batchout.correlation_test.z,
    )

    # Quality: Prob (%) and Counts.
    np.testing.assert_allclose(
        st.quality.prob_value, batchout.quality.prob_value, equal_nan=True
    )
    assert st.quality.counter() == batchout.quality.counter()

    # Median beat fiducials + signals feeding the panel.
    np.testing.assert_array_equal(
        st.medianbeat.beatmatrix(), batchout.medianbeat.beatmatrix()
    )
    np.testing.assert_array_equal(st.medianbeat.T, batchout.medianbeat.T)
    for lead in ("X", "Y", "Z", "VM"):
        np.testing.assert_allclose(
            getattr(st.median_vcg, lead), getattr(batchout.medianvcg1, lead)
        )
        np.testing.assert_allclose(
            getattr(st.beatsig_vcg, lead), getattr(batchout.beatsig_vcg, lead)
        )

    # The three metric modules (Section 6.x, rendered later) — full cell-string parity.
    assert st.geh.cells() == geh.cells()
    assert st.lead_morph.cells() == lead_morph.cells()
    assert st.vcg_morph.cells() == vcg_morph.cells()

    # BeatStats feeds the Section-3 statistics table.
    assert st.beat_stats.qrs_median == batchout.beat_stats.qrs_median


def test_calculate_preserves_widget_aps(qapp: object) -> None:
    """Calculate stores the true params (removal *not* forced off, unlike Load)."""
    c, _ = _loaded_and_calculated()
    default = Annoparams()
    assert c.state.aps.outlier_removal == default.outlier_removal
    assert c.state.aps.pvc_removal == default.pvc_removal


def test_median_canvas_renders_after_calculate(qapp: object) -> None:
    """The Section-4 canvas draws without error once results exist (smoke render)."""
    from braveheart.gui.plots import MedianBeats

    c, _ = _loaded_and_calculated()
    canvas = MedianBeats(c)
    canvas.refresh()  # reads state.median_vcg / beatsig_vcg / medianbeat
    # Four axes, each with at least the median trace drawn.
    assert len(canvas._figure.axes) == 4
    assert all(ax.lines for ax in canvas._figure.axes)


def test_blank_state_canvas_is_safe(qapp: object) -> None:
    """Before Calculate the canvas renders blank axes (no data), not a crash."""
    from braveheart.gui.plots import MedianBeats

    c = Controller()
    assert c.state == AppState(theme=c.state.theme)  # nothing loaded
    canvas = MedianBeats(c)
    canvas.refresh()
    assert len(canvas._figure.axes) == 4


def test_reload_clears_prior_results(qapp: object) -> None:
    """Load/Reload drops the previous Calculate results (MATLAB clear_GEH_*)."""
    c, _ = _loaded_and_calculated()
    assert c.state.is_calculated

    fired: list[int] = []
    c.state_changed.connect(lambda: fired.append(1))
    c.reload()  # reprocess the same file

    st = c.state
    assert fired == [1]  # one redraw
    assert not st.is_calculated
    # Every Calculate-only field is cleared until Calculate runs again.
    for field in (
        st.beats,
        st.medianbeat,
        st.median_vcg,
        st.beatsig_vcg,
        st.geh,
        st.lead_morph,
        st.vcg_morph,
        st.beat_stats,
        st.quality,
        st.correlation_test,
    ):
        assert field is None
    # But the loaded signal is still present (reload re-fills it).
    assert st.is_loaded


def test_median_panel_readouts_reset_on_reload(qapp: object) -> None:
    """The X-Corr / Prob / Counts readouts return to placeholders after reload."""
    from braveheart.gui.panels.median_panel import MedianPanel

    c = Controller()
    panel = MedianPanel(c)
    c.load(str(MUSE_DIR / "example1.xml"), "muse_xml")
    c.calculate()
    assert panel.xcorr_values["X"].text() != "0.000"  # filled

    c.reload()
    assert all(lbl.text() == "0.000" for lbl in panel.xcorr_values.values())
    assert panel.prob_value.text() == "NaN"
    assert panel.counts_value.text() == "NaN"


def test_rhythm_strip_draws_fiducials_after_calculate(qapp: object) -> None:
    """Section 2 overlays per-beat Q/S/Tend verticals only once beats exist."""
    from braveheart.gui.plots import LeadPanel

    c = Controller()
    panel = LeadPanel(c)
    c.load(str(MUSE_DIR / "example1.xml"), "muse_xml")
    # Loaded but not calculated: traces + R-stars, but no fiducial verticals.
    assert all(len(ax.lines) <= 2 for ax in panel._axes)  # baseline + trace only

    c.calculate()
    beats = c.state.beats
    n_fid = sum(
        int(not np.isnan(v))
        for arr in (beats.Q, beats.S, beats.Tend)
        for v in np.asarray(arr, dtype=float)
    )
    # Each axis now carries baseline + trace + one vertical per (non-NaN) fiducial.
    for ax in panel._axes:
        assert len(ax.lines) == 2 + n_fid


def test_stats_table_rounds_iqr_like_matlab(qapp: object) -> None:
    """example2's QRS IQR is 8.5 → the table shows 9 (MATLAB round), not 8."""
    from braveheart.gui.main_window import MainWindow

    w = MainWindow()
    w.controller.load(str(MUSE_DIR / "example2.xml"), "muse_xml")
    w.controller.calculate()
    labels = w.annotation_panel.stat_labels
    assert w.controller.state.beat_stats.qrs_iqr == 8.5  # the .5 boundary case
    assert labels[("QRS Duration (ms)", "IQR")].text() == "9"
    assert labels[("QT Interval (ms)", "IQR")].text() == "15"  # 14.5 → 15
