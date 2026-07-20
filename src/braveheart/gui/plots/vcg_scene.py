"""The 3D VCG loop as plain data — geometry, colors, camera. **No Qt, no OpenGL.**

This is the whole of what E1 could get *wrong*, deliberately factored out of the
renderer: :func:`build_loop_scene` turns ``state.median_vcg`` + ``state.medianbeat``
into
a :class:`LoopScene` of polylines and markers, and
:class:`~braveheart.gui.plots.vcg_loop_gl.VcgLoopView` does nothing but push that scene
into pyqtgraph. OpenGL cannot initialize under the ``offscreen`` Qt platform the test
suite runs on (see ``gl_support``), so keeping the geometry Qt-free is what makes the
loop testable at all.

Ports the ``plot_loops`` branch of ``plot_vcg_gui.m``: the median VCG is origin-shifted
via the library's ``shift_xyz``, then split at the QRS-end fiducial into a blue QRS loop
(``Q:S``) and a red T loop (``S+1:end`` — to the *end of the median beat*, not to Tend).
A yellow QRS-End dot sits at ``S`` and a black origin dot at ``(0,0,0)``; MATLAB draws
both regardless of any option flag.

Not a §3 compute-escape: the one real transform (``shift_xyz``) is the library's,
already golden-tested. What is left — slicing between two known fiducials, placing
markers, autoscaling axes, choosing palette colors — is exactly the view logic §3 keeps
local.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal, NamedTuple

import numpy as np
from matplotlib import colormaps

from braveheart.gui.plots._fiducials import fiducial
from braveheart.math import shift_xyz
from braveheart.metrics.speed import vcg_speed
from braveheart.metrics.vcg_morphology import plane_svd

if TYPE_CHECKING:
    import numpy.typing as npt

    from braveheart.core import Annoparams
    from braveheart.core.beats import Beats
    from braveheart.core.vcg import VCG
    from braveheart.gui.theme import RGB, Palette
    from braveheart.metrics.vcg_calc import VCGCalc

#: Width of a loop's connecting polyline (MATLAB ``plot3(..., 'LineWidth', 2)``, drawn
#: a touch heavier here so it reads clearly against the denser grid).
LOOP_WIDTH = 3.0
#: Loop sample markers, in pixels (MATLAB ``scatter3(..., 20, ...)`` is an *area*).
#: Drawn as open rings (``gl_scatter``), so a bigger diameter reads clearly, not filled.
LOOP_MARKER_SIZE = 8.5
#: The QRS-End / Origin dots, in pixels (MATLAB area 60 — three times the loop's).
DOT_SIZE = 12.0
#: Full VCG figure — a thin line (MATLAB default ``LineWidth`` 0.5) and small filled
#: dots (MATLAB ``scatter3`` area 10). Deliberately lighter than the median loop's
#: 3.0/8.5: the whole rhythm stacks many beats, so thin strokes keep them separable.
FULL_VCG_LINE_WIDTH = 1.0
FULL_VCG_MARKER_SIZE = 4.0
#: Propagation start-dots, in pixels. MATLAB uses the default `scatter3` area (~36);
#: these are filled discs, sized to read a touch larger than the loop's open rings.
PROP_DOT_SIZE = 10.0
#: The peak/area vectors and the speed-colored loop, in px (MATLAB ``LineWidth 3``).
VECTOR_WIDTH = 3.0
SPEED_WIDTH = 3.0
#: Samples of each loop shown as propagation dots (MATLAB ``Q:Q+20`` / ``S+1:S+20``).
PROP_QRS_SAMPLES = 21
PROP_T_SAMPLES = 20

#: VCG-Morphology figure (``vcg_loop_fig_GUI.m``). MATLAB draws *filled* dots
#: (``scatter3 'filled'``, area 15) with thin connecting lines (main/projected
#: ``LineWidth 1``, secondary ``0.4``); the basis vectors are ``LineWidth 2``. Pixel
#: sizes run a touch heavier than the MATLAB areas so the dots read against the plane.
MORPH_LOOP_WIDTH = 1.6
MORPH_SECONDARY_WIDTH = 1.0
MORPH_MARKER_SIZE = 6.0
MORPH_SECONDARY_MARKER_SIZE = 4.0
MORPH_BASIS_WIDTH = 2.0
#: Best-fit-plane mesh resolution (MATLAB ``meshgrid(linspace(x,15), linspace(y,20))``).
MORPH_PLANE_NX = 15
MORPH_PLANE_NY = 20

#: The jet colormap the Speed overlay maps loop speed onto (MATLAB ``jet(256)``). Built
#: once and shared verbatim with the colorbar widget (``vcg_overlays``) so bar and loop
#: agree.
SPEED_COLORMAP: npt.NDArray[np.float64] = colormaps["jet"](np.linspace(0.0, 1.0, 256))

#: Animated-VCG projection-wall / shadow colours (``plot_animated_VCG.m:35-37,102``),
#: hard-coded there rather than themed. The floor (frontal XY plane) is yellow-green,
#: the back wall (transverse XZ) green, the right wall (sagittal YZ) red; the projected
#: shadow curves are mid-gray. Reused by the matplotlib side panels for tinted
#: backgrounds (``ax.Color = wall*0.3 + white*0.7``).
ANIM_FRONTAL_COLOR: RGB = (0.85, 0.95, 0.0)
ANIM_TRANSVERSE_COLOR: RGB = (0.0, 1.0, 0.0)
ANIM_SAG_COLOR: RGB = (1.0, 0.0, 0.0)
ANIM_SHADOW_COLOR: RGB = (0.5, 0.5, 0.5)
#: The 3D loop line colour (MATLAB ``[0 0.45 0.74]``), shared by loop + side scatters.
ANIM_LOOP_COLOR: RGB = (0.0, 0.45, 0.74)
#: The moving marker colour (MATLAB red ``'r'``).
ANIM_DOT_COLOR: RGB = (1.0, 0.0, 0.0)


@dataclass(frozen=True)
class Polyline:
    """One loop: a connected point run, drawn as a line *and* its sample markers.

    The median loops draw open sample rings in the *line's* colour (``marker_color``
    ``None`` → same hue, ``marker_filled`` ``False`` → rings). The Full VCG figure
    differs: MATLAB's ``scatter3(...'filled')`` then ``line`` land on different
    ColorOrder rows, so its markers are a *different* colour (blue), *filled*, under an
    orange line.
    """

    points: npt.NDArray[np.float64]  # (n, 3), display space
    color: RGB  # the connecting line's colour
    width: float
    marker_size: float
    name: str  # legend label (E2 renders the legend; E1 only carries it)
    marker_color: RGB | None = None  # None → the line's colour (median open rings)
    marker_filled: bool = False  # True → filled discs (Full VCG), else open rings


@dataclass(frozen=True)
class Marker:
    """A single two-tone dot. GL has no edge color, so the renderer stacks two dots."""

    point: npt.NDArray[np.float64]  # (3,), display space
    face: RGB
    edge: RGB
    size: float
    name: str


@dataclass(frozen=True)
class DotCloud:
    """The Propagation overlay's *filled* start-dots (MATLAB ``scatter3 'filled'``).

    Unlike the loop's open rings, these are solid discs with an edge colour, so the
    renderer stacks two scatters (face over edge), as it does for a :class:`Marker`.
    """

    points: npt.NDArray[np.float64]  # (n, 3), display space
    face: RGB
    edge: RGB
    size: float
    name: str  # one legend entry for the whole cloud


@dataclass(frozen=True)
class Vector:
    """One peak/area/basis vector, drawn ``tail`` -> ``tip`` (``plot_vectors``).

    ``tail`` is ``None`` for the peak/area vectors (they run from the origin, as
    ``plot_vectors`` draws them); E4's morphology basis vectors set it to the loop
    centroid so ``V1``/``V2``/``V3`` sprout from the loop's centre, not the origin.
    """

    tip: npt.NDArray[np.float64]  # (3,), display space
    color: RGB
    width: float
    dotted: bool  # False = peak vector (solid '-'); True = area vector (dotted ':')
    name: str
    tail: npt.NDArray[np.float64] | None = None  # (3,); None → the origin


@dataclass(frozen=True)
class SpeedOverlay:
    """The jet speed loop that *replaces* the QRS/T loops (``plot_speed_colored``).

    ``points``/``colors`` are consecutive endpoint **pairs** for a ``mode="lines"``
    item, each pair carrying one segment's speed colour (duplicated across its two
    vertices, so the segment reads as a single hard colour rather than a gradient).
    """

    points: npt.NDArray[np.float64]  # (2k, 3) display space
    colors: npt.NDArray[np.float64]  # (2k, 4) RGBA, one colour per segment (paired)
    width: float
    smax: float  # colorbar upper bound (mV/ms)


@dataclass(frozen=True)
class PlaneMesh:
    """The best-fit plane as a translucent, gridded quad patch (``surf(X,Y,Z)``).

    ``verts`` is a grid over the plane (built in its own in-plane basis so it hugs the
    loop — see :func:`_plane_mesh`) and ``faces`` its two-triangles-per-cell index list;
    the renderer draws the interior at ``color`` and the grid lines at ``edge`` (MATLAB
    ``surf`` shows both, ``alpha 0.1``).
    """

    verts: npt.NDArray[np.float64]  # (m, 3), display space
    faces: npt.NDArray[np.int_]  # (k, 3) triangle vertex indices
    color: RGB  # face colour (drawn translucent)
    edge: RGB  # grid-line colour
    name: str  # legend label
    #: Whether the renderer draws the grid lines (``surf`` shows them). The best-fit
    #: plane keeps them; the animation's projection walls set this ``False`` (MATLAB's
    #: ``patch(..., 'EdgeColor', 'none')`` — a flat translucent quad, no diagonal wire).
    draw_edges: bool = True


#: How a legend row's swatch is drawn, matching how the element itself renders:
#: ``line`` = solid line (peak/basis vectors); ``dotted`` = the area vectors' dash run;
#: ``ring`` = a line through an open ring (the loops); ``dot`` = a two-tone filled dot;
#: ``patch`` = a filled translucent square (the best-fit plane).
LegendGlyph = Literal["line", "dotted", "ring", "dot", "patch"]


@dataclass(frozen=True)
class LegendEntry:
    """One row of the loop legend: a symbol swatch and its label."""

    label: str
    color: RGB
    glyph: LegendGlyph = "line"
    edge: RGB | None = None  # the ``dot`` glyph's rim colour


@dataclass(frozen=True)
class OverlayOptions:
    """The three overlay checkboxes the *builder* acts on (Legend / Axes-at-Origin are
    view-only and never reach here)."""

    propagation: bool = False
    speed: bool = False
    vectors: bool = False


#: All-off overlays — the default for ``build_loop_scene`` (a module singleton, so it is
#: not re-constructed in the signature; frozen, so sharing it is safe).
NO_OVERLAYS = OverlayOptions()


@dataclass(frozen=True)
class LoopScene:
    """Everything the renderer needs: geometry, bounds, colors.

    ``data_bounds`` stays in **true mV** while ``points`` may have been stretched by
    ``scale`` (Square-Axes off, below) — so the axes box can label its ticks in mV
    while positioning them in display space.

    ``legend`` is *always* populated from whatever is drawn (mirroring MATLAB's
    ``build_legend`` reading the accumulated handle registry); the view decides whether
    to show it.
    """

    polylines: tuple[Polyline, ...]
    markers: tuple[Marker, ...]
    data_bounds: npt.NDArray[np.float64]  # (2, 3): true-mV min/max of every drawn point
    scale: npt.NDArray[np.float64]  # (3,) per-axis stretch applied; (1,1,1) if square
    bg: RGB
    axis_color: RGB  # box/grid/tick/label chrome (= MATLAB's `txtcolor`)
    dots: tuple[DotCloud, ...] = ()
    vectors: tuple[Vector, ...] = ()
    speed: SpeedOverlay | None = None
    legend: tuple[LegendEntry, ...] = ()
    surfaces: tuple[PlaneMesh, ...] = ()
    #: The subset of geometry the camera frames on, in true mV (``None`` → frame on
    #: ``data_bounds``, i.e. everything). E4 sets this to the main loop + plane + basis
    #: so a small main loop isn't shrunk to a speck by the large secondary context loop.
    focus_bounds: npt.NDArray[np.float64] | None = None


@dataclass(frozen=True)
class AnimationScene:
    """The animated VCG loop as plain data (``plot_animated_VCG.m``).

    ``loop`` is the *static* geometry the GL renderer draws once (the blue loop, the
    three translucent projection walls, the gray shadow curves, the origin dots).
    ``path`` is that same origin-shifted loop in **display space** (post Square-Axes
    stretch) — the track the moving dot walks, one row per sample. The three wall
    coordinates are likewise in display space, so :func:`animation_frame` can place the
    shadow dots and drop-lines on the walls without re-scaling. ``path_mv`` keeps the
    loop in **true mV** for the matplotlib side panels (which autoscale per axis and
    never see the stretch).
    """

    loop: LoopScene
    path: npt.NDArray[np.float64]  # (n, 3), display space — the moving-dot track
    path_mv: npt.NDArray[np.float64]  # (n, 3), true mV — for the 2D side panels
    floor_z: float  # display-space z of the frontal (XY) floor wall
    back_y: float  # display-space y of the transverse (XZ) back wall
    right_x: float  # display-space x of the sagittal (YZ) right wall


@dataclass(frozen=True)
class FrameGeometry:
    """Every moving element's position at one animation frame (display space).

    Mirrors the per-frame ``run_animation`` update block: the loop dot, one shadow dot
    per wall, and the three dashed drop-lines from the dot to each wall.
    """

    main_dot: npt.NDArray[np.float64]  # (3,) the dot on the loop
    floor_dot: npt.NDArray[np.float64]  # (3,) its shadow on the XY floor
    back_dot: npt.NDArray[np.float64]  # (3,) its shadow on the XZ back wall
    right_dot: npt.NDArray[np.float64]  # (3,) its shadow on the YZ right wall
    drop_floor: npt.NDArray[np.float64]  # (2, 3) dot -> floor
    drop_back: npt.NDArray[np.float64]  # (2, 3) dot -> back wall
    drop_right: npt.NDArray[np.float64]  # (2, 3) dot -> right wall


# -- camera --------------------------------------------------------------------------


class LoopView(NamedTuple):
    """A camera pose in **pyqtgraph** degrees (see :func:`matlab_view`)."""

    azimuth: float
    elevation: float
    roll: float = 0.0


def matlab_view(az: float, el: float, roll: float = 0.0) -> LoopView:
    """Convert a MATLAB ``view(az, el)`` into pyqtgraph camera angles.

    The two libraries measure azimuth from different axes. Going through the camera's
    unit direction vector settles it:

    * MATLAB    ``(sin az·cos el, −cos az·cos el, sin el)`` — azimuth from −Y toward +X.
    * pyqtgraph ``(cos el·cos az, cos el·sin az, sin el)``  — azimuth from +X toward +Y.

    which reduces to ``azimuth = az − 90`` in the ordinary case. Inverting the vector
    instead of applying that shortcut is what lets MATLAB's out-of-range angles through:
    the Transverse preset is ``view(0, 180)``, whose elevation has to fold back into
    pyqtgraph's ``[-90, 90]`` (it lands at azimuth 90, elevation 0).

    At ``el = ±90`` the direction is straight up/down, azimuth is degenerate (it cancels
    out of the vector), and only the ``az − 90`` shortcut still carries the in-plane
    rotation the Frontal preset needs — so use it there.
    """
    a, e = math.radians(az), math.radians(el)
    cos_e = math.cos(e)
    dz = math.sin(e)
    elevation = math.degrees(math.asin(min(1.0, max(-1.0, dz))))
    if abs(cos_e) < 1e-12:  # looking straight down an axis: azimuth cancels out
        azimuth = az - 90.0
    else:
        dx = math.sin(a) * cos_e
        dy = -math.cos(a) * cos_e
        azimuth = math.degrees(math.atan2(dy, dx))
    return LoopView(azimuth, elevation, roll)


#: ``view(23, -45)``, re-applied by MATLAB on every redraw (`plot_vcg_gui.m:220`).
DEFAULT_VIEW = matlab_view(23.0, -45.0)
#: The three Views buttons (`braveheart_gui.m:2146-2181`).
FRONTAL_VIEW = matlab_view(0.0, -90.0)  # view([0,-90]) — the XY plane
TRANSVERSE_VIEW = matlab_view(0.0, 180.0)  # view([0,180]) — the XZ plane
# view(-270,0) + CameraUpVector [0 -1 0]: looking down +X with −Y up, i.e. rolled 90°.
SAGITAL_VIEW = matlab_view(-270.0, 0.0, roll=90.0)
#: Degrees per press of the Move-Camera pad (MATLAB's `camorbit(..., 10, ...)`).
ORBIT_STEP = 10.0
#: The animated VCG's isometric pose (``plot_animated_VCG.m:91-93`` ``view(-37.5,30)``).
ANIMATION_VIEW = matlab_view(-37.5, 30.0)


# -- scenes --------------------------------------------------------------------------


def build_loop_scene(
    median_vcg: VCG | None,
    medianbeat: Beats | None,
    aps: Annoparams | None,
    palette: Palette,
    *,
    square_axes: bool = True,
    geh: VCGCalc | None = None,
    options: OverlayOptions = NO_OVERLAYS,
) -> LoopScene | None:
    """The median VCG loop + its checkbox overlays (= ``plot_vcg_gui.m``).

    ``None`` before Calculate, or when a lead is empty / the Q or S fiducial is gone —
    MATLAB's ``isempty(...) → return`` guard, which is what leaves the panel blank.

    The element order follows ``plot_vcg_gui.m:74-100`` (loops-or-speed → markers →
    propagation → vectors), because that is the order MATLAB's legend registry
    accumulates in and hence the legend row order. The **Vectors** overlay reads ``geh``
    verbatim: its tips live in GEH's origin-shifted, ``[Q,Tend]``-cropped frame while
    the loop is ``shift_xyz`` of the *full* median, so a tip need not land on the loop —
    MATLAB-faithful (``plot_vectors`` does the same), deliberately not "fixed".
    """
    if median_vcg is None or medianbeat is None or aps is None:
        return None
    if any(getattr(median_vcg, lead).size == 0 for lead in ("X", "Y", "Z", "VM")):
        return None

    q = fiducial(medianbeat, "Q")
    s = fiducial(medianbeat, "S")
    if q is None or s is None:
        return None

    shifted = shift_xyz(median_vcg.X, median_vcg.Y, median_vcg.Z, aps.origin_flag)
    points = np.column_stack((shifted.x, shifted.y, shifted.z))
    if not 0 <= q <= s < points.shape[0]:
        return None

    tend = fiducial(medianbeat, "Tend")
    legend: list[LegendEntry] = []

    # Speed replaces only the loop *lines* (markers/propagation/vectors still draw); if
    # it can't be built (no Tend, degenerate speed) fall back to the QRS/T loops.
    speed: SpeedOverlay | None = None
    if options.speed and tend is not None:
        speed = _build_speed_overlay(points, median_vcg, aps, q, s, tend)

    polylines: list[Polyline] = []
    if speed is None:
        polylines.append(
            Polyline(
                points[q : s + 1],
                palette.loop_qrs,
                LOOP_WIDTH,
                LOOP_MARKER_SIZE,
                "QRS Loop",
            )
        )
        legend.append(LegendEntry("QRS Loop", palette.loop_qrs, "ring"))
        t_loop = points[s + 1 :]  # to the end of the median beat, NOT to Tend
        if t_loop.size:
            polylines.append(
                Polyline(t_loop, palette.loop_t, LOOP_WIDTH, LOOP_MARKER_SIZE, "T Loop")
            )
            legend.append(LegendEntry("T Loop", palette.loop_t, "ring"))

    markers = (
        Marker(
            points[s], palette.loop_qrs_end, palette.loop_origin, DOT_SIZE, "QRS End"
        ),
        Marker(
            np.zeros(3), palette.loop_origin, palette.loop_qrs_end, DOT_SIZE, "Origin"
        ),
    )
    legend.append(
        LegendEntry("QRS End", palette.loop_qrs_end, "dot", palette.loop_origin)
    )
    legend.append(
        LegendEntry("Origin", palette.loop_origin, "dot", palette.loop_qrs_end)
    )

    dots: list[DotCloud] = []
    if options.propagation:
        for cloud in _build_propagation(points, palette, q, s):
            dots.append(cloud)
            legend.append(LegendEntry(cloud.name, cloud.face, "dot", cloud.edge))

    vectors: tuple[Vector, ...] = ()
    if options.vectors and geh is not None:
        vectors = _build_vectors(geh, palette)
        legend.extend(
            LegendEntry(v.name, v.color, "dotted" if v.dotted else "line")
            for v in vectors
        )

    return _assemble(
        tuple(polylines),
        markers,
        tuple(dots),
        vectors,
        speed,
        tuple(legend),
        palette,
        square_axes=square_axes,
    )


def _build_propagation(
    points: npt.NDArray[np.float64], palette: Palette, q: int, s: int
) -> list[DotCloud]:
    """The Propagation overlay's two start-dot clouds (``plot_propagation``).

    QRS: ``points[q : q+21]`` green over blue; T: ``points[s+1 : s+21]`` yellow on red.
    Slices auto-clip at the array end (a short/empty cloud is simply dropped).
    """
    clouds: list[DotCloud] = []
    qrs = points[q : q + PROP_QRS_SAMPLES]
    if qrs.size:
        clouds.append(
            DotCloud(
                qrs,
                palette.loop_prop_start,
                palette.loop_qrs,
                PROP_DOT_SIZE,
                "Start QRS Loop",
            )
        )
    t = points[s + 1 : s + 1 + PROP_T_SAMPLES]
    if t.size:
        clouds.append(
            DotCloud(
                t, palette.loop_qrs_end, palette.loop_t, PROP_DOT_SIZE, "Start T Loop"
            )
        )
    return clouds


def _build_vectors(geh: VCGCalc, palette: Palette) -> tuple[Vector, ...]:
    """The six peak/area vectors (``plot_vectors``), read verbatim from ``geh``.

    Peak vectors are drawn at true length; area vectors (voltage-time integrals, a
    different unit) share one display ``ratio`` so the trio stays comparable — pure view
    arithmetic, no library call.
    """
    qrs_peak = np.array([geh.XQ_peak, geh.YQ_peak, geh.ZQ_peak], dtype=float)
    t_peak = np.array([geh.XT_peak, geh.YT_peak, geh.ZT_peak], dtype=float)
    svg_peak = qrs_peak + t_peak
    qrs_area = np.array([geh.XQ_area, geh.YQ_area, geh.ZQ_area], dtype=float)
    t_area = np.array([geh.XT_area, geh.YT_area, geh.ZT_area], dtype=float)
    svg_area = np.array([geh.svg_x, geh.svg_y, geh.svg_z], dtype=float)

    eps = float(np.finfo(float).eps)
    ratio = min(
        _norm(qrs_peak) / max(_norm(qrs_area), eps),
        _norm(t_peak) / max(_norm(t_area), eps),
        _norm(svg_peak) / max(geh.svg_area_mag, eps),
    )
    svg = palette.loop_vector_svg
    return (
        Vector(qrs_peak, palette.loop_qrs, VECTOR_WIDTH, False, "Peak QRS"),
        Vector(t_peak, palette.loop_t, VECTOR_WIDTH, False, "Peak T"),
        Vector(svg_peak, svg, VECTOR_WIDTH, False, "Peak SVG"),
        Vector(
            _scale_to(qrs_area, _norm(qrs_area) * ratio),
            palette.loop_qrs,
            VECTOR_WIDTH,
            True,
            "Area QRS",
        ),
        Vector(
            _scale_to(t_area, _norm(t_area) * ratio),
            palette.loop_t,
            VECTOR_WIDTH,
            True,
            "Area T",
        ),
        Vector(
            _scale_to(svg_area, geh.svg_area_mag * ratio),
            svg,
            VECTOR_WIDTH,
            True,
            "Area SVG",
        ),
    )


def _build_speed_overlay(
    points: npt.NDArray[np.float64],
    median_vcg: VCG,
    aps: Annoparams,
    q: int,
    s: int,
    tend: int,
) -> SpeedOverlay | None:
    """The jet-coloured speed loop (``plot_speed_colored``), reusing E3's ``vcg_speed``.

    Segments ``points[i] -> points[i+1]`` for ``i`` in ``[Q, Tend]`` are coloured by
    ``speed_3d[i+1]``. ``smax`` normalises over the Q-onward tail MATLAB actually fills
    (``max(speed_3d)``). Returns ``None`` on a degenerate (all-zero / non-finite) speed,
    so the caller falls back to the plain loops.
    """
    # vcg_speed wants MATLAB 1-based fiducials (Controller.speed_trace lifts +1 too).
    trace = vcg_speed(
        median_vcg.X,
        median_vcg.Y,
        median_vcg.Z,
        median_vcg.sample_time(),
        q + 1,
        s + 1,
        tend + 1,
        aps.blanking_window_q,
        aps.blanking_window_t,
    )
    speed_3d = trace.speed_3d
    n = points.shape[0]
    tail = speed_3d[q + 1 :]
    finite = tail[np.isfinite(tail)]
    if finite.size == 0:
        return None
    smax = float(finite.max())
    if smax <= 0.0:
        return None

    seg_points: list[npt.NDArray[np.float64]] = []
    seg_colors: list[npt.NDArray[np.float64]] = []
    for i in range(q, tend + 1):
        if i + 1 >= n:
            break
        value = speed_3d[i + 1]
        if not np.isfinite(value):
            continue
        color = SPEED_COLORMAP[speed_color_index(float(value), smax)]
        seg_points.extend((points[i], points[i + 1]))
        seg_colors.extend((color, color))
    if not seg_points:
        return None
    return SpeedOverlay(
        np.asarray(seg_points, dtype=float),
        np.asarray(seg_colors, dtype=float),
        SPEED_WIDTH,
        smax,
    )


def speed_color_index(value: float, smax: float) -> int:
    """0-based index into :data:`SPEED_COLORMAP` (MATLAB ``round(v*256/smax)``).

    MATLAB rounds half away from zero and indexes ``jet`` in ``[1, 256]``; ``value`` and
    ``smax`` are non-negative, so ``floor(x + 0.5)`` reproduces the rounding, and the
    clamp guards both the ``round -> 0`` underflow (``jet(0)`` would error) and the top.
    """
    raw = int(math.floor(value * 256.0 / smax + 0.5))
    return int(np.clip(raw, 1, 256)) - 1


def _norm(vec: npt.NDArray[np.float64]) -> float:
    return float(np.linalg.norm(vec))


def _scale_to(
    vec: npt.NDArray[np.float64], target_len: float
) -> npt.NDArray[np.float64]:
    """MATLAB ``scale_to``: ``vec`` re-scaled to ``target_len``, keeping direction."""
    norm = _norm(vec)
    if norm == 0.0:
        return vec.astype(float)
    return vec / norm * target_len


def dashed_segments(
    start: npt.NDArray[np.float64], end: npt.NDArray[np.float64], dash_len: float
) -> npt.NDArray[np.float64]:
    """Break ``start``->``end`` into on/off dash pairs for a ``mode="lines"`` GL item.

    GL has no native dash, so the dotted (area) vectors are drawn as a run of short
    solid spans (``dash_len`` on, ``dash_len`` off). Returns ``(2m, 3)`` consecutive
    endpoint pairs; a zero-length or non-positive ``dash_len`` degenerates to a segment.
    """
    seg = end - start
    total = _norm(seg)
    if total == 0.0 or dash_len <= 0.0:
        return np.vstack((start, end))
    direction = seg / total
    pairs: list[npt.NDArray[np.float64]] = []
    pos = 0.0
    while pos < total:
        a = pos
        b = min(pos + dash_len, total)
        pairs.append(start + direction * a)
        pairs.append(start + direction * b)
        pos += 2.0 * dash_len
    return np.asarray(pairs, dtype=float)


def build_full_vcg_scene(
    vcg: VCG | None, palette: Palette, *, square_axes: bool = True
) -> LoopScene | None:
    """The whole filtered rhythm VCG (= ``full_vcg_button_Callback``, "Raw VCG Data").

    One unsplit loop over every sample — no beat removal, no QRS/T split, no fiducial
    dots. MATLAB reverses the Y axis on this figure (``set(gca,'Ydir','reverse')``);
    with
    no axis-direction control in GL we negate Y instead, which looks the same.

    Colours/weights follow the plain MATLAB figure exactly: an orange thin line over
    small blue *filled* dots (the ColorOrder-row-1-then-2 effect ``full_vcg_*`` encode).
    """
    if vcg is None or vcg.X.size == 0:
        return None
    points = np.column_stack((vcg.X, -vcg.Y, vcg.Z))  # MATLAB-parity: Ydir reverse
    line = Polyline(
        points,
        palette.full_vcg_line,  # orange line (ColorOrder row 2)
        FULL_VCG_LINE_WIDTH,
        FULL_VCG_MARKER_SIZE,
        "VCG",
        marker_color=palette.full_vcg_marker,  # blue filled dots (row 1)
        marker_filled=True,
    )
    # Full VCG has no overlay checkboxes, so no legend (its view shows no scene.legend).
    return _assemble((line,), (), (), (), None, (), palette, square_axes=square_axes)


def build_morph_scene(
    median_vcg: VCG | None,
    medianbeat: Beats | None,
    palette: Palette,
    *,
    loop: Literal["qrs", "t"] = "qrs",
    square_axes: bool = False,
    show_basis: bool = True,
) -> LoopScene | None:
    """The VCG-Morphology best-fit-plane figure (= ``vcg_loop_fig_GUI.m``).

    Slices the **raw** median VCG into a QRS loop (``[Qon, Qoff]``) and a T loop
    (``[Qoff, Tend]``) — exactly as ``VCG_Morphology`` does, no origin shift — then fits
    the *main* loop (chosen by ``loop``) to a plane with the golden
    :func:`~braveheart.metrics.plane_svd`. Draws the green translucent plane, the black
    main / gray secondary / red projected loops, and (when ``show_basis``) the three RGB
    basis vectors from the loop centroid. ``None`` before Calculate or when a fiducial
    is missing (MATLAB's ``isempty`` guard).

    The plane coefficients ``A,B,C`` and basis ``V`` come from ``plane_svd``; the
    centroid and projected loop are re-derived here exactly as the MATLAB figure does
    locally (``cent = mean``; ``q_proj = q - (q-cent)·n · n``) — trivial geometry over
    already-validated numbers, pinned by the headless scene test (the §3 posture E1/E2
    use for ``shift_xyz``/propagation).
    """
    if median_vcg is None or medianbeat is None:
        return None
    if any(getattr(median_vcg, lead).size == 0 for lead in ("X", "Y", "Z")):
        return None

    q = fiducial(medianbeat, "Q")
    s = fiducial(medianbeat, "S")
    tend = fiducial(medianbeat, "Tend")
    if q is None or s is None or tend is None:
        return None
    pts = np.column_stack((median_vcg.X, median_vcg.Y, median_vcg.Z))
    if not 0 <= q <= s <= tend < pts.shape[0]:
        return None

    qrs_loop = pts[q : s + 1]
    t_loop = pts[s : tend + 1]
    if qrs_loop.shape[0] < 3 or t_loop.shape[0] < 3:
        return None

    if loop == "qrs":
        main, secondary = qrs_loop, t_loop
        main_name, sec_name = "QRS Loop", "T Loop"
    else:
        main, secondary = t_loop, qrs_loop
        main_name, sec_name = "T Loop", "QRS Loop"

    res = plane_svd(main[:, 0], main[:, 1], main[:, 2])
    normal = res.normal
    cent = main.mean(axis=0)
    projected = main - np.outer((main - cent) @ normal, normal)

    legend: list[LegendEntry] = []
    plane = _plane_mesh(main, cent, res.V, palette.plane, palette.vert_lines)

    polylines = [
        Polyline(
            main,
            palette.loop_main,
            MORPH_LOOP_WIDTH,
            MORPH_MARKER_SIZE,
            main_name,
            marker_filled=True,
        ),
        Polyline(
            secondary,
            palette.loop_secondary,
            MORPH_SECONDARY_WIDTH,
            MORPH_SECONDARY_MARKER_SIZE,
            sec_name,
            marker_filled=True,
        ),
        Polyline(
            projected,
            palette.loop_projected,
            MORPH_LOOP_WIDTH,
            MORPH_MARKER_SIZE,
            "Projected to Best-fit Plane",
            marker_filled=True,
        ),
    ]
    legend.append(LegendEntry(main_name, palette.loop_main, "ring"))
    legend.append(LegendEntry(sec_name, palette.loop_secondary, "ring"))
    legend.append(
        LegendEntry("Projected to Best-fit Plane", palette.loop_projected, "ring")
    )

    vectors: list[Vector] = []
    if show_basis:
        basis = (
            (res.V[:, 0], palette.eigen_v1, "V1"),
            (res.V[:, 1], palette.eigen_v2, "V2"),
            (res.V[:, 2], palette.eigen_v3, "V3 (Normal)"),
        )
        for vec, color, name in basis:
            vectors.append(
                Vector(cent + vec, color, MORPH_BASIS_WIDTH, False, name, tail=cent)
            )
            legend.append(LegendEntry(name, color, "line"))

    legend.append(LegendEntry("Best-fit Plane", palette.plane, "patch"))

    # Frame the camera on the plane-fit subject — the main loop, its projection, plane,
    # and basis vectors — not the large secondary context loop, which would otherwise
    # shrink a small main loop (the T loop) to a speck (it still draws, past the frame).
    focus = [main, projected, plane.verts, *(v.tip.reshape(1, 3) for v in vectors)]

    return _assemble(
        tuple(polylines),
        (),
        (),
        tuple(vectors),
        None,
        tuple(legend),
        palette,
        square_axes=square_axes,
        surfaces=(plane,),
        focus=tuple(focus),
    )


def _plane_mesh(
    loop_pts: npt.NDArray[np.float64],
    cent: npt.NDArray[np.float64],
    v: npt.NDArray[np.float64],
    color: RGB,
    edge: RGB,
) -> PlaneMesh:
    """A gridded quad patch of the best-fit plane, sized to the loop's footprint.

    MATLAB parameterises the plane as ``z = A·x + B·y + C`` over the loop's X/Y extent
    and lets the axis limits clip the surface. That is unusable in GL (no clipping):
    for a near-vertical plane (normal Z-component ≈ 0) the ``A``/``B`` coefficients blow
    up and the mesh spans a huge Z range that swamps the loop and the camera framing.

    So the patch is built in the plane's **own** orthonormal in-plane basis instead —
    ``v[:,0]`` and ``v[:,1]`` from :func:`plane_svd` — spanning the loop's projected
    extent along each. Every vertex still lies on the best-fit plane (so ``z = A·x + B·y
    + C`` holds), but the quad now hugs the loop at any orientation and never explodes.
    """
    u_axis, w_axis = v[:, 0], v[:, 1]
    rel = loop_pts - cent
    pu, pw = rel @ u_axis, rel @ w_axis
    gu = np.linspace(pu.min(), pu.max(), MORPH_PLANE_NX)
    gw = np.linspace(pw.min(), pw.max(), MORPH_PLANE_NY)
    grid_u, grid_w = np.meshgrid(gu, gw)  # (ny, nx)
    verts = (
        cent + grid_u.ravel()[:, None] * u_axis + grid_w.ravel()[:, None] * w_axis
    ).astype(float)

    ny, nx = grid_u.shape
    rows, cols = np.mgrid[0 : ny - 1, 0 : nx - 1]
    tl = (rows * nx + cols).ravel()  # top-left vertex index of each cell
    tr, bl, br = tl + 1, tl + nx, tl + nx + 1
    faces = np.vstack(
        (np.column_stack((tl, tr, bl)), np.column_stack((tr, br, bl)))
    ).astype(np.int_)
    return PlaneMesh(verts, faces, color, edge, "Best-fit Plane")


#: The animated loop's per-sample filled dots and shadow-line weight (``scatter3(...,50,
#: 'filled')`` / ``plot3(..., 'LineWidth', 2)``).
ANIM_LOOP_MARKER_SIZE = 5.0
ANIM_SHADOW_WIDTH = 2.0


def build_animation_scene(
    median_vcg: VCG | None,
    aps: Annoparams | None,
    palette: Palette,
    *,
    square_axes: bool = True,
) -> AnimationScene | None:
    """The animated VCG loop's geometry + moving-dot track (``plot_animated_VCG``).

    ``None`` before Calculate or on an empty lead. Origin-shifts the whole median beat
    via the golden ``shift_xyz`` (as ``build_loop_scene`` does, no fiducial split: the
    animation walks sample 1->N of the median). Places the three projection walls at the
    loop's own extremes (floor = XY at ``z=zmax``, back = XZ at ``y=ymin``, right = YZ
    at ``x=xmax``) so shadows and moving dots sit on the box faces, then reuses
    :func:`_assemble` for the Square-Axes stretch.

    Not a §3 compute-escape: the only transform is ``shift_xyz`` (already golden); the
    rest is projecting a loop onto three planes and placing dots -- view geometry §3
    keeps local, pinned by the headless scene test.
    """
    points = shift_median_loop(median_vcg, aps)
    if points is None:
        return None

    lo, hi = points.min(axis=0), points.max(axis=0)
    zmax, ymin, xmax = float(hi[2]), float(lo[1]), float(hi[0])

    loop = Polyline(
        points,
        ANIM_LOOP_COLOR,
        LOOP_WIDTH,
        ANIM_LOOP_MARKER_SIZE,
        "VCG",
        marker_filled=True,
    )
    shadows = (
        Polyline(
            _project_to_plane(points, 2, zmax),
            ANIM_SHADOW_COLOR,
            ANIM_SHADOW_WIDTH,
            0.0,
            "XY Shadow",
        ),
        Polyline(
            _project_to_plane(points, 1, ymin),
            ANIM_SHADOW_COLOR,
            ANIM_SHADOW_WIDTH,
            0.0,
            "XZ Shadow",
        ),
        Polyline(
            _project_to_plane(points, 0, xmax),
            ANIM_SHADOW_COLOR,
            ANIM_SHADOW_WIDTH,
            0.0,
            "YZ Shadow",
        ),
    )
    walls = (
        _wall_mesh(2, zmax, lo, hi, ANIM_FRONTAL_COLOR),
        _wall_mesh(1, ymin, lo, hi, ANIM_TRANSVERSE_COLOR),
        _wall_mesh(0, xmax, lo, hi, ANIM_SAG_COLOR),
    )
    origin = palette.loop_origin
    markers = (
        Marker(np.zeros(3), origin, origin, DOT_SIZE, "Origin"),
        Marker(np.array([0.0, 0.0, zmax]), origin, origin, DOT_SIZE, "XY Origin"),
        Marker(np.array([0.0, ymin, 0.0]), origin, origin, DOT_SIZE, "XZ Origin"),
        Marker(np.array([xmax, 0.0, 0.0]), origin, origin, DOT_SIZE, "YZ Origin"),
    )

    scene = _assemble(
        (loop, *shadows),
        markers,
        (),
        (),
        None,
        (),
        palette,
        square_axes=square_axes,
        surfaces=walls,
    )
    # `_assemble` may have stretched each point by `scene.scale` (Square Axes off): read
    # the dot track off the (now display-space) loop polyline, and scale the wall
    # coords the same way so the shadows land on them.
    scale = scene.scale
    path = scene.polylines[0].points
    return AnimationScene(
        loop=scene,
        path=path,
        path_mv=points,
        floor_z=zmax * float(scale[2]),
        back_y=ymin * float(scale[1]),
        right_x=xmax * float(scale[0]),
    )


def shift_median_loop(
    median_vcg: VCG | None, aps: Annoparams | None
) -> npt.NDArray[np.float64] | None:
    """The origin-shifted median VCG loop as ``(n, 3)`` true-mV points, or ``None``.

    Shared by :func:`build_animation_scene` (which walls + scales it for GL) and the
    matplotlib side panels (which plot it verbatim). The one transform is the golden
    ``shift_xyz``; ``None`` before Calculate, on an empty lead, or a 1-sample loop.
    """
    if median_vcg is None or aps is None:
        return None
    if any(getattr(median_vcg, lead).size == 0 for lead in ("X", "Y", "Z")):
        return None
    shifted = shift_xyz(median_vcg.X, median_vcg.Y, median_vcg.Z, aps.origin_flag)
    points = np.column_stack((shifted.x, shifted.y, shifted.z))
    if points.shape[0] < 2:
        return None
    return points


def _project_to_plane(
    points: npt.NDArray[np.float64], axis: int, at: float
) -> npt.NDArray[np.float64]:
    """The loop projected onto an axis-aligned plane (its shadow): one coord pinned."""
    proj = points.copy()
    proj[:, axis] = at
    return proj


def _wall_mesh(
    axis: int,
    at: float,
    lo: npt.NDArray[np.float64],
    hi: npt.NDArray[np.float64],
    color: RGB,
) -> PlaneMesh:
    """A translucent rectangular wall on an axis-aligned plane (MATLAB ``patch``).

    ``axis`` is pinned at ``at``; the quad spans ``[lo, hi]`` on the other two axes. Two
    triangles, no grid lines (``draw_edges=False``).
    """
    a, b = (i for i in range(3) if i != axis)
    verts = np.zeros((4, 3))
    for k, (fa, fb) in enumerate(
        ((lo[a], lo[b]), (hi[a], lo[b]), (hi[a], hi[b]), (lo[a], hi[b]))
    ):
        verts[k, axis] = at
        verts[k, a] = fa
        verts[k, b] = fb
    faces = np.array([[0, 1, 2], [0, 2, 3]], dtype=np.int_)
    return PlaneMesh(verts, faces, color, color, "Projection Wall", draw_edges=False)


def animation_frame(anim: AnimationScene, i: int) -> FrameGeometry:
    """Every moving element's position at frame ``i`` (= one ``run_animation`` step)."""
    px, py, pz = (float(v) for v in anim.path[i])
    return FrameGeometry(
        main_dot=np.array([px, py, pz]),
        floor_dot=np.array([px, py, anim.floor_z]),
        back_dot=np.array([px, anim.back_y, pz]),
        right_dot=np.array([anim.right_x, py, pz]),
        drop_floor=np.array([[px, py, pz], [px, py, anim.floor_z]]),
        drop_back=np.array([[px, py, pz], [px, anim.back_y, pz]]),
        drop_right=np.array([[px, py, pz], [anim.right_x, py, pz]]),
    )


