"""G3: the Normal Values figure = ``normal_range_figure.m``.

Pure view canvas over already-golden ``AppState`` data, so the checks are (1) structure
— 10 panels with the right projections and artists; (2) **auto parity** — each panel's
value label equals ``state.geh``'s value and the red/black decision equals
``state.abnormal_vals``; (3) the chart contract + FigureBar wiring. The visual match is
the human eye-test.
"""

from __future__ import annotations

import dataclasses

from braveheart.gui.controller import Controller
from braveheart.gui.panels.figure_bar import FigureBar
from braveheart.gui.plots.normal_ranges import _PANELS, _RED, NormalRangesCanvas
from braveheart.gui.readouts import format_matlab
from braveheart.metrics import NormalVals
from tests.golden import MUSE_DIR

_POLAR_FIELDS = {"svg_area_az", "svg_area_el", "qrst_angle_area", "qrst_angle_peak"}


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
    canvas = NormalRangesCanvas(_loaded())
    for ax in canvas._axes:
        assert len(ax.lines) == 0


def test_populated_after_calculate(qapp: object) -> None:
    canvas = NormalRangesCanvas(_calculated())
    for ax in canvas._axes:
        assert len(ax.lines) > 0


# -- structure ---------------------------------------------------------------------


def test_panel_count_and_projections(qapp: object) -> None:
    """10 panels; the four angle fields are polar, the other six cartesian."""
    canvas = NormalRangesCanvas(_calculated())
    assert len(canvas._axes) == 10
    assert len(_PANELS) == 10
    # The 10 range fields are exactly NormalVals.labels()[5:] (same as readouts).
    assert [p[0] for p in _PANELS] == NormalVals.labels()[5:]
    for ax, (field, _label, _kind) in zip(canvas._axes, _PANELS, strict=True):
        is_polar = ax.name == "polar"
        assert is_polar == (field in _POLAR_FIELDS)


def test_suptitle_demographics(qapp: object) -> None:
    """The super-title reflects the raw demographics (N/A when the file has none)."""
    c = _calculated()
    canvas = NormalRangesCanvas(c)
    title = canvas._figure._suptitle.get_text()
    assert title.startswith("Selected Normal Ranges: Age = ")
    # example1 has no demographics pulled → all N/A.
    assert "Sex = N/A" in title
    assert "Race = N/A" in title


# -- auto parity (the key check) ---------------------------------------------------


def test_value_labels_match_library(qapp: object) -> None:
    """Each panel shows ``format_matlab(geh.<field>, 1)`` among its text labels."""
    c = _calculated()
    canvas = NormalRangesCanvas(c)
    geh = c.state.geh
    assert geh is not None
    for ax, (field, _label, _kind) in zip(canvas._axes, _PANELS, strict=True):
        expected = format_matlab(float(getattr(geh, field)), 1)
        texts = [t.get_text() for t in ax.texts]
        assert expected in texts, f"{field}: {expected!r} not in {texts}"


def test_abnormal_field_is_red(qapp: object) -> None:
    """example1's SVG Magnitude is out of range → its patient line is red; an in-range
    field is not."""
    c = _calculated()
    assert c.state.abnormal_vals is not None
    assert c.state.abnormal_vals.svg_area_mag != 0  # out of range in example1
    canvas = NormalRangesCanvas(c)
    mag_ax = canvas._axes[0]  # svg_area_mag panel
    assert any(tuple(line.get_color()) == _RED for line in mag_ax.lines)

    # SVG Azimuth is in range in example1 → no red patient line.
    assert c.state.abnormal_vals.svg_area_az == 0
    az_ax = canvas._axes[1]
    assert all(tuple(line.get_color()) != _RED for line in az_ax.lines)


def test_red_tracks_injected_abnormality(qapp: object) -> None:
    """Forcing a field's abnormal flag flips its panel red (the join is name-keyed)."""
    c = _calculated()
    assert c.state.abnormal_vals is not None
    c.state.abnormal_vals = dataclasses.replace(
        c.state.abnormal_vals, qrst_angle_area=1.0
    )
    canvas = NormalRangesCanvas(c)
    qrst_ax = canvas._axes[8]  # qrst_angle_area panel
    assert any(tuple(line.get_color()) == _RED for line in qrst_ax.lines)


# -- chart contract ----------------------------------------------------------------


def test_export_name_and_title(qapp: object) -> None:
    canvas = NormalRangesCanvas(_calculated())
    assert canvas.export_name() == "example1_normal_ranges"
    assert canvas.window_title() == "example1 — Normal Ranges"
    assert canvas.preferred_window_size() == (1500, 500)


def test_export_image_is_600dpi(qapp: object) -> None:
    image = NormalRangesCanvas(_calculated()).export_image()
    assert image is not None and not image.isNull()
    assert image.width() > 1500


def test_make_twin(qapp: object) -> None:
    twin = NormalRangesCanvas(_calculated())._make_twin()
    assert isinstance(twin, NormalRangesCanvas)


# -- FigureBar wiring --------------------------------------------------------------


def test_figure_bar_normal_gating(qapp: object) -> None:
    c = Controller()
    bar = FigureBar(c)
    assert not bar.normal_range_button.isEnabled()
    c.load(str(MUSE_DIR / "example1.xml"), "muse_xml")
    assert not bar.normal_range_button.isEnabled()  # loaded, not calculated
    c.calculate()
    assert bar.normal_range_button.isEnabled()


def test_figure_bar_normal_opens(qapp: object) -> None:
    bar = FigureBar(_calculated())
    bar.normal_range_button.click()
    assert len(bar._figure_windows) == 1
    assert bar._figure_windows[0].findChild(NormalRangesCanvas) is not None
