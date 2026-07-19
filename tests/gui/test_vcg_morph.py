"""E4: the VCG-morphology plane widget and its page wiring.

Runs under the ``offscreen`` platform, where OpenGL cannot initialize — so the view
takes its no-GL fallback and these tests assert on widget state and the
:class:`LoopScene` it still builds, never on rendered 3D pixels. The plane *geometry* is
pinned in ``test_vcg_morph_scene.py``; the human eye-test covers the rendering.
"""

from __future__ import annotations

import numpy as np

from braveheart.gui.controller import Controller
from braveheart.gui.panels.morphology_page import MorphologyPage
from braveheart.gui.plots.vcg_morph_gl import VcgMorphView
from braveheart.gui.theme import Theme, palette_for
from tests.golden import MUSE_DIR

_ECG = "example2.xml"


def _loaded() -> Controller:
    c = Controller()
    c.load(str(MUSE_DIR / _ECG), "muse_xml")
    return c


def _calculated() -> Controller:
    c = _loaded()
    c.calculate()
    return c


# -- fallback + lifecycle ----------------------------------------------------------


def test_view_falls_back_without_gl_and_still_renders(qapp: object) -> None:
    view = VcgMorphView(Controller())
    assert view._gl is None  # the GLPlaceholder stood in
    assert not view.grab().isNull()


def test_scene_none_before_calculate_and_present_after(qapp: object) -> None:
    controller = _loaded()
    view = VcgMorphView(controller)
    assert view.scene is None

    controller.calculate()
    assert view.scene is not None
    assert view.scene.polylines[0].name == "QRS Loop"  # default: QRS is the main loop
    assert len(view.scene.surfaces) == 1  # the best-fit plane


def test_new_load_blanks_the_plane_again(qapp: object) -> None:
    controller = _calculated()
    view = VcgMorphView(controller)
    assert view.scene is not None

    controller.load(str(MUSE_DIR / "example1.xml"), "muse_xml")
    assert view.scene is None


def test_theme_toggle_recolors_the_scene(qapp: object) -> None:
    controller = _calculated()
    view = VcgMorphView(controller)
    assert view.scene is not None
    assert view.scene.bg == palette_for(Theme.LIGHT).fig_bg

    controller.set_theme(Theme.DARK)
    assert view.scene is not None
    assert view.scene.bg == palette_for(Theme.DARK).fig_bg


# -- morphology toggles ------------------------------------------------------------


def test_set_loop_swaps_the_main_loop(qapp: object) -> None:
    view = VcgMorphView(_calculated())
    assert view.scene is not None
    assert view.scene.polylines[0].name == "QRS Loop"

    view.set_loop("t")
    assert view.scene is not None
    assert view.scene.polylines[0].name == "T Loop"


def test_show_basis_toggles_the_vectors(qapp: object) -> None:
    view = VcgMorphView(_calculated())
    assert view.scene is not None and len(view.scene.vectors) == 3

    view.set_show_basis(False)
    assert view.scene is not None and view.scene.vectors == ()


def test_camera_moves_are_no_ops_without_gl(qapp: object) -> None:
    view = VcgMorphView(_calculated())
    view.orbit(10.0, 0.0)
    view.reset_view()


def test_export_name_is_morph_specific(qapp: object) -> None:
    view = VcgMorphView(_calculated())
    assert view.export_name().endswith("_vcg_morph")


# -- page wiring -------------------------------------------------------------------


def test_page_embeds_the_view_and_drops_the_placeholder(qapp: object) -> None:
    page = MorphologyPage(Controller())
    assert isinstance(page.plane_view, VcgMorphView)
    assert not hasattr(page, "plot_area")


def test_view_buttons_switch_the_loop(qapp: object) -> None:
    page = MorphologyPage(_calculated())
    assert page.plane_view.scene is not None
    assert page.plane_view.scene.polylines[0].name == "QRS Loop"

    page.view_t_loop_button.click()
    assert page.plane_view.scene is not None
    assert page.plane_view.scene.polylines[0].name == "T Loop"

    page.view_qrs_loop_button.click()
    assert page.plane_view.scene is not None
    assert page.plane_view.scene.polylines[0].name == "QRS Loop"


def test_option_defaults_match_the_fig(qapp: object) -> None:
    """Legend + Show Basis on, Square Axes off (``_MORPH_OPTIONS_CHECKED``)."""
    page = MorphologyPage(_calculated())
    view = page.plane_view
    assert view._legend is True
    assert view._show_basis is True
    assert view._square_axes is False
    scene = view.scene
    assert scene is not None
    assert not np.allclose(scene.scale, 1.0)  # Square Axes off -> daspect('auto')
    assert len(scene.vectors) == 3  # basis on


def test_show_basis_checkbox_drops_the_vectors(qapp: object) -> None:
    page = MorphologyPage(_calculated())
    assert page.plane_view.scene is not None
    assert len(page.plane_view.scene.vectors) == 3

    page.option_checks["Show Basis"].setChecked(False)
    assert page.plane_view.scene is not None
    assert page.plane_view.scene.vectors == ()


def test_square_axes_checkbox_restretches_the_scene(qapp: object) -> None:
    page = MorphologyPage(_calculated())
    scene = page.plane_view.scene
    assert scene is not None
    assert not np.allclose(scene.scale, 1.0)  # off by default -> daspect('auto')

    page.option_checks["Square Axes"].setChecked(True)
    scene = page.plane_view.scene
    assert scene is not None
    np.testing.assert_array_equal(scene.scale, np.ones(3))
