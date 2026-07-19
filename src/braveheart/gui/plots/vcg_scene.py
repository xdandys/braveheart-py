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

#: The jet colormap the Speed overlay maps loop speed onto (MATLAB ``jet(256)``). Built
#: once and shared verbatim with the colorbar widget (``vcg_overlays``) so bar and loop
#: agree.
SPEED_COLORMAP: npt.NDArray[np.float64] = colormaps["jet"](np.linspace(0.0, 1.0, 256))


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
    """One peak/area vector, drawn origin ``(0,0,0)`` -> ``tip`` (``plot_vectors``)."""

    tip: npt.NDArray[np.float64]  # (3,), display space; the tail is always the origin
    color: RGB
    width: float
    dotted: bool  # False = peak vector (solid '-'); True = area vector (dotted ':')
    name: str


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


#: How a legend row's swatch is drawn, matching how the element itself renders:
#: ``line`` = solid line (peak vectors); ``dotted`` = the area vectors' dash run;
#: ``ring`` = a line through an open ring (the loops); ``dot`` = a two-tone filled dot.
LegendGlyph = Literal["line", "dotted", "ring", "dot"]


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
) -> LoopScene:
    """Bound the drawn points, apply the Square-Axes stretch, and pack the scene."""
    drawn = [p.points for p in polylines if p.points.size]
    drawn += [m.point.reshape(1, 3) for m in markers]
    drawn += [d.points for d in dots if d.points.size]
    drawn += [v.tip.reshape(1, 3) for v in vectors]
    if speed is not None and speed.points.size:
        drawn.append(speed.points)
    stacked = np.vstack(drawn)
    lo, hi = stacked.min(axis=0), stacked.max(axis=0)

    scale = _axis_scale(lo, hi, square_axes=square_axes)
    if not square_axes:
        polylines = tuple(replace(p, points=p.points * scale) for p in polylines)
        markers = tuple(replace(m, point=m.point * scale) for m in markers)
        dots = tuple(replace(d, points=d.points * scale) for d in dots)
        vectors = tuple(replace(v, tip=v.tip * scale) for v in vectors)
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
    "DEFAULT_VIEW",
    "FRONTAL_VIEW",
    "ORBIT_STEP",
    "SAGITAL_VIEW",
    "SPEED_COLORMAP",
    "TRANSVERSE_VIEW",
    "DotCloud",
    "LegendEntry",
    "LegendGlyph",
    "LoopScene",
    "LoopView",
    "Marker",
    "OverlayOptions",
    "Polyline",
    "SpeedOverlay",
    "Vector",
    "build_full_vcg_scene",
    "build_loop_scene",
    "dashed_segments",
    "matlab_view",
    "speed_color_index",
]
