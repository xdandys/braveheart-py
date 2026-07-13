"""B1/D2: the embedded rhythm-strip canvas (``LeadPanel``)."""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING

import numpy as np

from braveheart.core import Annoparams
from braveheart.gui.controller import Controller
from braveheart.gui.plots import LeadPanel
from braveheart.gui.theme import Theme, palette_for
from tests.golden import MUSE_DIR

if TYPE_CHECKING:
    from matplotlib.axes import Axes


def _loaded_controller() -> Controller:
    c = Controller()
    c.load(str(MUSE_DIR / "example1.xml"), "muse_xml")
    return c


def _rgba(color: tuple[float, float, float]) -> tuple[int, int, int]:
    return tuple(int(round(v * 255)) for v in color)  # type: ignore[return-value]


def _has_color(buf: np.ndarray, rgb: tuple[int, int, int], tol: int = 12) -> bool:
    r, g, b = rgb
    near = (
        (np.abs(buf[..., 0].astype(int) - r) <= tol)
        & (np.abs(buf[..., 1].astype(int) - g) <= tol)
        & (np.abs(buf[..., 2].astype(int) - b) <= tol)
    )
    return bool(near.any())


def test_paint_event_covers_edge_gap(qapp: object, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """The paintEvent overpaints the outer margin with fig_bg (the DPI-gap cover).

    Force a wide cover and confirm the outer strip renders as a single background
    color — this exercises the paint path that hides matplotlib's fractional-DPI
    edge gap (a stale, multicolor strip on scaled displays).
    """
    import braveheart.gui.plots.mpl_canvas as mpl_canvas

    monkeypatch.setattr(mpl_canvas, "_EDGE_COVER_PX", 15)
    c = Controller()
    c.set_theme(Theme.DARK)
    c.load(str(MUSE_DIR / "example1.xml"), "muse_xml")
    panel = LeadPanel(c)
    panel.resize(400, 320)

    img = panel.grab().toImage()
    w, h = img.width(), img.height()
    arr = np.frombuffer(img.constBits(), np.uint8).reshape(
        h, img.bytesPerLine() // 4, 4
    )[:, :w, :3]
    strip = arr[:, w - 15 :, :]
    uniques = {
        tuple(int(v) for v in row) for row in np.unique(strip.reshape(-1, 3), axis=0)
    }
    assert uniques == {_rgba(palette_for(Theme.DARK).fig_bg)}


def test_empty_canvas_renders(qapp: object) -> None:
    """Before any load the four axes exist and draw blank without error."""
    panel = LeadPanel(Controller())
    assert len(panel._axes) == 4
    panel.draw()  # must not raise
    for ax in panel._axes:
        assert not ax.lines  # nothing plotted yet
        assert not ax.collections


def test_loaded_canvas_has_trace_baseline_and_stars(qapp: object) -> None:
    """Each axis draws the zero baseline + trace (2 lines) and the R-peak stars."""
    panel = LeadPanel(_loaded_controller())
    panel.draw()
    for ax in panel._axes:
        assert len(ax.lines) >= 2  # baseline + trace
        assert len(ax.collections) >= 1  # magenta scatter


def test_canvas_uses_palette_colors(qapp: object) -> None:
    """The magenta R-peak stars and red VM trace appear in the rendered pixels."""
    panel = LeadPanel(_loaded_controller())
    panel.draw()
    buf = np.asarray(panel.buffer_rgba())
    pal = palette_for(Theme.LIGHT)
    assert _has_color(buf, _rgba(pal.rpeak_marker))  # magenta stars
    assert _has_color(buf, _rgba(pal.vm_ecg))  # red VM trace


def test_every_axis_shows_sample_number_ticks(qapp: object) -> None:
    """Each of the four axes carries its own sample-number ticks (like MATLAB)."""
    panel = LeadPanel(_loaded_controller())
    panel.draw()
    for ax in panel._axes:
        labels = [t.get_text() for t in ax.get_xticklabels() if t.get_visible()]
        assert "0" in labels  # sample-index axis, starting at 0
        assert len([label for label in labels if label]) >= 6  # denser than default


def test_axis_chrome_follows_theme(qapp: object) -> None:
    """Spines/ticks recolor to the theme foreground so they read in dark mode."""
    from matplotlib.colors import to_rgb

    c = _loaded_controller()
    panel = LeadPanel(c)
    panel.draw()
    spine = panel._axes[-1].spines["bottom"]
    assert np.allclose(
        to_rgb(spine.get_edgecolor()), palette_for(Theme.LIGHT).vert_lines
    )

    c.toggle_theme()  # subscribed → retheme/refresh
    panel.draw()
    assert np.allclose(
        to_rgb(spine.get_edgecolor()), palette_for(Theme.DARK).vert_lines
    )


def test_theme_toggle_changes_background(qapp: object) -> None:
    """Light and dark render with different figure backgrounds; stars stay magenta."""
    c = _loaded_controller()
    panel = LeadPanel(c)
    panel.draw()
    light = np.asarray(panel.buffer_rgba()).copy()

    c.toggle_theme()  # panel is subscribed to theme_changed → retheme/refresh
    panel.draw()
    dark = np.asarray(panel.buffer_rgba()).copy()

    # The figure corner (outside the axes) tracks fig_bg: white light vs grey dark.
    assert tuple(light[0, 0, :3]) != tuple(dark[0, 0, :3])
    assert light[0, 0, :3].mean() > dark[0, 0, :3].mean()
    # Magenta R-peak markers are theme-invariant.
    assert _has_color(dark, _rgba(palette_for(Theme.DARK).rpeak_marker))


# -- D2: PVC-triangle / outlier-circle glyphs (= graph_outliers_pvcs.m) ---------------


def _flagged_controller() -> Controller:
    """example2.xml calculated with the Auto boxes off, so its flagged beats survive.

    (1 PVC + 3 outliers among 10 beats — see tests/gui/test_beat_list.py.)
    """
    c = Controller()
    c.set_params_provider(
        lambda: dataclasses.replace(Annoparams(), pvc_removal=0, outlier_removal=0)
    )
    c.load(str(MUSE_DIR / "example2.xml"), "muse_xml")
    c.calculate()
    return c


def _glyph_offsets(ax: Axes, marker_count: int) -> np.ndarray:
    """The x-coordinates of the scatter collection holding ``marker_count`` points."""
    for collection in ax.collections:
        offsets = collection.get_offsets()
        if len(offsets) == marker_count:
            return np.asarray(offsets)[:, 0]
    raise AssertionError(f"no scatter with {marker_count} points")


def test_flagged_beats_get_glyphs_on_every_axis(qapp: object) -> None:
    """A hollow circle per outlier and a hollow triangle per PVC, at their R peaks."""
    c = _flagged_controller()
    panel = LeadPanel(c)
    beats = c.state.beats
    assert beats is not None

    outliers = np.asarray(beats.QRS[beats.outlier])
    pvcs = np.asarray(beats.QRS[beats.pvc])
    assert (len(outliers), len(pvcs)) == (3, 1)

    for ax in panel._axes:  # noqa: SLF001 - the canvas owns its axes
        np.testing.assert_array_equal(_glyph_offsets(ax, len(outliers)), outliers)
        np.testing.assert_array_equal(_glyph_offsets(ax, len(pvcs)), pvcs)


def test_glyphs_are_hollow_and_theme_colored(qapp: object) -> None:
    """Edge-only markers (MATLAB sets MarkerEdgeColor, no face), in palette colors."""
    c = _flagged_controller()
    panel = LeadPanel(c)
    panel.draw()
    palette = palette_for(Theme.LIGHT)

    ax = panel._axes[0]  # noqa: SLF001
    for count in (3, 1):  # outliers, then the PVC
        collection = next(
            col for col in ax.collections if len(col.get_offsets()) == count
        )
        assert collection.get_facecolor().size == 0  # unfilled

    buf = np.asarray(panel.buffer_rgba())
    assert _has_color(buf, _rgba(palette.outlier_marker))
    assert _has_color(buf, _rgba(palette.pvc_marker))


def test_no_glyphs_when_nothing_is_flagged(qapp: object) -> None:
    """With the Auto boxes at their defaults the flagged beats are gone, not ringed."""
    c = Controller()
    c.load(str(MUSE_DIR / "example2.xml"), "muse_xml")
    c.calculate()
    panel = LeadPanel(c)

    beats = c.state.beats
    assert beats is not None
    assert not beats.pvc.any() and not beats.outlier.any()
    for ax in panel._axes:  # noqa: SLF001
        # Only the R-peak stars remain, one collection of 7 (the surviving beats).
        assert [len(col.get_offsets()) for col in ax.collections] == [7]
