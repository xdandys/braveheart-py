"""H1: the seven diagnostic popups (noise / threshold / outlier / quality; offsets /
X-Y-Z stats / PVC data).

Pure view canvases over already-golden library outputs, so the checks are:
(1) blank before their gate (loaded / calculated), populated after;
(2) **auto parity** — bar colors / heights / printed values / trace arrays equal the
    controller's diagnostic bundles, which come straight from ``noise_test`` /
    ``VCG.peaks`` / ``find_outliers`` / the ``Quality`` object / ``VCG.from_ecg`` /
    ``xyz_beat_stats`` / ``pvc_stats`` (the "GUI number == library number");
(3) chart contract (export name/size, ``_make_twin``);
(4) button wiring + gating on the panels.
The visual match is the human eye-test.
"""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest

from braveheart.gui.controller import Controller
from braveheart.gui.panels.load_panel import LoadPanel
from braveheart.gui.panels.median_panel import MedianPanel
from braveheart.gui.panels.removal_panel import RemovalPanel
from braveheart.gui.plots.noise_reduction import NoiseBarsCanvas, NoiseReductionCanvas
from braveheart.gui.plots.offset_correction import (
    OffsetCorrectionCanvas,
    OffsetVmCanvas,
)
from braveheart.gui.plots.outlier_diag import _ROWS, OutlierCanvas, _fmt, _fmt_z
from braveheart.gui.plots.pvc_data import PvcDataCanvas
from braveheart.gui.plots.quality_dashboard import _CELLS, QualityCanvas
from braveheart.gui.plots.threshold_detection import ThresholdCanvas
from braveheart.gui.plots.xyz_stats import XyzStatsCanvas
from braveheart.gui.theme import palette_for
from tests.golden import MUSE_DIR


def _loaded() -> Controller:
    c = Controller()
    c.load(str(MUSE_DIR / "example1.xml"), "muse_xml")
    return c


def _calculated() -> Controller:
    c = _loaded()
    c.calculate()
    return c


def _rgb(patch: object) -> tuple[float, float, float]:
    """The RGB of a matplotlib patch's face color."""
    r, g, b, _a = patch.get_facecolor()  # type: ignore[attr-defined]
    return (float(r), float(g), float(b))


# == Quality dashboard =============================================================


def test_quality_blank_before_calculate(qapp: object) -> None:
    canvas = QualityCanvas(_loaded())
    assert len(canvas._ax.patches) == 0


def test_quality_cell_colors_match_flags(qapp: object) -> None:
    """Each of the 13 always-shown cells is green iff its Quality field is 0."""
    c = _calculated()
    canvas = QualityCanvas(c)
    quality = c.state.quality
    assert quality is not None
    good = palette_for(c.state.theme).quality_good
    bad = palette_for(c.state.theme).quality_bad
    patches = canvas._ax.patches
    assert len(patches) == 15  # 13 + NNet Flag + Sum SE
    for i, (_label, attr) in enumerate(_CELLS):
        expected = good if float(getattr(quality, attr)) == 0.0 else bad
        assert _rgb(patches[i]) == pytest.approx(expected, abs=1e-3)


def test_quality_nnet_cells_grey_for_std(qapp: object) -> None:
    """NNet Flag + Sum SE grey out when the method is not NNet/NNetV2."""
    c = _calculated()
    c.state.aps = dataclasses.replace(c.state.aps, median_reanno_method="Std")
    canvas = QualityCanvas(c)
    canvas.refresh()
    grey = (0.8, 0.8, 0.8)
    assert _rgb(canvas._ax.patches[13]) == pytest.approx(grey, abs=1e-3)
    assert _rgb(canvas._ax.patches[14]) == pytest.approx(grey, abs=1e-3)


def test_quality_chart_contract(qapp: object) -> None:
    canvas = QualityCanvas(_calculated())
    assert canvas.export_name() == "example1_quality"
    assert canvas.preferred_window_size() == (1600, 200)
    assert isinstance(canvas._make_twin(), QualityCanvas)
    image = canvas.export_image()
    assert image is not None and image.width() > 1500


# == Noise reduction ===============================================================


