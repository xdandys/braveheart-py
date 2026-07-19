"""E1: the VCG-loop widget and its page wiring (``VcgLoopView`` / the VCG page).

Runs under the ``offscreen`` platform, where OpenGL cannot initialize — so the view
takes its no-GL fallback and these tests assert on the widget's state and on the
:class:`LoopScene` it still builds, never on rendered 3D pixels. The loop's *geometry*
is pinned separately in ``test_vcg_scene.py``; the human eye-test covers the rendering
(see ``PORTING-GUI.md`` §6).
"""

from __future__ import annotations

import numpy as np
import pytest

from braveheart.gui.controller import Controller
from braveheart.gui.panels.vcg_page import VectorcardiogramPage
from braveheart.gui.plots import gl_available
from braveheart.gui.plots.vcg_loop_gl import FullVcgWindow, VcgLoopView
from braveheart.gui.plots.vcg_scene import (
    DEFAULT_VIEW,
    FRONTAL_VIEW,
    ORBIT_STEP,
    SAGITAL_VIEW,
    TRANSVERSE_VIEW,
    LoopView,
)
from braveheart.gui.theme import Theme, palette_for
from tests.golden import MUSE_DIR

_ECG = "example2.xml"  # the ECG the MATLAB GUI references were captured on


def _loaded() -> Controller:
    c = Controller()
    c.load(str(MUSE_DIR / _ECG), "muse_xml")
    return c


def _calculated() -> Controller:
    c = _loaded()
    c.calculate()
    return c


# -- the invariant the whole no-GL strategy rests on ---------------------------------


def test_gl_is_unavailable_under_the_offscreen_platform(qapp: object) -> None:
    """If this ever flips, fail here — not with a RuntimeError deep in a window render.

    The suite runs offscreen, which has no GL context; the 3D views must know that and
    take their fallback rather than let pyqtgraph raise in `initializeGL`.
    """
    assert gl_available() is False


def test_loop_view_falls_back_without_gl_and_still_renders(qapp: object) -> None:
    view = VcgLoopView(Controller())
    assert view._gl is None  # the GLPlaceholder stood in
    assert not view.grab().isNull()


# -- the scene is built even on the fallback path ------------------------------------


def test_scene_is_none_before_calculate_and_present_after(qapp: object) -> None:
    controller = _loaded()
    view = VcgLoopView(controller)
    assert view.scene is None  # Load fills the rhythm strip, not the loop

    controller.calculate()
    assert view.scene is not None  # the state_changed subscription rebuilt it
    assert {p.name for p in view.scene.polylines} == {"QRS Loop", "T Loop"}


def test_a_new_load_blanks_the_loop_again(qapp: object) -> None:
    controller = _calculated()
    view = VcgLoopView(controller)
    assert view.scene is not None

    controller.load(str(MUSE_DIR / "example1.xml"), "muse_xml")
    assert view.scene is None  # _clear_results nulled the median beat


def test_theme_toggle_recolors_the_scene(qapp: object) -> None:
    controller = _calculated()
    view = VcgLoopView(controller)
    assert view.scene is not None
    assert view.scene.bg == palette_for(Theme.LIGHT).fig_bg

    controller.set_theme(Theme.DARK)
    assert view.scene is not None
    assert view.scene.bg == palette_for(Theme.DARK).fig_bg


# -- camera -------------------------------------------------------------------------


def test_view_presets_are_stored(qapp: object) -> None:
    view = VcgLoopView(_calculated())
    view.apply_view(FRONTAL_VIEW)
    assert view._view == FRONTAL_VIEW
    view.apply_view(SAGITAL_VIEW)
    assert view._view == SAGITAL_VIEW
    assert view._view.roll != 0.0  # L Sagital carries MATLAB's CameraUpVector as a roll


