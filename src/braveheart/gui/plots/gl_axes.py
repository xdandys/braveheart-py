"""``GLAxesBox`` — MATLAB-style boxed 3D axes for a pyqtgraph GL view.

pyqtgraph draws no axes at all: no box, no grid, no ticks, no labels. MATLAB's VCG axis
has all four, so this rebuilds them out of GL primitives:

* three **gridded back-walls** — and, as in MATLAB, *which* three of the box's six faces
  are drawn flips as you orbit, so the grid is always behind the loop rather than in
  front of it (:func:`far_faces`);
* **rulers crossing at the origin**, carrying the numeric **tick labels in mV** —
  this is
  MATLAB's *Axes at Origin*, which the ``.fig`` ships checked, so it is what the default
  render looks like (E2 wires the checkbox that moves the rulers back to the box edge);
* bold **X / Y / Z** names at the positive end of each ruler.

Ticks come from matplotlib's ``MaxNLocator`` — the same "nice numbers" engine every 2D
canvas already uses, rather than a hand-rolled one.

Kept loop-agnostic on purpose: **E4's morphology plane reuses it.** Imports
``pyqtgraph.opengl``, so import it lazily, behind ``gl_support.gl_available()``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from matplotlib.ticker import MaxNLocator
from pyqtgraph.opengl import GLLinePlotItem, GLTextItem
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont

#: Center every label on its 3D anchor point. GLTextItem defaults to
#: AlignLeft|AlignBottom, which grows the text up-and-right from `pos` — so an identical
#: world-space nudge reads as "close to the axis" when it pushes the label toward the
#: text's growth direction and "far" when it pushes it away. Centering makes clearance
#: symmetric and direction-independent.
_CENTER = Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter

if TYPE_CHECKING:
    import numpy.typing as npt

    from braveheart.gui.plots.gl_view import CameraGLView
    from braveheart.gui.theme import RGB

#: Target number of tick intervals per axis.
_TICK_BINS = 7
#: Grid-line opacity on the back-walls — present but never competing with the loop.
_GRID_ALPHA = 0.25
#: Ruler opacity: the axes through the origin read as solid chrome.
_RULER_ALPHA = 0.9
#: Line widths, in px: the origin rulers a touch heavier than the faint grid.
_GRID_WIDTH = 1.0
_RULER_WIDTH = 1.6
#: Tick label / axis name point sizes (MATLAB uses bold 14 for the names).
_TICK_FONT_PT = 9
_NAME_FONT_PT = 12
#: Tick labels are nudged off their ruler by this fraction of the axis extent.
_LABEL_OFFSET = 0.03
#: Axis names sit near the positive end of their ruler, nudged off the axis line by this
#: fraction of the extent (positively, so they clear the negatively-nudged tick labels).
_NAME_OFFSET = 0.03
#: ...and pulled this far *inside* the box from the positive end, so they read as part
#: of the chart rather than floating at its very edge.
_NAME_INSET = 0.05

_AXIS_NAMES = ("X", "Y", "Z")


def tick_values(
    lo: float, hi: float, nbins: int = _TICK_BINS
) -> npt.NDArray[np.float64]:
    """Round tick locations inside ``[lo, hi]`` — matplotlib's locator, not a hand-roll.

    Reusing a real locator is what keeps the 3D ticks in step with the 2D canvases'.
    """
    if not np.isfinite([lo, hi]).all() or hi <= lo:
        return np.zeros(0)
    ticks = MaxNLocator(nbins=nbins, steps=[1, 2, 2.5, 5, 10]).tick_values(lo, hi)
    return np.asarray([t for t in ticks if lo <= t <= hi], dtype=float)


def far_faces(camera: npt.ArrayLike, center: npt.ArrayLike) -> tuple[int, int, int]:
    """Which face of each axis pair is the *back* one, as seen from ``camera``.

    Returns one index per axis: ``0`` = the wall at that axis's minimum, ``1`` = at its
    maximum. The back wall is always the one on the far side of the box from the camera,
    which is what keeps the grid behind the data as the view rotates.
    """
    cam = np.asarray(camera, dtype=float).ravel()
    mid = np.asarray(center, dtype=float).ravel()
    return (
        int(cam[0] <= mid[0]),
        int(cam[1] <= mid[1]),
        int(cam[2] <= mid[2]),
    )


def wall_segments(
    axis: int,
    at: float,
    lo: npt.NDArray[np.float64],
    hi: npt.NDArray[np.float64],
    ticks: tuple[npt.NDArray[np.float64], ...],
) -> npt.NDArray[np.float64]:
    """Grid-line segments for the wall perpendicular to ``axis``, sitting at ``at``.

    The wall spans the other two axes; it is ruled at each of *their* tick positions.
    Returned flat as consecutive point pairs, for a ``GLLinePlotItem(mode="lines")``.
    """
    u, v = [i for i in range(3) if i != axis]
    segments: list[list[float]] = []
    for a, b in ((u, v), (v, u)):
        for t in ticks[a]:
            start = np.zeros(3)
            end = np.zeros(3)
            start[axis] = end[axis] = at
            start[a] = end[a] = t
            start[b], end[b] = lo[b], hi[b]
            segments.extend((start.tolist(), end.tolist()))
    if not segments:
        return np.zeros((0, 3))
    return np.asarray(segments, dtype=float)


def ruler_endpoints(
    axis: int,
    lo: npt.NDArray[np.float64],
    hi: npt.NDArray[np.float64],
    cross_uv: tuple[float, float],
) -> npt.NDArray[np.float64]:
    """The ``(2, 3)`` line for the ruler along ``axis``, ``lo[axis]``→``hi[axis]``.

    ``cross_uv`` are the coordinates on the other two axes the ruler passes through —
    ``(0, 0)`` for the origin-crossing rulers, or a box-edge corner for the edge rulers.
    """
    u, v = (i for i in range(3) if i != axis)
    start = np.zeros(3)
    end = np.zeros(3)
    start[axis], end[axis] = lo[axis], hi[axis]
    start[u] = end[u] = cross_uv[0]
    start[v] = end[v] = cross_uv[1]
    return np.vstack((start, end))


class GLAxesBox:
    """The gridded box + origin rulers + tick labels for one :class:`CameraGLView`."""

    def __init__(self, view: CameraGLView) -> None:
        self._view = view
        self._walls = [
            GLLinePlotItem(mode="lines", glOptions="translucent", antialias=True)
            for _ in range(3)
        ]
        self._rulers = [
            GLLinePlotItem(mode="lines", glOptions="translucent", antialias=True)
            for _ in range(3)
        ]
        self._names = [
            GLTextItem(
                text=name,
                font=QFont("", _NAME_FONT_PT, QFont.Weight.Bold),
                alignment=_CENTER,
            )
            for name in _AXIS_NAMES
        ]
        # Tick labels as (axis, display-position-along-axis, item); positioning is done
        # per-camera in `relayout`, since in edge mode the labels follow the far wall.
        self._tick_items: list[tuple[int, float, GLTextItem]] = []
        for item in (*self._walls, *self._rulers, *self._names):
            view.addItem(item)

        # Geometry of the current bounds, cached for the per-camera relayout.
        self._lo = np.zeros(3)
        self._hi = np.zeros(3)
        self._ticks: tuple[npt.NDArray[np.float64], ...] = (np.zeros(0),) * 3
        self._empty = True
        # Axes-at-Origin: True = rulers cross at (0,0,0) (.fig default, E1's render);
        # False = rulers at the box edges (E2's checkbox off). Tick text + color cached
        # so a mode toggle can re-run without new data.
        self._origin_axes = True
        self._tick_mv: tuple[npt.NDArray[np.float64], ...] = (np.zeros(0),) * 3
        self._color: RGB = (0.0, 0.0, 0.0)

        view.camera_changed.connect(self.relayout)

    def set_axes_at_origin(self, enabled: bool) -> None:
        """Toggle rulers between crossing at the origin and sitting on the box edges.

        Pure axis chrome — no scene rebuild. A no-op offscreen (the whole box is; its
        owner guards on ``self._axes is not None``)."""
        if enabled == self._origin_axes:
            return
        self._origin_axes = enabled
        if not self._empty:
            self._rebuild_text(self._tick_mv, self._color)
            self.relayout()

    # -- data ------------------------------------------------------------------------

    def set_bounds(
        self,
        data_bounds: npt.NDArray[np.float64],
        scale: npt.NDArray[np.float64],
        color: RGB,
    ) -> None:
        """Re-tick for new data, a new Square-Axes stretch, or a new theme.

        ``data_bounds`` is in **true mV** — tick *text* comes from it — while the box is
        drawn in display space, so every position is multiplied by ``scale``.
        """
        lo_mv, hi_mv = np.asarray(data_bounds, dtype=float)
        # The origin dot is always drawn, so the rulers must reach it even if the
        # loop itself does not.
        lo_mv = np.minimum(lo_mv, 0.0)
        hi_mv = np.maximum(hi_mv, 0.0)

        tick_mv = tuple(tick_values(lo_mv[i], hi_mv[i]) for i in range(3))
        self._ticks = tuple(tick_mv[i] * scale[i] for i in range(3))
        self._lo = lo_mv * scale
        self._hi = hi_mv * scale
        self._empty = bool(np.allclose(self._hi, self._lo))
        self._tick_mv = tick_mv
        self._color = color

        self._rebuild_text(tick_mv, color)
        self._recolor(color)
        self.relayout()

    def _rebuild_text(
        self, tick_mv: tuple[npt.NDArray[np.float64], ...], color: RGB
    ) -> None:
        """Tick labels are per-tick items, so a new tick set (or mode change) means new
        items. Positioning is deferred to :meth:`relayout` (mode/camera dependent)."""
        for _, _, item in self._tick_items:
            self._view.removeItem(item)
        self._tick_items = []
        if self._empty:
            return

        qcolor = QColor.fromRgbF(*color)
        font = QFont("", _TICK_FONT_PT)
        for axis in range(3):
            for value, position in zip(tick_mv[axis], self._ticks[axis], strict=True):
                # In origin mode the 0 label would sit right on the rulers' crossing, so
                # it is dropped; on the box edge it is an ordinary tick and is kept.
                if self._origin_axes and abs(value) < 1e-12:
                    continue
                item = GLTextItem(
                    text=f"{value:g}", color=qcolor, font=font, alignment=_CENTER
                )
                self._view.addItem(item)
                self._tick_items.append((axis, float(position), item))

    def _label_position(
        self,
        axis: int,
        position: float,
        cross: tuple[float, float],
        far: tuple[int, ...],
    ) -> npt.NDArray[np.float64]:
        """Where a tick label sits on its ruler, pushed clear of it.

        Origin mode: nudged negatively along *both* other axes, so it moves diagonally
        off the rulers' crossing (a single-axis nudge would stack the three axes'
        near-origin labels). Edge mode: it sits on the edge ruler, nudged *outward*
        (away from the box, toward the far wall it rides) along the other two axes.
        """
        extent = float(np.max(self._hi - self._lo))
        if self._origin_axes:
            point = np.full(3, -_LABEL_OFFSET * extent)
            point[axis] = position
            return point
        point = np.zeros(3)
        point[axis] = position
        for coord, other in zip(cross, (i for i in range(3) if i != axis), strict=True):
            nudge = _LABEL_OFFSET * extent
            point[other] = coord + (nudge if far[other] else -nudge)
        return point

    def _recolor(self, color: RGB) -> None:
        grid = (*color, _GRID_ALPHA)
        ruler = (*color, _RULER_ALPHA)
        for wall in self._walls:
            wall.setData(color=grid, width=_GRID_WIDTH)
        for item in self._rulers:
            item.setData(color=ruler, width=_RULER_WIDTH)
        qcolor = QColor.fromRgbF(*color)
        for name in self._names:
            name.setData(color=qcolor)

    # -- camera ----------------------------------------------------------------------

    def relayout(self) -> None:
        """Cheap per-camera work: move the three back-walls to the faces now behind.

        Only positions change — no items are created or destroyed — so this is safe to
        run on every frame of a drag.
        """
        if self._empty:
            for wall in self._walls:
                wall.setData(pos=np.zeros((0, 3)))
            return

        center = 0.5 * (self._lo + self._hi)
        # CameraGLView.camera_position, not pyqtgraph's cameraPosition — the latter
        # reports the side opposite the one rendered, putting every wall in front.
        camera = self._view.camera_position()
        far = far_faces((camera.x(), camera.y(), camera.z()), center)
        for axis, wall in enumerate(self._walls):
            at = self._hi[axis] if far[axis] else self._lo[axis]
            wall.setData(
                pos=wall_segments(axis, float(at), self._lo, self._hi, self._ticks)
            )

        # Rulers cross at the origin (origin mode) or ride the far box edge (edge mode);
        # names cap their positive ends, nudged clear of the ruler.
        extent = float(np.max(self._hi - self._lo))
        for axis, (item, name) in enumerate(
            zip(self._rulers, self._names, strict=True)
        ):
            cross = self._cross_uv(axis, far)
            item.setData(pos=ruler_endpoints(axis, self._lo, self._hi, cross))
            tip = np.zeros(3)
            tip[axis] = self._hi[axis] - _NAME_INSET * extent
            for coord, other in zip(
                cross, (i for i in range(3) if i != axis), strict=True
            ):
                nudge = _NAME_OFFSET * extent
                # Origin mode: positive nudge (clears the negatively-nudged ticks). Edge
                # mode: outward, toward the wall the ruler rides.
                sign = 1.0 if self._origin_axes or far[other] else -1.0
                tip[other] = coord + sign * nudge
            name.setData(pos=tip)

        for axis, position, item in self._tick_items:
            item.setData(
                pos=self._label_position(axis, position, self._cross_uv(axis, far), far)
            )

    def _cross_uv(self, axis: int, far: tuple[int, ...]) -> tuple[float, float]:
        """The (u, v) the ``axis`` ruler passes through: the origin, or the far wall."""
        if self._origin_axes:
            return (0.0, 0.0)
        u, v = (i for i in range(3) if i != axis)
        return (
            float(self._hi[u] if far[u] else self._lo[u]),
            float(self._hi[v] if far[v] else self._lo[v]),
        )

    def clear(self) -> None:
        """Blank the box (no data)."""
        self.set_bounds(np.zeros((2, 3)), np.ones(3), (0.0, 0.0, 0.0))


__all__ = [
    "GLAxesBox",
    "far_faces",
    "ruler_endpoints",
    "tick_values",
    "wall_segments",
]