def frame_indices(n: int, step: int) -> range:
    """The sample indices the animation visits (0-based; = MATLAB ``1:step:N``)."""
    return range(0, n, max(1, int(step)))


def _assemble(
    polylines: tuple[Polyline, ...],
    markers: tuple[Marker, ...],
    dots: tuple[DotCloud, ...],
    vectors: tuple[Vector, ...],
    speed: SpeedOverlay | None,
    legend: tuple[LegendEntry, ...],
    palette: Palette,
    *,
    square_axes: bool,
    surfaces: tuple[PlaneMesh, ...] = (),
    focus: tuple[npt.NDArray[np.float64], ...] = (),
) -> LoopScene:
    """Bound the drawn points, apply the Square-Axes stretch, and pack the scene.

    ``focus`` (if given) is the subset of point arrays the camera should frame on; its
    true-mV bounds land on ``LoopScene.focus_bounds``. Empty → the camera frames on
    everything (``data_bounds``).
    """
    drawn = [p.points for p in polylines if p.points.size]
    drawn += [m.point.reshape(1, 3) for m in markers]
    drawn += [d.points for d in dots if d.points.size]
    drawn += [v.tip.reshape(1, 3) for v in vectors]
    drawn += [v.tail.reshape(1, 3) for v in vectors if v.tail is not None]
    drawn += [sf.verts for sf in surfaces if sf.verts.size]
    if speed is not None and speed.points.size:
        drawn.append(speed.points)
    stacked = np.vstack(drawn)
    lo, hi = stacked.min(axis=0), stacked.max(axis=0)

    focus_bounds: npt.NDArray[np.float64] | None = None
    if focus:
        f = np.vstack([a for a in focus if a.size])
        focus_bounds = np.vstack((f.min(axis=0), f.max(axis=0)))

    scale = _axis_scale(lo, hi, square_axes=square_axes)
    if not square_axes:
        polylines = tuple(replace(p, points=p.points * scale) for p in polylines)
        markers = tuple(replace(m, point=m.point * scale) for m in markers)
        dots = tuple(replace(d, points=d.points * scale) for d in dots)
        vectors = tuple(
            replace(
                v,
                tip=v.tip * scale,
                tail=None if v.tail is None else v.tail * scale,
            )
            for v in vectors
        )
        surfaces = tuple(replace(sf, verts=sf.verts * scale) for sf in surfaces)
        if speed is not None:
            speed = replace(speed, points=speed.points * scale)

    return LoopScene(
        polylines=polylines,
        markers=markers,
        data_bounds=np.vstack(
            (lo, hi)
        ),  # true mV — the stretch must not reach the ticks
        scale=scale,
        bg=palette.fig_bg,
        axis_color=palette.vert_lines,
        dots=dots,
        vectors=vectors,
        speed=speed,
        legend=legend,
        surfaces=surfaces,
        focus_bounds=focus_bounds,
    )