def test_camera_moves_are_no_ops_without_gl(qapp: object) -> None:
    """The pad and the presets must not explode on the fallback path."""
    view = VcgLoopView(_calculated())
    view.orbit(ORBIT_STEP, 0.0)
    view.roll(ORBIT_STEP)
    view.reset_view()


# -- page wiring ---------------------------------------------------------------------


def test_page_embeds_the_loop_and_drops_the_placeholder(qapp: object) -> None:
    page = VectorcardiogramPage(Controller())
    assert isinstance(page.loop_view, VcgLoopView)
    assert not hasattr(page, "plot_area")


def test_square_axes_checkbox_restretches_the_scene(qapp: object) -> None:
    page = VectorcardiogramPage(_calculated())
    scene = page.loop_view.scene
    assert scene is not None
    np.testing.assert_array_equal(scene.scale, np.ones(3))  # checked by default

    page.vis_checks["Square Axes"].setChecked(False)
    scene = page.loop_view.scene
    assert scene is not None
    assert not np.allclose(scene.scale, 1.0)  # daspect('auto') stretched the axes


def test_overlay_checkbox_defaults_match_the_fig(qapp: object) -> None:
    page = VectorcardiogramPage(_calculated())
    view = page.loop_view
    # _VIS_OPTIONS_CHECKED: Vectors / Axes-at-Origin / Legend on; Prop / Speed off.
    assert view._vectors and view._legend and view._axes_at_origin
    assert not view._propagation and not view._speed


def test_propagation_checkbox_adds_the_start_dots(qapp: object) -> None:
    page = VectorcardiogramPage(_calculated())
    assert page.loop_view.scene is not None
    assert page.loop_view.scene.dots == ()

    page.vis_checks["Propagation"].setChecked(True)
    scene = page.loop_view.scene
    assert scene is not None
    assert {d.name for d in scene.dots} == {"Start QRS Loop", "Start T Loop"}


def test_speed_checkbox_replaces_the_loop_with_the_speed_overlay(qapp: object) -> None:
    page = VectorcardiogramPage(_calculated())
    page.vis_checks["Speed"].setChecked(True)
    scene = page.loop_view.scene
    assert scene is not None
    assert scene.speed is not None
    assert {p.name for p in scene.polylines} == set()  # loop lines replaced


def test_vectors_checkbox_toggles_the_geh_vectors(qapp: object) -> None:
    page = VectorcardiogramPage(_calculated())
    scene = page.loop_view.scene
    assert scene is not None
    assert len(scene.vectors) == 6  # on by default

    page.vis_checks["Vectors"].setChecked(False)
    scene = page.loop_view.scene
    assert scene is not None
    assert scene.vectors == ()


def test_axes_and_legend_toggles_do_not_crash_on_the_fallback_path(
    qapp: object,
) -> None:
    """Both are chrome/display-only and their GL targets are None offscreen."""
    page = VectorcardiogramPage(_calculated())
    view = page.loop_view
    assert view._axes is None and view._legend_overlay is None

    page.vis_checks["Axes at Origin"].setChecked(False)
    assert not view._axes_at_origin
    page.vis_checks["Legend"].setChecked(False)
    assert not view._legend


def test_all_overlays_on_still_renders_without_gl(qapp: object) -> None:
    page = VectorcardiogramPage(_calculated())
    for label in ("Propagation", "Speed", "Vectors", "Axes at Origin", "Legend"):
        page.vis_checks[label].setChecked(True)
    assert not page.loop_view.grab().isNull()