def test_noise_overlay_blank_before_load(qapp: object) -> None:
    canvas = NoiseReductionCanvas(Controller())
    assert len(canvas._ax.lines) == 0


def test_noise_overlay_traces_and_wander(qapp: object) -> None:
    """12 leads × (raw + filtered + wander) = 36 lines when highpass is on."""
    c = _loaded()
    canvas = NoiseReductionCanvas(c)
    diag = c.noise_diagnostics()
    assert diag is not None and diag.wander is not None
    assert len(canvas._ax.lines) == 36


def test_noise_bars_colors_and_values(qapp: object) -> None:
    """HF/LF bars green iff the noise matrix is 0; printed values match noise_test."""
    c = _loaded()
    canvas = NoiseBarsCanvas(c)
    diag = c.noise_diagnostics()
    assert diag is not None
    good = palette_for(c.state.theme).quality_good
    bad = palette_for(c.state.theme).quality_bad

    for ax, matrix, expected_vals in (
        (
            canvas._ax_hf,
            diag.hf_noise_matrix,
            [str(int(round(v))) for v in diag.sig_noise_ratio],
        ),
        (
            canvas._ax_lf,
            diag.lf_noise_matrix,
            [f"{round(float(v) * 1000, 2):g}" for v in diag.lf_noise_var],
        ),
    ):
        assert len(ax.patches) == 12
        for i in range(12):
            expected = good if float(matrix[i]) == 0.0 else bad
            assert _rgb(ax.patches[i]) == pytest.approx(expected, abs=1e-3)
        # Value texts sit at y=0.7 (labels at y=0.4); compare them in bar order.
        values = [t.get_text() for t in ax.texts if t.get_position()[1] == 0.7]
        assert values == expected_vals


def test_noise_chart_contract(qapp: object) -> None:
    overlay = NoiseReductionCanvas(_loaded())
    bars = NoiseBarsCanvas(_loaded())
    assert overlay.export_name() == "example1_noise_reduction"
    assert bars.export_name() == "example1_noise_estimates"
    assert isinstance(overlay._make_twin(), NoiseReductionCanvas)
    assert isinstance(bars._make_twin(), NoiseBarsCanvas)
    assert overlay.export_image().width() > 1500  # type: ignore[union-attr]


# == Threshold tuner ===============================================================


def test_threshold_blank_before_load(qapp: object) -> None:
    canvas = ThresholdCanvas(Controller())
    assert len(canvas._ax_top.lines) == 0
    assert len(canvas._ax_bot.lines) == 0


def test_threshold_scatter_matches_peaks(qapp: object) -> None:
    """One scatter collection per detected peak; d = round(hz·60/maxbpm)."""
    c = _loaded()
    canvas = ThresholdCanvas(c)
    diag = c.threshold_detection()
    assert diag is not None
    # Top panel: one filled-marker scatter per unfiltered peak.
    assert len(canvas._ax_top.collections) == diag.locs.size
    # Bottom: one per filtered peak + one open-circle scatter for the wavelet peaks.
    extra = 1 if diag.qrs_filt_raw.size else 0
    assert len(canvas._ax_bot.collections) == diag.locs_filt.size + extra
    assert diag.d == round(c.state.vcg.hz * 60.0 / diag.maxbpm)  # type: ignore[union-attr]


def test_threshold_tracks_pkthresh(qapp: object) -> None:
    """Changing the peak-threshold provider changes the guide line (tracks controls)."""
    c = _loaded()
    aps = c.state.aps
    c.set_params_provider(lambda: dataclasses.replace(aps, pkthresh=50))
    low = c.threshold_detection()
    c.set_params_provider(lambda: dataclasses.replace(aps, pkthresh=99))
    high = c.threshold_detection()
    assert low is not None and high is not None
    assert high.thresh > low.thresh  # a higher percentile → higher guide line


def test_threshold_chart_contract(qapp: object) -> None:
    canvas = ThresholdCanvas(_loaded())
    assert canvas.export_name() == "example1_threshold"
    assert isinstance(canvas._make_twin(), ThresholdCanvas)
    assert canvas.export_image().width() > 1500  # type: ignore[union-attr]


# == Outlier =======================================================================


