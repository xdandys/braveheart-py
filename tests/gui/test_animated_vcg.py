"""H4: the Animated-VCG geometry, widgets, encoder, and page wiring.

Split the way the plan and E1 prescribe: the frame geometry is pinned in the **Qt-free**
``vcg_scene`` builder (``build_animation_scene`` / ``animation_frame``), the widgets are
exercised under the ``offscreen`` platform (GL cannot init there — the GL view takes its
fallback, the matplotlib panels render for real), and the video encoder is tested with
synthetic frames so it needs no display. The 3D rendering itself is the human eye-test.
"""

from __future__ import annotations

import os

import numpy as np
import pytest

from braveheart.gui.controller import Controller
from braveheart.gui.panels.vcg_page import VectorcardiogramPage
from braveheart.gui.plots import gl_available
from braveheart.gui.plots.animated_vcg import (
    AnimatedProjections,
    AnimatedVcgView,
    AnimatedVcgWindow,
    write_video,
)
from braveheart.gui.plots.vcg_scene import (
    animation_frame,
    build_animation_scene,
    frame_indices,
    shift_median_loop,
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


def _anim(
    controller: Controller, *, square_axes: bool = True, theme: Theme = Theme.LIGHT
):
    state = controller.state
    return build_animation_scene(
        state.median_vcg, state.aps, palette_for(theme), square_axes=square_axes
    )


# ============================================================================
# The Qt-free geometry (no Qt / no GL)
# ============================================================================


def test_scene_is_none_before_calculate() -> None:
    c = _loaded()  # Load fills the rhythm strip, not the median loop
    assert _anim(c) is None
    assert shift_median_loop(c.state.median_vcg, c.state.aps) is None


def test_scene_has_loop_walls_shadows_and_origins() -> None:
    anim = _anim(_calculated())
    assert anim is not None
    loop = anim.loop
    # One blue loop + three gray shadow curves.
    assert [p.name for p in loop.polylines] == [
        "VCG",
        "XY Shadow",
        "XZ Shadow",
        "YZ Shadow",
    ]
    # Three flat, edge-less projection walls.
    assert len(loop.surfaces) == 3
    assert all(w.draw_edges is False for w in loop.surfaces)
    # Four origin dots: the loop's + one per wall.
    assert len(loop.markers) == 4


def test_walls_sit_on_the_loop_extremes() -> None:
    c = _calculated()
    anim = _anim(c, square_axes=True)  # square: display == true mV
    assert anim is not None
    pts = anim.path
    # Floor at z-max, back wall at y-min, right wall at x-max (MATLAB placement).
    assert anim.floor_z == pytest.approx(float(pts[:, 2].max()))
    assert anim.back_y == pytest.approx(float(pts[:, 1].min()))
    assert anim.right_x == pytest.approx(float(pts[:, 0].max()))


def test_path_matches_shift_median_loop() -> None:
    c = _calculated()
    anim = _anim(c, square_axes=True)
    assert anim is not None
    pts = shift_median_loop(c.state.median_vcg, c.state.aps)
    assert pts is not None
    assert np.allclose(anim.path, pts)  # square axes → no stretch
    assert np.allclose(anim.path_mv, pts)


def test_non_square_scales_path_and_walls_together() -> None:
    c = _calculated()
    anim = _anim(c, square_axes=False)
    assert anim is not None
    scale = anim.loop.scale
    assert not np.allclose(scale, 1.0)  # example2 is not isotropic
    # path is path_mv * scale; walls are the true extremes * their axis scale.
    assert np.allclose(anim.path, anim.path_mv * scale)
    assert anim.floor_z == pytest.approx(float(anim.path_mv[:, 2].max()) * scale[2])
    assert anim.right_x == pytest.approx(float(anim.path_mv[:, 0].max()) * scale[0])


def test_animation_frame_positions() -> None:
    anim = _anim(_calculated())
    assert anim is not None
    i = 17
    fg = animation_frame(anim, i)
    p = anim.path[i]
    assert np.allclose(fg.main_dot, p)
    # Each shadow drops one coordinate onto its wall, keeping the other two.
    assert np.allclose(fg.floor_dot, [p[0], p[1], anim.floor_z])
    assert np.allclose(fg.back_dot, [p[0], anim.back_y, p[2]])
    assert np.allclose(fg.right_dot, [anim.right_x, p[1], p[2]])
    # Drop-lines run from the dot to each wall shadow.
    assert np.allclose(fg.drop_floor, [p, [p[0], p[1], anim.floor_z]])
    assert np.allclose(fg.drop_back, [p, [p[0], anim.back_y, p[2]]])
    assert np.allclose(fg.drop_right, [p, [anim.right_x, p[1], p[2]]])


def test_frame_indices_matches_matlab_stride() -> None:
    assert list(frame_indices(10, 3)) == [0, 3, 6, 9]
    assert list(frame_indices(10, 1)) == list(range(10))
    assert list(frame_indices(10, 0)) == list(range(10))  # guarded to step >= 1


# ============================================================================
# The widgets (offscreen: GL falls back, matplotlib renders)
# ============================================================================


def test_gl_view_falls_back_and_set_frame_is_safe(qapp: object) -> None:
    view = AnimatedVcgView(_calculated())
    assert view._gl is None  # no GL under offscreen
    assert view.sample_count > 0
    view.set_frame(5)  # must not raise on the fallback path
    assert view._frame == 5
    assert not view.grab().isNull()


def test_gl_view_export_name(qapp: object) -> None:
    view = AnimatedVcgView(_calculated())
    assert view.export_name().endswith("_animated_vcg")


def test_projections_render_and_dots_move(qapp: object) -> None:
    proj = AnimatedProjections(_calculated())
    assert proj._x is not None and len(proj._dot_artists) == 6
    before = [tuple(np.ravel(d.get_data())) for d in proj._dot_artists]
    proj.set_frame(30)
    after = [tuple(np.ravel(d.get_data())) for d in proj._dot_artists]
    assert before != after
    # The X-trace dot (index 3) sits at (t, x) for the chosen frame.
    assert proj._t is not None and proj._x is not None
    tx, xv = proj._dot_artists[3].get_data()
    assert float(np.ravel(tx)[0]) == pytest.approx(proj._t[30])
    assert float(np.ravel(xv)[0]) == pytest.approx(proj._x[30])


def test_projections_blank_before_calculate(qapp: object) -> None:
    proj = AnimatedProjections(_loaded())
    assert proj._x is None
    assert proj._dot_artists == []
    proj.set_frame(3)  # no-op, must not raise


def test_window_play_starts_timer_with_stepped_spacing(qapp: object) -> None:
    window = AnimatedVcgWindow(_calculated(), step=2)
    n = window._sample_count()
    assert n > 0
    window.play()
    assert window._timer.isActive()
    assert window._spacing == list(range(0, n, 2))
    assert window.play_button.isEnabled() is False
    window._timer.stop()


def test_window_step_field_seeded_and_read(qapp: object) -> None:
    window = AnimatedVcgWindow(_calculated(), step=5)
    assert window.step_edit.text() == "5"
    assert window._current_step() == 5
    window.step_edit.setText("bad")
    assert window._current_step() == 1  # non-numeric → 1


def test_window_save_disabled_without_gl(qapp: object) -> None:
    window = AnimatedVcgWindow(_calculated())
    # Offscreen has no GL, so a composited video can't be captured.
    assert window.save_button.isEnabled() is gl_available()


# ============================================================================
# The video encoder (synthetic frames, no GL)
# ============================================================================


def test_write_video_produces_a_file(qapp: object, tmp_path: object) -> None:
    pytest.importorskip("imageio_ffmpeg", reason="video export needs imageio-ffmpeg")
    frames = [np.full((32, 48, 3), v, np.uint8) for v in (10, 90, 170, 250)]
    path = os.path.join(str(tmp_path), "movie.mp4")
    write_video(path, frames, (48, 32), fps=10)
    assert os.path.exists(path)
    assert os.path.getsize(path) > 0


# ============================================================================
# Page wiring
# ============================================================================


def test_animate_button_gated_on_calculate(qapp: object) -> None:
    controller = _loaded()
    page = VectorcardiogramPage(controller)
    assert page.animate_button.isEnabled() is False  # Load alone isn't enough
    controller.calculate()
    assert page.animate_button.isEnabled() is True


def test_animate_button_opens_and_retains_window(qapp: object) -> None:
    page = VectorcardiogramPage(_calculated())
    assert page._anim_window is None
    page.animate_button.click()
    assert isinstance(page._anim_window, AnimatedVcgWindow)