def test_pop_out_inherits_the_live_overlay_toggles(qapp: object) -> None:
    """Pop Out must reproduce what is on screen, not reset to the .fig defaults."""
    page = VectorcardiogramPage(_calculated())
    view = page.loop_view
    page.vis_checks["Propagation"].setChecked(True)
    page.vis_checks["Speed"].setChecked(True)
    page.vis_checks["Vectors"].setChecked(False)
    page.vis_checks["Legend"].setChecked(False)
    page.vis_checks["Square Axes"].setChecked(False)

    view.pop_out()
    popped = view._popped.loop_view  # type: ignore[union-attr]
    assert popped is not view
    for flag in ("_propagation", "_speed", "_vectors", "_legend", "_square_axes"):
        assert getattr(popped, flag) == getattr(view, flag)
    # ...and the copied flags actually drive its scene: Speed on -> loop lines gone.
    assert popped.scene is not None and popped.scene.speed is not None
    assert {p.name for p in popped.scene.polylines} == set()
    assert popped.scene.vectors == ()  # Vectors off carried over


def test_view_buttons_reach_the_loop(qapp: object) -> None:
    page = VectorcardiogramPage(_calculated())
    page.frontal_button.click()
    assert page.loop_view._view == FRONTAL_VIEW
    page.sagital_button.click()
    assert page.loop_view._view == SAGITAL_VIEW


def test_rotate_pad_orbits_and_rolls_the_loop(qapp: object) -> None:
    """The pad is repurposed from MATLAB's face inset onto the loop (§4.1 deviation)."""
    page = VectorcardiogramPage(_calculated())
    calls: list[tuple[str, float, float]] = []
    page.loop_view.orbit = lambda a, e: calls.append(("orbit", a, e))  # type: ignore[method-assign]
    page.loop_view.roll = lambda d: calls.append(("roll", d, 0.0))  # type: ignore[method-assign]

    page.rotate_buttons["←"].click()
    page.rotate_buttons["→"].click()
    page.rotate_buttons["↑"].click()
    page.rotate_buttons["↓"].click()
    page.rotate_buttons["↷"].click()

    assert calls == [
        ("orbit", -ORBIT_STEP, 0.0),
        ("orbit", +ORBIT_STEP, 0.0),
        ("orbit", 0.0, +ORBIT_STEP),
        ("orbit", 0.0, -ORBIT_STEP),
        ("roll", +ORBIT_STEP, 0.0),
    ]


def test_refresh_button_rebuilds_the_scene(qapp: object) -> None:
    page = VectorcardiogramPage(_calculated())
    before = page.loop_view.scene
    page.refresh_button.click()
    after = page.loop_view.scene
    assert before is not None and after is not None
    np.testing.assert_array_equal(after.polylines[0].points, before.polylines[0].points)


def test_full_vcg_button_needs_a_loaded_file(qapp: object) -> None:
    page = VectorcardiogramPage(Controller())
    assert not page.full_vcg_button.isEnabled()

    page = VectorcardiogramPage(_loaded())
    assert page.full_vcg_button.isEnabled()  # a Load is enough — no Calculate needed


def test_full_vcg_window_shows_the_whole_rhythm(qapp: object) -> None:
    controller = _loaded()
    window = FullVcgWindow(controller)
    scene = window.loop_view.scene
    assert scene is not None
    assert len(scene.polylines) == 1  # unsplit: no QRS/T, no fiducial dots
    assert scene.markers == ()
    assert window.windowTitle() == "Raw VCG Data"


# -- the chart-interaction contract ---------------------------------------------------


def test_export_name_follows_the_loaded_file(qapp: object) -> None:
    view = VcgLoopView(_loaded())
    assert view.export_name() == "example2_vcg_loop"
    assert FullVcgWindow(_loaded()).loop_view.export_name() == "example2_full_vcg"


def test_export_image_declines_rather_than_crashes_without_gl(qapp: object) -> None:
    assert VcgLoopView(_calculated()).export_image() is None


