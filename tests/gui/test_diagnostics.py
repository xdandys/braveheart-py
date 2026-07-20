"""H1: the four diagnostic popups (noise reduction / threshold / outlier / quality).

Pure view canvases over already-golden library outputs, so the checks are:
(1) blank before their gate (loaded / calculated), populated after;
(2) **auto parity** — bar colors / heights / printed values equal the controller's
    diagnostic bundles, which come straight from ``noise_test`` / ``VCG.peaks`` /
    ``find_outliers`` / the ``Quality`` object (the "GUI number == library number");
(3) chart contract (export name/size, ``_make_twin``);
(4) button wiring + gating on the three panels.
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
from braveheart.gui.plots.outlier_diag import _ROWS, OutlierCanvas, _fmt
from braveheart.gui.plots.quality_dashboard import _CELLS, QualityCanvas
from braveheart.gui.plots.threshold_detection import ThresholdCanvas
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


def test_outlier_chart_contract(qapp: object) -> None:
    canvas = OutlierCanvas(_calculated())
    assert canvas.export_name() == "example1_outliers"
    assert isinstance(canvas._make_twin(), OutlierCanvas)
    assert canvas.export_image().width() > 1500  # type: ignore[union-attr]


# == Button wiring + gating ========================================================


def test_load_panel_diag_gating_and_launch(qapp: object) -> None:
    c = Controller()
    panel = LoadPanel(c)
    assert not panel.filtering_button.isEnabled()
    assert not panel.threshold_button.isEnabled()
    c.load(str(MUSE_DIR / "example1.xml"), "muse_xml")
    assert panel.filtering_button.isEnabled()  # loaded is enough (no Calculate)
    assert panel.threshold_button.isEnabled()
    panel.filtering_button.click()  # opens the overlay + the bars = two windows
    panel.threshold_button.click()
    assert len(panel._figure_windows) == 3
    assert any(
        w.findChild(NoiseReductionCanvas) is not None for w in panel._figure_windows
    )
    assert any(w.findChild(NoiseBarsCanvas) is not None for w in panel._figure_windows)
    assert any(w.findChild(ThresholdCanvas) is not None for w in panel._figure_windows)


def test_removal_panel_outlier_gating_and_launch(qapp: object) -> None:
    c = _loaded()
    panel = RemovalPanel(c)
    assert not panel.outlier_data_button.isEnabled()  # needs Calculate
    c.calculate()
    assert panel.outlier_data_button.isEnabled()
    panel.outlier_data_button.click()
    assert len(panel._figure_windows) == 1
    assert panel._figure_windows[0].findChild(OutlierCanvas) is not None


def test_median_panel_quality_gating_and_launch(qapp: object) -> None:
    c = _loaded()
    panel = MedianPanel(c)
    assert not panel.quality_button.isEnabled()  # needs Calculate
    c.calculate()
    assert panel.quality_button.isEnabled()
    panel.quality_button.click()
    assert len(panel._figure_windows) == 1
    assert panel._figure_windows[0].findChild(QualityCanvas) is not None
