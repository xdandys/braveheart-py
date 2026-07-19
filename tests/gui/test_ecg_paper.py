"""G1: the Section-7 ECG-paper viewers (12-Lead / X,Y,Z / Median Beats) + Gridlines.

These are pure view canvases — every sample is read straight from already-golden
``AppState`` data, so there is no numeric oracle beyond "the trace is the lead verbatim"
(checked below by detrending). The rest is structural: trace/label counts, grid gating
by the dropdown, the 600-DPI Save export, and the ``FigureBar`` wiring. The visual match
is the human eye-test.
"""

from __future__ import annotations

import numpy as np

from braveheart.gui.controller import Controller
from braveheart.gui.panels.figure_bar import FigureBar
from braveheart.gui.plots.ecg_paper import (
    MedianEcgCanvas,
    TwelveLeadCanvas,
    XyzEcgCanvas,
    _cal_pulse,
)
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


def test_all_blank_before_load(qapp: object) -> None:
    """With no data, every viewer renders blank (no traces, no grid, no crash)."""
    c = Controller()
    for cls in (TwelveLeadCanvas, XyzEcgCanvas, MedianEcgCanvas):
        canvas = cls(c)
        assert canvas._layout() is None
        assert len(canvas._ax.lines) == 0
        assert len(canvas._ax.collections) == 0


def test_median_blank_until_calculate(qapp: object) -> None:
    """The median figure needs Calculate (median_12l + median_vcg); not just Load."""
    c = _loaded()
    canvas = MedianEcgCanvas(c)
    assert canvas._layout() is None  # loaded but not calculated
    c.calculate()
    canvas.refresh()
    assert canvas._layout() is not None


# -- structure ---------------------------------------------------------------------


def test_twelve_lead_draws_12_leads(qapp: object) -> None:
    """12 stacked traces + 12 labels, in clinical order (I at top, V6 at bottom)."""
    canvas = TwelveLeadCanvas(_loaded())
    assert len(canvas._ax.lines) == 12
    assert [t.get_text() for t in canvas._ax.texts] == [
        "I", "II", "III", "avR", "avL", "avF",
        "V1", "V2", "V3", "V4", "V5", "V6",
    ]  # fmt: skip


def test_xyz_draws_4_leads(qapp: object) -> None:
    """4 stacked traces X,Y,Z,VM (top→bottom) + 4 labels."""
    canvas = XyzEcgCanvas(_loaded())
    assert len(canvas._ax.lines) == 4
    assert [t.get_text() for t in canvas._ax.texts] == ["X", "Y", "Z", "VM"]


def test_median_draws_4_rows_16_beats(qapp: object) -> None:
    """4 row-traces (each 4 NaN-separated beats) => 4 Line2D but 16 column labels."""
    canvas = MedianEcgCanvas(_calculated())
    assert len(canvas._ax.lines) == 4
    labels = [t.get_text() for t in canvas._ax.texts]
    assert len(labels) == 16
    # Rows bottom→top as built; labels are appended row by row.
    assert labels == [
        "X", "Y", "Z", "VM",
        "V3", "V4", "V5", "V6",
        "avL", "avR", "V1", "V2",
        "I", "II", "III", "avF",
    ]  # fmt: skip


def test_trace_is_the_lead_verbatim(qapp: object) -> None:
    """Numeric check: the top trace (lead I) equals ``state.ecg.I`` up to its offset.

    Detrend by subtracting each series' first lead-region sample so the constant
    vertical offset cancels; what remains must match the golden lead sample-for-sample.
    """
    c = _loaded()
    canvas = TwelveLeadCanvas(c)
    ecg = c.state.ecg
    assert ecg is not None
    pulse_len = _cal_pulse(ecg.sample_time()).size
    y = np.asarray(canvas._ax.lines[0].get_ydata(), dtype=float)
    lead_region = y[pulse_len:]  # 12-lead has no trailing pad
    lead = np.asarray(ecg.I, dtype=float).ravel()
    np.testing.assert_allclose(
        lead_region - lead_region[0], lead - lead[0], rtol=0.0, atol=1e-9
    )


# -- gridlines ---------------------------------------------------------------------


def test_grid_gating(qapp: object) -> None:
    """Dropdown → collections: All=minor+major, Maj=major, Min=minor, No=none."""
    c = _loaded()
    assert len(TwelveLeadCanvas(c, True, True)._ax.collections) == 2
    assert len(TwelveLeadCanvas(c, True, False)._ax.collections) == 1
    assert len(TwelveLeadCanvas(c, False, True)._ax.collections) == 1
    assert len(TwelveLeadCanvas(c, False, False)._ax.collections) == 0


def test_make_twin_copies_grid_flags(qapp: object) -> None:
    """Pop-out inherits the launch-time grid setting, not the defaults."""
    canvas = XyzEcgCanvas(_loaded(), majorgrid=True, minorgrid=False)
    twin = canvas._make_twin()
    assert isinstance(twin, XyzEcgCanvas)
    assert twin._majorgrid is True
    assert twin._minorgrid is False


# -- chart contract ----------------------------------------------------------------


def test_export_names(qapp: object) -> None:
    """PNG stems = file stem + the MATLAB save suffix."""
    c = _calculated()
    assert TwelveLeadCanvas(c).export_name() == "example1_12lead_ecg"
    assert XyzEcgCanvas(c).export_name() == "example1_xyz_ecg"
    assert MedianEcgCanvas(c).export_name() == "example1_median_beats"


def test_window_title_and_size(qapp: object) -> None:
    canvas = TwelveLeadCanvas(_loaded())
    assert canvas.window_title() == "example1 — 12-Lead ECG"
    assert canvas.preferred_window_size() == (1150, 1050)


def test_export_image_is_600dpi(qapp: object) -> None:
    """Right-click Save renders a large (600-DPI) image, not a screen grab."""
    image = TwelveLeadCanvas(_loaded()).export_image()
    assert image is not None and not image.isNull()
    assert image.width() > 1500


# -- FigureBar wiring --------------------------------------------------------------


def test_figure_bar_button_gating(qapp: object) -> None:
    """12L/XYZ enable on Load; Med. Beats only after Calculate."""
    c = Controller()
    bar = FigureBar(c)
    assert not bar.view_12lead_button.isEnabled()
    assert not bar.view_xyz_button.isEnabled()
    assert not bar.view_median_button.isEnabled()

    c.load(str(MUSE_DIR / "example1.xml"), "muse_xml")
    assert bar.view_12lead_button.isEnabled()
    assert bar.view_xyz_button.isEnabled()
    assert not bar.view_median_button.isEnabled()

    c.calculate()
    assert bar.view_median_button.isEnabled()


def test_figure_bar_open_retains_window(qapp: object) -> None:
    """Launching a viewer snapshots the grid flags and retains the window."""
    c = _loaded()
    bar = FigureBar(c)
    bar.grid_combo.setCurrentIndex(1)  # "Maj Grid" → (True, False)
    bar._open(TwelveLeadCanvas)
    assert len(bar._figure_windows) == 1
    canvas = bar._figure_windows[0].findChild(TwelveLeadCanvas)
    assert canvas is not None
    assert canvas._majorgrid is True
    assert canvas._minorgrid is False