def test_paint_overlays_composites_the_legend_onto_the_capture(qapp: object) -> None:
    """The legend/colorbar are child widgets Qt composites on screen but that
    ``grabFramebuffer`` misses — ``export_image`` paints them back. Exercised offscreen
    with a real (GL-free) ``LegendOverlay``, since the GL path can't run headless."""
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtWidgets import QWidget

    from braveheart.gui.plots.vcg_overlays import LegendOverlay

    view = VcgLoopView(_calculated())
    scene = view.scene
    assert scene is not None and scene.legend

    host = QWidget()
    host.resize(400, 300)
    legend = LegendOverlay(host)
    legend.set_entries(scene.legend, view.plot_palette)
    legend.move(250, 6)
    host.show()  # export happens with the view on screen, so the overlay is visible
    view._gl = host
    view._legend_overlay = legend

    image = QImage(400, 300, QImage.Format.Format_RGBA8888)
    image.fill(QColor(0, 0, 0))
    view._paint_overlays_onto(image)
    # Somewhere in the legend's box the black fill has been overpainted; outside it is
    # untouched.
    painted = any(
        (c := image.pixelColor(legend.x() + dx, legend.y() + dy)).red()
        or c.green()
        or c.blue()
        for dx in range(legend.width())
        for dy in range(legend.height())
    )
    assert painted
    far = image.pixelColor(10, 290)
    assert (far.red(), far.green(), far.blue()) == (0, 0, 0)


@pytest.mark.skipif(not gl_available(), reason="needs a real display with OpenGL")
def test_gl_view_really_renders(qapp: object) -> None:
    """Only on a real display (QT_QPA_PLATFORM=xcb) — the eye-test's automated half."""
    view = VcgLoopView(_calculated())
    view.resize(400, 300)
    view.show()
    assert view._gl is not None
    assert view.export_image() is not None


# -- camera orientation ---------------------------------------------------------------
#
# The one part of E1 that fails *silently*: get a sign wrong in CameraGLView.set_pose
# and the loop still renders, just mirrored or upside down. So pin it — project the
# world axes through pyqtgraph's own view+projection matrices and assert each lands on
# the side of the screen the MATLAB reference views show it on. Both matrices are pure
# math, so this needs no GL context and runs offscreen with the rest of the suite.


def _axis_directions(view: LoopView) -> dict[str, tuple[str, str]]:
    from PySide6.QtGui import QVector3D, QVector4D

    from braveheart.gui.plots.gl_view import CameraGLView

    gl = CameraGLView()
    region = (0, 0, 600, 400)
    gl.setCameraParams(center=QVector3D(0.0, 0.0, 0.0), distance=5.0)
    gl.set_pose(view.azimuth, view.elevation, view.roll)
    matrix = gl.projectionMatrix(region, region) * gl.viewMatrix()

    directions = {}
    for name, axis in (("X", (1, 0, 0)), ("Y", (0, 1, 0)), ("Z", (0, 0, 1))):
        point = matrix.map(QVector4D(*axis, 1.0))
        x, y = point.x() / point.w(), point.y() / point.w()  # NDC: +x right, +y up
        directions[name] = (
            "right" if x > 0.03 else "left" if x < -0.03 else "-",
            "up" if y > 0.03 else "down" if y < -0.03 else "-",
        )
    return directions


@pytest.mark.parametrize(
    ("view", "expected"),
    [
        # Read off port_feasibility/gui_reference/: screen-mainwindow-after-calc.png
        # and the three mainwindow-vectorcardiogram-tab-*.png.
        (
            DEFAULT_VIEW,
            {"X": ("right", "up"), "Y": ("right", "down"), "Z": ("-", "up")},
        ),
        (FRONTAL_VIEW, {"X": ("right", "-"), "Y": ("-", "down"), "Z": ("-", "-")}),
        (TRANSVERSE_VIEW, {"X": ("left", "-"), "Y": ("-", "-"), "Z": ("-", "up")}),
        (SAGITAL_VIEW, {"X": ("-", "-"), "Y": ("-", "down"), "Z": ("right", "-")}),
    ],
    ids=["default", "frontal", "transverse", "sagital"],
)
def test_camera_puts_each_axis_where_matlab_does(
    qapp: object, view: LoopView, expected: dict[str, tuple[str, str]]
) -> None:
    assert _axis_directions(view) == expected