def _axis_scale(
    lo: npt.NDArray[np.float64], hi: npt.NDArray[np.float64], *, square_axes: bool
) -> npt.NDArray[np.float64]:
    """MATLAB's ``daspect`` in display space.

    Square Axes on = ``daspect([1 1 1])``, which is what GL already does natively, so
    the
    faithful case costs nothing. Off = ``daspect('auto')``, where MATLAB stretches every
    axis to fill the box; we reproduce that by scaling each axis to the widest one's
    range. Scaling is *through zero*, so the origin dot stays exactly at ``(0,0,0)``.
    """
    if square_axes:
        return np.ones(3)
    span = hi - lo
    widest = float(span.max())
    if widest <= 0.0:  # a single point — nothing to stretch
        return np.ones(3)
    safe = np.where(span > 0.0, span, 1.0)
    return np.where(span > 0.0, widest / safe, 1.0)


__all__ = [
    "ANIMATION_VIEW",
    "ANIM_DOT_COLOR",
    "ANIM_FRONTAL_COLOR",
    "ANIM_LOOP_COLOR",
    "ANIM_SAG_COLOR",
    "ANIM_SHADOW_COLOR",
    "ANIM_TRANSVERSE_COLOR",
    "DEFAULT_VIEW",
    "FRONTAL_VIEW",
    "ORBIT_STEP",
    "SAGITAL_VIEW",
    "SPEED_COLORMAP",
    "TRANSVERSE_VIEW",
    "AnimationScene",
    "DotCloud",
    "FrameGeometry",
    "LegendEntry",
    "LegendGlyph",
    "LoopScene",
    "LoopView",
    "Marker",
    "OverlayOptions",
    "PlaneMesh",
    "Polyline",
    "SpeedOverlay",
    "Vector",
    "animation_frame",
    "build_animation_scene",
    "build_full_vcg_scene",
    "build_loop_scene",
    "build_morph_scene",
    "dashed_segments",
    "frame_indices",
    "matlab_view",
    "shift_median_loop",
    "speed_color_index",
]
