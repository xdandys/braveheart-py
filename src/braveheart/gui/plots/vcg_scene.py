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
from typing import TYPE_CHECKING, NamedTuple

import numpy as np

from braveheart.gui.plots._fiducials import fiducial
from braveheart.math import shift_xyz

if TYPE_CHECKING:
    import numpy.typing as npt

    from braveheart.core import Annoparams
    from braveheart.core.beats import Beats
    from braveheart.core.vcg import VCG
    from braveheart.gui.theme import RGB, Palette

#: Width of a loop's connecting polyline (MATLAB ``plot3(..., 'LineWidth', 2)``, drawn
#: a touch heavier here so it reads clearly against the denser grid).
LOOP_WIDTH = 3.0
#: Loop sample markers, in pixels (MATLAB ``scatter3(..., 20, ...)`` is an *area*).
#: Drawn as open rings (``gl_scatter``), so a bigger diameter reads clearly, not filled.
LOOP_MARKER_SIZE = 8.5
#: The QRS-End / Origin dots, in pixels (MATLAB area 60 — three times the loop's).
DOT_SIZE = 12.0


@dataclass(frozen=True)
class Polyline:
    """One loop: a connected point run, drawn as a line *and* its sample markers."""

    points: npt.NDArray[np.float64]  # (n, 3), display space
    color: RGB
    width: float
    marker_size: float
    name: str  # legend label (E2 renders the legend; E1 only carries it)


@dataclass(frozen=True)
class Marker:
    """A single two-tone dot. GL has no edge color, so the renderer stacks two dots."""

    point: npt.NDArray[np.float64]  # (3,), display space
    face: RGB
    edge: RGB
    size: float
    name: str


@dataclass(frozen=True)
class LoopScene:
    """Everything the renderer needs: geometry, bounds, colors.

    ``data_bounds`` stays in **true mV** while ``points`` may have been stretched by
    ``scale`` (Square-Axes off, below) — so the axes box can label its ticks in mV
    while positioning them in display space.
    """

    polylines: tuple[Polyline, ...]
    markers: tuple[Marker, ...]
    data_bounds: npt.NDArray[np.float64]  # (2, 3): true-mV min/max of every drawn point
    scale: npt.NDArray[np.float64]  # (3,) per-axis stretch applied; (1,1,1) if square
    bg: RGB
    axis_color: RGB  # box/grid/tick/label chrome (= MATLAB's `txtcolor`)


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
) -> LoopScene | None:
    """The median VCG loop (= ``plot_vcg_gui.m``'s ``plot_loops`` branch).

    ``None`` before Calculate, or when a lead is empty / the Q or S fiducial is gone —
    MATLAB's ``isempty(...) → return`` guard, which is what leaves the panel blank.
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

    polylines = [
        Polyline(
            points[q : s + 1],
            palette.loop_qrs,
            LOOP_WIDTH,
            LOOP_MARKER_SIZE,
            "QRS Loop",
        )
    ]
    t_loop = points[s + 1 :]  # to the end of the median beat, NOT to Tend
    if t_loop.size:
        polylines.append(
            Polyline(t_loop, palette.loop_t, LOOP_WIDTH, LOOP_MARKER_SIZE, "T Loop")
        )

    markers = (
        Marker(
            points[s], palette.loop_qrs_end, palette.loop_origin, DOT_SIZE, "QRS End"
        ),
        Marker(
            np.zeros(3), palette.loop_origin, palette.loop_qrs_end, DOT_SIZE, "Origin"
        ),
    )
    return _assemble(tuple(polylines), markers, palette, square_axes=square_axes)


def build_full_vcg_scene(
    vcg: VCG | None, palette: Palette, *, square_axes: bool = True
) -> LoopScene | None:
    """The whole filtered rhythm VCG (= ``full_vcg_button_Callback``, "Raw VCG Data").

    One unsplit loop over every sample — no beat removal, no QRS/T split, no fiducial
    dots. MATLAB reverses the Y axis on this figure (``set(gca,'Ydir','reverse')``);
    with
    no axis-direction control in GL we negate Y instead, which looks the same.
    """
    if vcg is None or vcg.X.size == 0:
        return None
    points = np.column_stack((vcg.X, -vcg.Y, vcg.Z))  # MATLAB-parity: Ydir reverse
    line = Polyline(points, palette.loop_qrs, LOOP_WIDTH, LOOP_MARKER_SIZE, "VCG")
    return _assemble((line,), (), palette, square_axes=square_axes)


def _assemble(
    polylines: tuple[Polyline, ...],
    markers: tuple[Marker, ...],
    palette: Palette,
    *,
    square_axes: bool,
) -> LoopScene:
    """Bound the drawn points, apply the Square-Axes stretch, and pack the scene."""
    drawn = [p.points for p in polylines if p.points.size]
    drawn += [m.point.reshape(1, 3) for m in markers]
    stacked = np.vstack(drawn)
    lo, hi = stacked.min(axis=0), stacked.max(axis=0)

    scale = _axis_scale(lo, hi, square_axes=square_axes)
    if not square_axes:
        polylines = tuple(replace(p, points=p.points * scale) for p in polylines)
        markers = tuple(replace(m, point=m.point * scale) for m in markers)

    return LoopScene(
        polylines=polylines,
        markers=markers,
        data_bounds=np.vstack(
            (lo, hi)
        ),  # true mV — the stretch must not reach the ticks
        scale=scale,
        bg=palette.fig_bg,
        axis_color=palette.vert_lines,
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
    "TRANSVERSE_VIEW",
    "LoopScene",
    "LoopView",
    "Marker",
    "Polyline",
    "build_full_vcg_scene",
    "build_loop_scene",
    "matlab_view",
]