def test_outlier_blank_before_calculate(qapp: object) -> None:
    canvas = OutlierCanvas(_loaded())
    for ax in canvas._axes:
        assert len(ax.patches) == 0


def test_outlier_bars_match_matrix(qapp: object) -> None:
    """Each row's bar heights equal the mapped find_outliers matrix row."""
    c = _calculated()
    canvas = OutlierCanvas(c)
    diag = c.outlier_diagnostics()
    assert diag is not None
    assert len(canvas._axes) == 6
    for ax, (row, _attr, _title, _red) in zip(canvas._axes, _ROWS, strict=True):
        heights = [p.get_height() for p in ax.patches]
        np.testing.assert_array_equal(heights, diag.outlier_matrix[row])


def test_outlier_value_text_matches(qapp: object) -> None:
    """The interval/area numbers printed over each row equal the controller values."""
    c = _calculated()
    canvas = OutlierCanvas(c)
    diag = c.outlier_diagnostics()
    assert diag is not None
    for ax, (_row, attr, _title, _red) in zip(canvas._axes, _ROWS, strict=True):
        printed = [t.get_text() for t in ax.texts]
        assert printed == [_fmt(v) for v in getattr(diag, attr)]


def test_outlier_modz_toggle(qapp: object) -> None:
    """The 1.8.2 mod-Z toggle swaps the printed values and the title, both ways."""
    c = _calculated()
    canvas = OutlierCanvas(c)
    diag = c.outlier_diagnostics()
    assert diag is not None

    canvas._set_show_modz(True)
    assert "Modified Z-Scores" in canvas._figure._suptitle.get_text()
    for ax, (row, _attr, _title, _red) in zip(canvas._axes, _ROWS, strict=True):
        printed = [t.get_text() for t in ax.texts]
        assert printed == [_fmt_z(v) for v in diag.modz_matrix[row]]

    canvas._set_show_modz(False)
    assert "Intervals (in Samples)" in canvas._figure._suptitle.get_text()
    for ax, (_row, attr, _title, _red) in zip(canvas._axes, _ROWS, strict=True):
        printed = [t.get_text() for t in ax.texts]
        assert printed == [_fmt(v) for v in getattr(diag, attr)]


def test_outlier_modz_diag_consistency(qapp: object) -> None:
    """On example1 (no NaN beats) the flags are exactly the thresholded mod-Z."""
    diag = _calculated().outlier_diagnostics()
    assert diag is not None
    assert np.all(np.isfinite(diag.modz_matrix))
    np.testing.assert_array_equal(
        diag.outlier_matrix, (diag.modz_matrix > diag.cutpt).astype(int)
    )


def test_outlier_chart_contract(qapp: object) -> None:
    canvas = OutlierCanvas(_calculated())
    assert canvas.export_name() == "example1_outliers"
    assert isinstance(canvas._make_twin(), OutlierCanvas)
    assert canvas.export_image().width() > 1500  # type: ignore[union-attr]
    canvas._set_show_modz(True)
    twin = canvas._make_twin()
    assert twin._show_modz is True  # pop-out carries the toggle


# == Offsets =======================================================================


def test_offsets_blank_before_load(qapp: object) -> None:
    canvas = OffsetCorrectionCanvas(Controller())
    assert sum(len(ax.lines) for ax in canvas._axes) == 0


def test_offsets_traces_match_state(qapp: object) -> None:
    """16 panels × (raw + corrected + zero) = 48 lines; traces equal ecg/vcg state."""
    from braveheart.core import VCG

    c = _loaded()
    canvas = OffsetCorrectionCanvas(c)
    diag = c.offset_diagnostics()
    assert diag is not None
    assert sum(len(ax.lines) for ax in canvas._axes) == 48
    # Corrected ECG lead == state.ecg; uncorrected VCG == VCG.from_ecg(ecg_raw).
    assert c.state.ecg is not None and c.state.ecg_raw is not None
    np.testing.assert_array_equal(diag.corr_12l["I"], c.state.ecg.leads["I"])
    raw_vcg = VCG.from_ecg(c.state.ecg_raw, c.state.aps)
    np.testing.assert_allclose(diag.raw_vcg["X"], np.asarray(raw_vcg.X).ravel())
    assert diag.baseline_on is True


