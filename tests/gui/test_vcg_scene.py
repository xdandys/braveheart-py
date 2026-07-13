"""E1: the pure-numpy VCG-loop scene builder (``gui/plots/vcg_scene.py``).

No Qt, no OpenGL — GL cannot initialize under the ``offscreen`` platform the suite runs
on, so this is where the loop's *correctness* is actually pinned. The oracle is the
library's own ``shift_xyz`` (already golden-tested against MATLAB): the scene must be
exactly its output, sliced at the median beat's Q and S fiducials.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from braveheart.gui.controller import Controller
from braveheart.gui.plots.vcg_scene import (
    DEFAULT_VIEW,
    FRONTAL_VIEW,
    SAGITAL_VIEW,
    TRANSVERSE_VIEW,
    build_full_vcg_scene,
    build_loop_scene,
    matlab_view,
)
from braveheart.gui.theme import Theme, palette_for
from braveheart.math import shift_xyz
from tests.golden import MUSE_DIR

# The GUI reference screenshots were captured on example2.xml (see
# port_feasibility/gui_reference/PROVENANCE.md), so the eye-test and these tests agree.
_ECG = "example2.xml"


def _calculated() -> Controller:
    c = Controller()
    c.load(str(MUSE_DIR / _ECG), "muse_xml")
    c.calculate()
    return c


def _scene(
    controller: Controller, *, square_axes: bool = True, theme: Theme = Theme.LIGHT
):
    state = controller.state
    return build_loop_scene(
        state.median_vcg,
        state.medianbeat,
        state.aps,
        palette_for(theme),
        square_axes=square_axes,
    )


def _oracle(controller: Controller) -> np.ndarray:
    """The shifted median loop, computed independently of the scene builder."""
    state = controller.state
    assert state.median_vcg is not None and state.aps is not None
    s = shift_xyz(
        state.median_vcg.X,
        state.median_vcg.Y,
        state.median_vcg.Z,
        state.aps.origin_flag,
    )
    return np.column_stack((s.x, s.y, s.z))


def _qs(controller: Controller) -> tuple[int, int]:
    mb = controller.state.medianbeat
    assert mb is not None
    return int(np.asarray(mb.Q).ravel()[0]), int(np.asarray(mb.S).ravel()[0])


# -- the blank-until-Calculate gate --------------------------------------------------


def test_scene_is_none_before_any_data() -> None:
    palette = palette_for(Theme.LIGHT)
    assert build_loop_scene(None, None, None, palette) is None


def test_scene_is_none_after_load_but_before_calculate() -> None:
    c = Controller()
    c.load(str(MUSE_DIR / _ECG), "muse_xml")
    # Load fills the rhythm strip but not the median beat — MATLAB leaves it blank.
    assert c.state.medianbeat is None
    assert _scene(c) is None


# -- the loop geometry, against shift_xyz --------------------------------------------


def test_qrs_polyline_is_the_shifted_loop_sliced_q_to_s() -> None:
    c = _calculated()
    scene = _scene(c)
    assert scene is not None
    q, s = _qs(c)
    qrs = next(p for p in scene.polylines if p.name == "QRS Loop")
    # MATLAB x(Q:S), 1-based inclusive -> 0-based [q : s+1].
    np.testing.assert_array_equal(qrs.points, _oracle(c)[q : s + 1])


def test_t_polyline_runs_from_s_plus_1_to_the_array_end_not_to_tend() -> None:
    c = _calculated()
    scene = _scene(c)
    assert scene is not None
    points = _oracle(c)
    _, s = _qs(c)
    t = next(p for p in scene.polylines if p.name == "T Loop")
    np.testing.assert_array_equal(t.points, points[s + 1 :])

    # The distinction is load-bearing: MATLAB draws to `end`, not to Tend, and for this
    # ECG the two genuinely differ — so a Tend-terminated slice would fail here.
    mb = c.state.medianbeat
    assert mb is not None
    tend = int(np.asarray(mb.Tend).ravel()[0])
    assert tend < len(points) - 1
    assert len(t.points) == len(points) - (s + 1)


def test_markers_are_the_qrs_end_dot_and_the_origin() -> None:
    c = _calculated()
    scene = _scene(c)
    assert scene is not None
    _, s = _qs(c)
    qrs_end, origin = scene.markers

    np.testing.assert_array_equal(qrs_end.point, _oracle(c)[s])
    np.testing.assert_array_equal(origin.point, np.zeros(3))

    # MATLAB gives the two dots opposite face/edge colors.
    palette = palette_for(Theme.LIGHT)
    assert (qrs_end.face, qrs_end.edge) == (palette.loop_qrs_end, palette.loop_origin)
    assert (origin.face, origin.edge) == (palette.loop_origin, palette.loop_qrs_end)


@pytest.mark.parametrize("theme", [Theme.LIGHT, Theme.DARK])
def test_colors_come_from_the_palette(theme: Theme) -> None:
    c = _calculated()
    scene = _scene(c, theme=theme)
    assert scene is not None
    palette = palette_for(theme)

    assert (
        next(p for p in scene.polylines if p.name == "QRS Loop").color
        == palette.loop_qrs
    )
    assert (
        next(p for p in scene.polylines if p.name == "T Loop").color == palette.loop_t
    )
    # Chrome follows the theme even though the loops themselves do not.
    assert scene.bg == palette.fig_bg
    assert scene.axis_color == palette.vert_lines


# -- Square Axes (MATLAB's daspect) ---------------------------------------------------


def test_square_axes_leaves_the_geometry_untouched() -> None:
    c = _calculated()
    scene = _scene(c, square_axes=True)
    assert scene is not None
    np.testing.assert_array_equal(scene.scale, np.ones(3))


def test_square_axes_off_stretches_every_axis_to_the_widest() -> None:
    c = _calculated()
    scene = _scene(c, square_axes=False)
    assert scene is not None

    drawn = np.vstack(
        [p.points for p in scene.polylines]
        + [m.point.reshape(1, 3) for m in scene.markers]
    )
    spans = drawn.max(axis=0) - drawn.min(axis=0)
    # daspect('auto'): all three axes end up filling the same extent.
    assert spans.max() - spans.min() < 1e-9

    # ...but the tick labels must still read in mV, so data_bounds is left unscaled.
    square = _scene(c, square_axes=True)
    assert square is not None
    np.testing.assert_allclose(scene.data_bounds, square.data_bounds)

    # And scaling through zero keeps the origin dot exactly on the origin.
    np.testing.assert_array_equal(scene.markers[1].point, np.zeros(3))


def test_square_axes_off_tolerates_a_degenerate_axis() -> None:
    """A flat (zero-range) axis must not divide by zero — it just keeps scale 1."""
    from braveheart.gui.plots.vcg_scene import _axis_scale

    scale = _axis_scale(
        np.array([0.0, 0.0, -1.0]), np.array([0.0, 2.0, 1.0]), square_axes=False
    )
    assert scale[0] == 1.0
    assert math.isclose(scale[1], 1.0)  # the widest axis scales by 1
    assert math.isclose(scale[2], 1.0)


# -- the Full VCG figure --------------------------------------------------------------


def test_full_vcg_scene_is_one_unsplit_loop_with_y_reversed() -> None:
    c = _calculated()
    vcg = c.state.vcg
    assert vcg is not None
    scene = build_full_vcg_scene(vcg, palette_for(Theme.LIGHT))
    assert scene is not None

    # No beat removal, no QRS/T split, no fiducial dots — just the whole rhythm.
    assert len(scene.polylines) == 1
    assert scene.markers == ()
    line = scene.polylines[0]
    assert len(line.points) == vcg.X.size
    # MATLAB's set(gca,'Ydir','reverse') reproduced by negating Y.
    np.testing.assert_array_equal(line.points[:, 1], -vcg.Y)


def test_full_vcg_scene_is_none_without_a_vcg() -> None:
    assert build_full_vcg_scene(None, palette_for(Theme.LIGHT)) is None


# -- the camera mapping ---------------------------------------------------------------


def test_default_view_matches_the_hand_derived_angles() -> None:
    # view(23,-45) -> pyqtgraph azimuth = 23 - 90.
    assert math.isclose(DEFAULT_VIEW.azimuth, -67.0, abs_tol=1e-9)
    assert math.isclose(DEFAULT_VIEW.elevation, -45.0, abs_tol=1e-9)


def test_view_presets_are_pinned() -> None:
    # Frontal: view([0,-90]) — degenerate elevation, so azimuth falls back to az-90.
    assert math.isclose(FRONTAL_VIEW.elevation, -90.0, abs_tol=1e-9)
    assert math.isclose(FRONTAL_VIEW.azimuth, -90.0, abs_tol=1e-9)
    # Transverse: view([0,180]) — elevation folds back into range, landing on +Y.
    assert math.isclose(TRANSVERSE_VIEW.elevation, 0.0, abs_tol=1e-9)
    assert math.isclose(TRANSVERSE_VIEW.azimuth, 90.0, abs_tol=1e-9)
    # L Sagital: view(-270,0) + CameraUpVector [0 -1 0] — down +X, rolled.
    assert math.isclose(SAGITAL_VIEW.elevation, 0.0, abs_tol=1e-9)
    assert math.isclose(SAGITAL_VIEW.azimuth, 0.0, abs_tol=1e-9)
    assert math.isclose(SAGITAL_VIEW.roll, 90.0, abs_tol=1e-9)


@pytest.mark.parametrize("az", [-270.0, -90.0, 0.0, 23.0, 137.0, 300.0])
@pytest.mark.parametrize("el", [-75.0, -45.0, 0.0, 30.0, 60.0])
def test_matlab_and_pyqtgraph_cameras_point_the_same_way(az: float, el: float) -> None:
    """The mapping is only correct if both formulas yield the same direction vector."""
    view = matlab_view(az, el)
    a, e = math.radians(az), math.radians(el)
    matlab_dir = (
        math.sin(a) * math.cos(e),
        -math.cos(a) * math.cos(e),
        math.sin(e),
    )
    pa, pe = math.radians(view.azimuth), math.radians(view.elevation)
    pyqtgraph_dir = (
        math.cos(pe) * math.cos(pa),
        math.cos(pe) * math.sin(pa),
        math.sin(pe),
    )
    np.testing.assert_allclose(pyqtgraph_dir, matlab_dir, atol=1e-12)
