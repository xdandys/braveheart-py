"""G2: the Summary figure (main report) = ``summary_figure.m``.

Pure view canvas over already-golden ``AppState`` data, so the numeric checks are:
(1) structure — trace/marker/label counts on the median panel and the four strips;
(2) **auto parity** — the text-block numbers (X/Y/Z correlation, good-quality
probability, QRS, QT) equal what the library stored in ``state``, which is the
"GUI number == library number" lever ``PORTING-GUI.md`` calls the highest parity risk
of the figures. The visual match is the human eye-test.
"""

from __future__ import annotations

import re

import numpy as np

from braveheart.gui.controller import Controller
from braveheart.gui.panels.figure_bar import FigureBar
from braveheart.gui.plots.summary import SummaryCanvas
from tests.golden import MUSE_DIR


def _loaded() -> Controller:
    c = Controller()
    c.load(str(MUSE_DIR / "example1.xml"), "muse_xml")
    return c


def _calculated() -> Controller:
    c = _loaded()
    c.calculate()
    return c


# -- blank state -------------------------------------------------------------------


def test_blank_before_calculate(qapp: object) -> None:
    """Loaded but not calculated → every panel blank (no traces, no crash)."""
    canvas = SummaryCanvas(_loaded())
    assert len(canvas._ax_top.lines) == 0
    for ax in canvas._ax_strips:
        assert len(ax.lines) == 0


def test_populated_after_calculate(qapp: object) -> None:
    canvas = SummaryCanvas(_loaded())
    canvas.controller.calculate()
    canvas.refresh()
    assert len(canvas._ax_top.lines) > 0
    for ax in canvas._ax_strips:
        assert len(ax.lines) > 0


# -- structure ---------------------------------------------------------------------


def test_median_panel_structure(qapp: object) -> None:
    """Median panel: 4 traces (VM/X/Y/Z) + 3 ref lines (0, ±0.05) + 3 fiducials, and
    a legend with the eight named entries."""
    canvas = SummaryCanvas(_calculated())
    ax = canvas._ax_top
    # 4 traces + zero + 2×0.05 + 3 fiducials = 10 Line2D.
    assert len(ax.lines) == 10
    assert ax.get_legend() is not None
    legend_labels = [t.get_text() for t in ax.get_legend().get_texts()]
    assert legend_labels == [
        "VM", "X", "Y", "Z", "QRS Start", "QRS End", "Tend", "0.05 mV",
    ]  # fmt: skip


def test_four_strips_have_scatter(qapp: object) -> None:
    """Each of the four rhythm strips carries the R-peak scatter (one collection)."""
    canvas = SummaryCanvas(_calculated())
    assert len(canvas._ax_strips) == 4
    for ax in canvas._ax_strips:
        assert len(ax.collections) == 1  # the scatter
    # VM strip is the only one with an x-axis label, and no zero line (3 -> VM).
    assert canvas._ax_strips[3].get_xlabel() == "Samples"
    assert [ax.get_ylabel() for ax in canvas._ax_strips] == [
        "X (mV)", "Y (mV)", "Z (mV)", "VM (mV)",
    ]  # fmt: skip


def test_pvc_outlier_labels(qapp: object) -> None:
    """PVC/Out text labels appear on every strip, one per removed beat.

    ``example1`` has no removals, so inject two PVC + one outlier removal (the same
    ``QRS_rem_*`` sample indices the ``ovrbeats`` round-trip accumulates) to exercise
    the labeling path, then count the labels per strip.
    """
    import dataclasses

    c = _calculated()
    beats = c.state.beats
    assert beats is not None
    c.state.beats = dataclasses.replace(
        beats,
        QRS_rem_pvc=beats.QRS[[1, 3]].astype(np.intp),
        QRS_rem_outlier=beats.QRS[[5]].astype(np.intp),
    )
    canvas = SummaryCanvas(c)
    for ax in canvas._ax_strips:
        texts = [t.get_text() for t in ax.texts]
        assert texts.count(" PVC") == 2
        assert texts.count(" Out") == 1


# -- auto parity (the key check) ---------------------------------------------------


def test_text_block_matches_library(qapp: object) -> None:
    """The median-panel text block's numbers equal the library values in ``state``."""
    c = _calculated()
    canvas = SummaryCanvas(c)
    median_vcg = c.state.median_vcg
    medianbeat = c.state.medianbeat
    corr = c.state.correlation_test
    quality = c.state.quality
    assert median_vcg is not None and medianbeat is not None
    assert corr is not None and quality is not None

    # Find the multi-line text block among the axes texts.
    block = next(
        t.get_text()
        for t in canvas._ax_top.texts
        if "Cross Correlation" in t.get_text()
    )
    nums = [float(x) for x in re.findall(r"-?\d+\.?\d*", block)]
    # [corr.x, corr.y, corr.z, prob%, QRS, QT] plus the "0.05 mV" digits are NOT in the
    # block; the block itself has exactly these six numbers.
    cx, cy, cz, prob_pct, qrs_ms, qt_ms = nums

    hz = median_vcg.hz
    qon, qoff, tend = medianbeat.Q.item(), medianbeat.S.item(), medianbeat.Tend.item()
    assert cx == round(corr.x, 3)
    assert cy == round(corr.y, 3)
    assert cz == round(corr.z, 3)
    np.testing.assert_allclose(prob_pct, round(100 * quality.prob_value, 1), atol=0.05)
    np.testing.assert_allclose(qrs_ms, round((qoff - qon) * (1000 / hz)), atol=0.5)
    np.testing.assert_allclose(qt_ms, round((tend - qon) * (1000 / hz)), atol=0.5)


def test_strip_trace_is_signal_verbatim(qapp: object) -> None:
    """The X strip's trace equals ``state.vcg.X`` sample-for-sample."""
    c = _calculated()
    canvas = SummaryCanvas(c)
    vcg = c.state.vcg
    assert vcg is not None
    y = np.asarray(canvas._ax_strips[0].lines[0].get_ydata(), dtype=float)
    np.testing.assert_allclose(y, np.asarray(vcg.X, dtype=float).ravel(), atol=1e-12)


# -- chart contract ----------------------------------------------------------------


def test_export_name_and_title(qapp: object) -> None:
    c = _calculated()
    canvas = SummaryCanvas(c)
    assert canvas.export_name() == "example1"  # MATLAB saves "<name>.png", no suffix
    assert canvas.window_title() == "example1 — Summary"
    assert canvas.preferred_window_size() == (1200, 900)


def test_export_image_is_600dpi(qapp: object) -> None:
    image = SummaryCanvas(_calculated()).export_image()
    assert image is not None and not image.isNull()
    assert image.width() > 1500


def test_make_twin(qapp: object) -> None:
    canvas = SummaryCanvas(_calculated())
    twin = canvas._make_twin()
    assert isinstance(twin, SummaryCanvas)


# -- FigureBar wiring --------------------------------------------------------------


def test_figure_bar_summary_gating(qapp: object) -> None:
    """Summary button disabled until Calculate, then enabled."""
    c = Controller()
    bar = FigureBar(c)
    assert not bar.summary_button.isEnabled()
    c.load(str(MUSE_DIR / "example1.xml"), "muse_xml")
    assert not bar.summary_button.isEnabled()  # loaded, not calculated
    c.calculate()
    assert bar.summary_button.isEnabled()


def test_figure_bar_summary_opens(qapp: object) -> None:
    c = _calculated()
    bar = FigureBar(c)
    bar.summary_button.click()
    assert len(bar._figure_windows) == 1
    assert bar._figure_windows[0].findChild(SummaryCanvas) is not None