def test_offsets_vm_line(qapp: object) -> None:
    """The VM figure draws raw + corrected + a 0.05 mV line + the zero line."""
    c = _loaded()
    canvas = OffsetVmCanvas(c)
    diag = c.offset_diagnostics()
    assert diag is not None
    np.testing.assert_array_equal(canvas._ax.lines[0].get_ydata(), diag.raw_vcg["VM"])
    # The dashed 0.05 mV reference is the third plotted line.
    assert list(canvas._ax.lines[2].get_ydata()) == [0.05, 0.05]


def test_offsets_chart_contract(qapp: object) -> None:
    grid = OffsetCorrectionCanvas(_loaded())
    vm = OffsetVmCanvas(_loaded())
    assert grid.export_name() == "example1_offsets"
    assert vm.export_name() == "example1_offsets_vm"
    assert isinstance(grid._make_twin(), OffsetCorrectionCanvas)
    assert isinstance(vm._make_twin(), OffsetVmCanvas)
    assert grid.export_image().width() > 1500  # type: ignore[union-attr]


# == X/Y/Z Stats ===================================================================


def test_xyz_stats_blank_before_calculate(qapp: object) -> None:
    canvas = XyzStatsCanvas(_loaded(), "X")
    assert len(canvas._ax_svg.lines) == 0
    assert len(canvas._ax_med.lines) == 0


def test_xyz_stats_panels_match_diag(qapp: object) -> None:
    """Each small panel's first line == the controller's per-beat array; the overlay's
    green trace == the median lead, and the readout prints the cross-correlation."""
    c = _calculated()
    canvas = XyzStatsCanvas(c, "Y")
    diag = c.xyz_stats_diagnostics("Y")
    assert diag is not None
    np.testing.assert_allclose(canvas._ax_svg.lines[0].get_ydata(), diag.svg)
    np.testing.assert_allclose(canvas._ax_sai.lines[0].get_ydata(), diag.sai)
    np.testing.assert_allclose(canvas._ax_qrs.lines[0].get_ydata(), diag.qrs_dur)
    np.testing.assert_allclose(canvas._ax_qt.lines[0].get_ydata(), diag.qt_int)
    np.testing.assert_allclose(canvas._ax_med.lines[0].get_ydata(), diag.median_trace)
    texts = [t.get_text() for t in canvas._ax_med.texts]
    assert any(f"{diag.xcorr:0.3f}" in t for t in texts)


def test_xyz_stats_chart_contract_carries_lead(qapp: object) -> None:
    canvas = XyzStatsCanvas(_calculated(), "Z")
    assert canvas.export_name() == "example1_lead_Z_stats"
    assert canvas.window_title() == "Lead Z Data"
    twin = canvas._make_twin()
    assert isinstance(twin, XyzStatsCanvas) and twin._lead == "Z"
    assert canvas.export_image().width() > 1500  # type: ignore[union-attr]


# == PVC Data ======================================================================


def test_pvc_data_blank_before_calculate(qapp: object) -> None:
    canvas = PvcDataCanvas(_loaded())
    assert sum(len(ax.patches) for ax in canvas._axes) == 0


def test_pvc_data_matches_pvc_stats(qapp: object) -> None:
    """Per-lead marker bars + the final consensus equal the controller's pvc bundle."""
    c = _calculated()
    canvas = PvcDataCanvas(c)
    diag = c.pvc_diagnostics()
    assert diag is not None
    # X/Y/Z marker bars sit at rows 2, 6, 10; the final consensus at row 12.
    for k, lead in enumerate(diag.leads):
        heights = [p.get_height() for p in canvas._axes[4 * k + 2].patches]
        np.testing.assert_array_equal(heights, lead.marker)
    final_heights = [p.get_height() for p in canvas._axes[12].patches]
    np.testing.assert_array_equal(final_heights, diag.final)


