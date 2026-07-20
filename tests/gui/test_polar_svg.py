"""G3: the Polar SVG figure = ``polar_figures.m``.

Pure view canvas over already-golden ``AppState`` data. Checks: (1) structure — the 1×4
layout (3 polar + 1 legend), the SVG/QRS/T vectors, the QRST spokes, the 8-entry legend;
(2) **auto parity** — the summary lines carry ``state.geh`` values and turn red exactly
when ``state.abnormal_vals`` says so; (3) chart contract + FigureBar wiring. The visual
match is the human eye-test.
"""

from __future__ import annotations

import dataclasses

from braveheart.gui.controller import Controller
from braveheart.gui.panels.figure_bar import FigureBar
from braveheart.gui.plots.polar_svg import _RED, PolarSvgCanvas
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
    canvas = PolarSvgCanvas(_loaded())
    for ax in (canvas._ax_frontal, canvas._ax_transverse, canvas._ax_qrst):
        assert len(ax.lines) == 0


def test_populated_after_calculate(qapp: object) -> None:
    canvas = PolarSvgCanvas(_calculated())
    for ax in (canvas._ax_frontal, canvas._ax_transverse, canvas._ax_qrst):
        assert len(ax.lines) > 0


# -- structure ---------------------------------------------------------------------


def test_layout(qapp: object) -> None:
    """Three polar axes + one cartesian legend axis."""
    canvas = PolarSvgCanvas(_calculated())
    assert canvas._ax_frontal.name == "polar"
    assert canvas._ax_transverse.name == "polar"
    assert canvas._ax_qrst.name == "polar"
    assert canvas._ax_legend.name == "rectilinear"
    assert canvas._ax_frontal.get_title() == "Frontal Plane (XY)"
    assert canvas._ax_transverse.get_title() == "Transverse Plane (XZ)"
    assert canvas._ax_qrst.get_title() == "3D QRST Angles"


def test_plane_vectors_and_band(qapp: object) -> None:
    """Each plane carries the three SVG/QRS/T vector spokes + the yellow band wedge."""
    canvas = PolarSvgCanvas(_calculated())
    for ax in (canvas._ax_frontal, canvas._ax_transverse):
        assert len(ax.lines) == 3  # SVG, QRS, T
        assert len(ax.collections) >= 1  # the fill_between band


def test_qrst_has_four_spokes(qapp: object) -> None:
    """Two orange normal-limit spokes + two black patient spokes (area/peak)."""
    canvas = PolarSvgCanvas(_calculated())
    assert len(canvas._ax_qrst.lines) == 4


def test_legend_entries(qapp: object) -> None:
    canvas = PolarSvgCanvas(_calculated())
    legend = canvas._ax_legend.get_legend()
    assert legend is not None
    labels = [t.get_text() for t in legend.get_texts()]
    assert labels == [
        "Area SVG", "Area QRS", "Area T", "Area QRST Angle", "Peak QRST Angle",
        "Normal Range - SVG", "Normal Limit - Area QRST Angle",
        "Normal Limit - Peak QRST Angle",
    ]  # fmt: skip


# -- auto parity -------------------------------------------------------------------


def test_summary_lines_match_library(qapp: object) -> None:
    """The three SVG summary lines carry the geh values; red iff abnormal."""
    c = _calculated()
    geh = c.state.geh
    abn = c.state.abnormal_vals
    assert geh is not None and abn is not None
    canvas = PolarSvgCanvas(c)
    texts = {t.get_text(): tuple(t.get_color()) for t in canvas._ax_legend.texts}

    mag = f"SVG Magnitude = {geh.svg_area_mag:.1f} mv*ms"
    assert mag in texts
    # example1's SVG magnitude is out of range → the line is red.
    assert abn.svg_area_mag != 0
    assert texts[mag] == _RED

    az = f"SVG Azimuth = {geh.svg_area_az:.1f} deg"
    assert az in texts
    assert abn.svg_area_az == 0
    assert texts[az] != _RED  # in range → theme foreground, not red


def test_summary_red_tracks_injected_abnormality(qapp: object) -> None:
    c = _calculated()
    geh = c.state.geh
    assert geh is not None and c.state.abnormal_vals is not None
    c.state.abnormal_vals = dataclasses.replace(c.state.abnormal_vals, svg_area_el=-1.0)
    canvas = PolarSvgCanvas(c)
    el = f"SVG Elevation = {geh.svg_area_el:.1f} deg"
    color = next(
        tuple(t.get_color()) for t in canvas._ax_legend.texts if t.get_text() == el
    )
    assert color == _RED


# -- chart contract ----------------------------------------------------------------


def test_export_name_and_title(qapp: object) -> None:
    canvas = PolarSvgCanvas(_calculated())
    assert canvas.export_name() == "example1_polar_svg"
    assert canvas.window_title() == "example1 — Polar SVG"
    assert canvas.preferred_window_size() == (2100, 400)


def test_export_image_is_600dpi(qapp: object) -> None:
    image = PolarSvgCanvas(_calculated()).export_image()
    assert image is not None and not image.isNull()
    assert image.width() > 1500


def test_make_twin(qapp: object) -> None:
    twin = PolarSvgCanvas(_calculated())._make_twin()
    assert isinstance(twin, PolarSvgCanvas)


# -- FigureBar wiring --------------------------------------------------------------


def test_figure_bar_polar_gating(qapp: object) -> None:
    c = Controller()
    bar = FigureBar(c)
    assert not bar.polar_button.isEnabled()
    c.load(str(MUSE_DIR / "example1.xml"), "muse_xml")
    assert not bar.polar_button.isEnabled()
    c.calculate()
    assert bar.polar_button.isEnabled()


def test_figure_bar_polar_opens(qapp: object) -> None:
    bar = FigureBar(_calculated())
    bar.polar_button.click()
    assert len(bar._figure_windows) == 1
    assert bar._figure_windows[0].findChild(PolarSvgCanvas) is not None
