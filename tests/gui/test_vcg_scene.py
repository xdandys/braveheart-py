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
    LOOP_MARKER_SIZE,
    LOOP_WIDTH,
    PROP_QRS_SAMPLES,
    PROP_T_SAMPLES,
    SAGITAL_VIEW,
    SPEED_COLORMAP,
    TRANSVERSE_VIEW,
    OverlayOptions,
    build_full_vcg_scene,
    build_loop_scene,
    matlab_view,
    speed_color_index,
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
    controller: Controller,
    *,
    square_axes: bool = True,
    theme: Theme = Theme.LIGHT,
    options: OverlayOptions | None = None,
    with_geh: bool = True,
):
    state = controller.state
    return build_loop_scene(
        state.median_vcg,
        state.medianbeat,
        state.aps,
        palette_for(theme),
        square_axes=square_axes,
        geh=state.geh if with_geh else None,
        options=options or OverlayOptions(),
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


def _qst(controller: Controller) -> tuple[int, int, int]:
    mb = controller.state.medianbeat
    assert mb is not None
    return (
        int(np.asarray(mb.Q).ravel()[0]),
        int(np.asarray(mb.S).ravel()[0]),
        int(np.asarray(mb.Tend).ravel()[0]),
    )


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
    # The plain-figure look: orange thin line over small blue *filled* dots (MATLAB's
    # scatter3-then-line landing on ColorOrder rows 1 and 2), lighter than the median.
    pal = palette_for(Theme.LIGHT)
    assert line.color == pal.full_vcg_line
    assert line.marker_color == pal.full_vcg_marker
    assert line.marker_filled
    assert line.width < LOOP_WIDTH and line.marker_size < LOOP_MARKER_SIZE


def test_full_vcg_scene_is_none_without_a_vcg() -> None:
    assert build_full_vcg_scene(None, palette_for(Theme.LIGHT)) is None


# -- E2 overlays: default off leaves E1 untouched -------------------------------------


def test_no_overlays_by_default() -> None:
    c = _calculated()
    scene = _scene(c)
    assert scene is not None
    assert scene.dots == ()
    assert scene.vectors == ()
    assert scene.speed is None


# -- Propagation overlay (plot_propagation) ------------------------------------------


def test_propagation_start_dots_are_the_first_samples_of_each_loop() -> None:
    c = _calculated()
    scene = _scene(c, options=OverlayOptions(propagation=True))
    assert scene is not None
    points = _oracle(c)
    q, s = _qs(c)

    qrs_dots = next(d for d in scene.dots if d.name == "Start QRS Loop")
    t_dots = next(d for d in scene.dots if d.name == "Start T Loop")
    # MATLAB x(Q:Q+20) is 21 samples; x(S+1:S+20) is 20.
    np.testing.assert_array_equal(qrs_dots.points, points[q : q + PROP_QRS_SAMPLES])
    np.testing.assert_array_equal(t_dots.points, points[s + 1 : s + 1 + PROP_T_SAMPLES])
    assert len(qrs_dots.points) == PROP_QRS_SAMPLES
    assert len(t_dots.points) == PROP_T_SAMPLES


def test_propagation_dots_use_the_matlab_face_edge_colors() -> None:
    c = _calculated()
    scene = _scene(c, options=OverlayOptions(propagation=True))
    assert scene is not None
    palette = palette_for(Theme.LIGHT)
    qrs_dots = next(d for d in scene.dots if d.name == "Start QRS Loop")
    t_dots = next(d for d in scene.dots if d.name == "Start T Loop")
    # green over blue (QRS) / yellow over red (T).
    assert (qrs_dots.face, qrs_dots.edge) == (palette.loop_prop_start, palette.loop_qrs)
    assert (t_dots.face, t_dots.edge) == (palette.loop_qrs_end, palette.loop_t)


# -- Vectors overlay (plot_vectors) --------------------------------------------------


def test_vectors_read_the_peak_fields_verbatim_from_geh() -> None:
    c = _calculated()
    scene = _scene(c, options=OverlayOptions(vectors=True))
    assert scene is not None
    geh = c.state.geh
    assert geh is not None

    assert len(scene.vectors) == 6
    by_name = {v.name: v for v in scene.vectors}
    np.testing.assert_array_equal(
        by_name["Peak QRS"].tip, [geh.XQ_peak, geh.YQ_peak, geh.ZQ_peak]
    )
    np.testing.assert_array_equal(
        by_name["Peak T"].tip, [geh.XT_peak, geh.YT_peak, geh.ZT_peak]
    )
    # SVG peak = QRS peak + T peak (plot_vcg_gui.m).
    np.testing.assert_allclose(
        by_name["Peak SVG"].tip,
        np.add(
            [geh.XQ_peak, geh.YQ_peak, geh.ZQ_peak],
            [geh.XT_peak, geh.YT_peak, geh.ZT_peak],
        ),
    )
    # Peak vectors solid, area vectors dotted.
    assert not any(by_name[n].dotted for n in ("Peak QRS", "Peak T", "Peak SVG"))
    assert all(by_name[n].dotted for n in ("Area QRS", "Area T", "Area SVG"))


def test_area_vectors_are_rescaled_by_the_shared_ratio() -> None:
    c = _calculated()
    scene = _scene(c, options=OverlayOptions(vectors=True))
    assert scene is not None
    geh = c.state.geh
    assert geh is not None
    by_name = {v.name: v for v in scene.vectors}

    # Recompute the display ratio independently (plot_vcg_gui.m:261-263).
    qrs_peak = np.array([geh.XQ_peak, geh.YQ_peak, geh.ZQ_peak])
    t_peak = np.array([geh.XT_peak, geh.YT_peak, geh.ZT_peak])
    svg_peak = qrs_peak + t_peak
    qrs_area = np.array([geh.XQ_area, geh.YQ_area, geh.ZQ_area])
    t_area = np.array([geh.XT_area, geh.YT_area, geh.ZT_area])
    svg_area = np.array([geh.svg_x, geh.svg_y, geh.svg_z])
    eps = float(np.finfo(float).eps)
    ratio = min(
        np.linalg.norm(qrs_peak) / max(np.linalg.norm(qrs_area), eps),
        np.linalg.norm(t_peak) / max(np.linalg.norm(t_area), eps),
        np.linalg.norm(svg_peak) / max(geh.svg_area_mag, eps),
    )
    # Direction is preserved; only the magnitude is scaled.
    expected_svg = svg_area / np.linalg.norm(svg_area) * (geh.svg_area_mag * ratio)
    np.testing.assert_allclose(by_name["Area SVG"].tip, expected_svg)


def test_vectors_absent_without_geh() -> None:
    c = _calculated()
    scene = _scene(c, options=OverlayOptions(vectors=True), with_geh=False)
    assert scene is not None
    assert scene.vectors == ()
    # ...and no vector rows leak into the legend.
    assert not any(e.label.startswith(("Peak", "Area")) for e in scene.legend)


# -- Speed overlay (plot_speed_colored) ----------------------------------------------


def test_speed_replaces_the_loops_and_keeps_the_markers() -> None:
    c = _calculated()
    scene = _scene(c, options=OverlayOptions(speed=True))
    assert scene is not None
    assert scene.speed is not None
    # The QRS/T loop lines are gone; the two dots remain.
    names = {p.name for p in scene.polylines}
    assert "QRS Loop" not in names and "T Loop" not in names
    assert len(scene.markers) == 2
    assert {e.label for e in scene.legend} & {"QRS Loop", "T Loop"} == set()


def test_speed_segments_match_the_matlab_jet_mapping() -> None:
    c = _calculated()
    scene = _scene(c, options=OverlayOptions(speed=True))
    assert scene is not None
    speed = scene.speed
    assert speed is not None
    points = _oracle(c)
    q, _, tend = _qst(c)

    # Recompute speed_3d independently via the controller (the E3 escape).
    aps = c.state.aps
    assert aps is not None
    trace = c.speed_trace(aps.blanking_window_q, aps.blanking_window_t)
    assert trace is not None
    speed_3d = trace.speed_3d
    smax = float(np.nanmax(speed_3d[q + 1 :]))
    assert math.isclose(speed.smax, smax, rel_tol=1e-12)

    # One drawn segment per i in [q, tend] (guarding i+1 < n): endpoint pairs.
    n = points.shape[0]
    expected = sum(1 for i in range(q, tend + 1) if i + 1 < n)
    assert speed.points.shape == (2 * expected, 3)

    # Check the first drawn segment: endpoints + jet color.
    np.testing.assert_array_equal(speed.points[0], points[q])
    np.testing.assert_array_equal(speed.points[1], points[q + 1])
    color = SPEED_COLORMAP[speed_color_index(float(speed_3d[q + 1]), smax)]
    np.testing.assert_array_equal(speed.colors[0], color)
    np.testing.assert_array_equal(speed.colors[1], color)


def test_speed_color_index_clamps_to_the_colormap() -> None:
    # round(0) -> 0 clamps up to index 1 (0-based 0); the top clamps to 255.
    assert speed_color_index(0.0, 1.0) == 0
    assert speed_color_index(1.0, 1.0) == 255
    assert 0 <= speed_color_index(0.5, 1.0) <= 255


# -- Legend order (build_legend / fieldnames(h)) -------------------------------------


def test_legend_order_matches_matlab_insertion() -> None:
    c = _calculated()
    scene = _scene(c, options=OverlayOptions(propagation=True, vectors=True))
    assert scene is not None
    labels = [e.label for e in scene.legend]
    assert labels == [
        "QRS Loop",
        "T Loop",
        "QRS End",
        "Origin",
        "Start QRS Loop",
        "Start T Loop",
        "Peak QRS",
        "Peak T",
        "Peak SVG",
        "Area QRS",
        "Area T",
        "Area SVG",
    ]


def test_legend_glyphs_match_how_the_elements_are_drawn() -> None:
    c = _calculated()
    scene = _scene(c, options=OverlayOptions(propagation=True, vectors=True))
    assert scene is not None
    entries = {e.label: e for e in scene.legend}
    # Loops: a line through an open sample ring; two-tone dots carry their rim colour.
    assert entries["QRS Loop"].glyph == "ring"
    assert entries["T Loop"].glyph == "ring"
    assert entries["QRS End"].glyph == "dot"
    assert entries["QRS End"].edge == entries["Origin"].color
    assert entries["Origin"].edge == entries["QRS End"].color
    assert entries["Start QRS Loop"].glyph == "dot"
    assert entries["Start QRS Loop"].edge == entries["QRS Loop"].color
    # Peak vectors are solid, area vectors dotted (MATLAB '-' vs ':').
    assert all(entries[f"Peak {n}"].glyph == "line" for n in ("QRS", "T", "SVG"))
    assert all(entries[f"Area {n}"].glyph == "dotted" for n in ("QRS", "T", "SVG"))


def test_legend_drops_loops_under_speed_and_vectors_when_off() -> None:
    c = _calculated()
    scene = _scene(c, options=OverlayOptions(speed=True))
    assert scene is not None
    # Speed on -> no loop labels; vectors off -> no vector labels; markers stay.
    assert [e.label for e in scene.legend] == ["QRS End", "Origin"]


# -- overlays expand the autoscale bounds --------------------------------------------


def test_vectors_expand_the_data_bounds() -> None:
    c = _calculated()
    base = _scene(c)
    with_vec = _scene(c, options=OverlayOptions(vectors=True))
    assert base is not None and with_vec is not None
    tips = np.vstack([v.tip for v in with_vec.vectors])
    # Every vector tip lies inside the overlay scene's true-mV bounds.
    lo, hi = with_vec.data_bounds
    assert np.all(tips >= lo - 1e-9) and np.all(tips <= hi + 1e-9)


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