def test_pvc_data_bold_red_above_threshold(qapp: object) -> None:
    """A cross-correlation value above pvcthresh prints bold red (else foreground)."""
    c = _calculated()
    canvas = PvcDataCanvas(c)
    diag = c.pvc_diagnostics()
    assert diag is not None
    red = (1.0, 0.0, 0.0)
    corr_texts = canvas._axes[0].texts  # lead X cross-correlation row
    for j, txt in enumerate(corr_texts):
        flagged = bool(diag.leads[0].corr_row[j] > diag.corr_thresh)
        colour = tuple(float(x) for x in txt.get_color()[:3]) if flagged else None
        if flagged:
            assert colour == pytest.approx(red, abs=1e-3)
            assert txt.get_fontweight() == "bold"


def test_pvc_data_tracks_thresholds(qapp: object) -> None:
    """The bundled thresholds follow the live widget Annoparams."""
    c = _calculated()
    aps = c.state.aps
    c.set_params_provider(lambda: dataclasses.replace(aps, pvcthresh=0.5))
    diag = c.pvc_diagnostics()
    assert diag is not None and diag.corr_thresh == 0.5


def test_pvc_data_chart_contract(qapp: object) -> None:
    canvas = PvcDataCanvas(_calculated())
    assert canvas.export_name() == "example1_pvc_data"
    assert isinstance(canvas._make_twin(), PvcDataCanvas)
    assert canvas.export_image().width() > 1500  # type: ignore[union-attr]


# == Button wiring + gating ========================================================


def test_load_panel_diag_gating_and_launch(qapp: object) -> None:
    c = Controller()
    panel = LoadPanel(c)
    assert not panel.offsets_button.isEnabled()
    assert not panel.filtering_button.isEnabled()
    assert not panel.threshold_button.isEnabled()
    c.load(str(MUSE_DIR / "example1.xml"), "muse_xml")
    assert panel.offsets_button.isEnabled()  # loaded is enough (no Calculate)
    assert panel.filtering_button.isEnabled()
    assert panel.threshold_button.isEnabled()
    panel.offsets_button.click()  # opens the grid + the VM figure = two windows
    panel.filtering_button.click()  # opens the overlay + the bars = two windows
    panel.threshold_button.click()
    assert len(panel._figure_windows) == 5
    assert any(
        w.findChild(OffsetCorrectionCanvas) is not None for w in panel._figure_windows
    )
    assert any(w.findChild(OffsetVmCanvas) is not None for w in panel._figure_windows)
    assert any(
        w.findChild(NoiseReductionCanvas) is not None for w in panel._figure_windows
    )
    assert any(w.findChild(NoiseBarsCanvas) is not None for w in panel._figure_windows)
    assert any(w.findChild(ThresholdCanvas) is not None for w in panel._figure_windows)


def test_removal_panel_outlier_gating_and_launch(qapp: object) -> None:
    c = _loaded()
    panel = RemovalPanel(c)
    assert not panel.outlier_data_button.isEnabled()  # needs Calculate
    assert not panel.pvc_data_button.isEnabled()
    c.calculate()
    assert panel.outlier_data_button.isEnabled()
    assert panel.pvc_data_button.isEnabled()
    panel.outlier_data_button.click()
    panel.pvc_data_button.click()
    assert len(panel._figure_windows) == 2
    assert any(w.findChild(OutlierCanvas) is not None for w in panel._figure_windows)
    assert any(w.findChild(PvcDataCanvas) is not None for w in panel._figure_windows)


def test_median_panel_quality_gating_and_launch(qapp: object) -> None:
    c = _loaded()
    panel = MedianPanel(c)
    assert not panel.quality_button.isEnabled()  # needs Calculate
    assert not panel.x_stats_button.isEnabled()
    c.calculate()
    assert panel.quality_button.isEnabled()
    assert panel.x_stats_button.isEnabled()
    assert panel.y_stats_button.isEnabled()
    assert panel.z_stats_button.isEnabled()
    panel.quality_button.click()
    panel.x_stats_button.click()
    panel.y_stats_button.click()
    panel.z_stats_button.click()
    assert len(panel._figure_windows) == 4
    assert any(w.findChild(QualityCanvas) is not None for w in panel._figure_windows)
    stats = [
        w.findChild(XyzStatsCanvas)
        for w in panel._figure_windows
        if w.findChild(XyzStatsCanvas) is not None
    ]
    assert {s._lead for s in stats} == {"X", "Y", "Z"}
