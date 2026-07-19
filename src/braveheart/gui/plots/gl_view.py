"""``CameraGLView`` — a ``GLViewWidget`` that says when its camera moved, and aims it.

Two things pyqtgraph does not give us.

**A camera signal.** :class:`~braveheart.gui.plots.gl_axes.GLAxesBox` re-places its
walls and tick labels whenever the view rotates (MATLAB flips which faces of the box it
draws as you orbit), so every entry point that can move the camera — mouse drag, wheel,
the Move-Camera pad, the Views buttons — emits one :attr:`camera_changed`, coalesced
through a short timer so a drag re-lays the box out at most once a frame.

**A working pose setter.** In ``rotationMethod="quaternion"`` — which we need, because
the default Euler camera cannot roll at all, and roll is what the pad's ``↶``/``↷`` and
the L-Sagital preset's ``CameraUpVector [0 -1 0]`` are — pyqtgraph's own
``setCameraPosition(azimuth=…, elevation=…)`` raises ``TypeError`` against PySide6. So
:meth:`CameraGLView.set_pose` builds the rotation itself; see its notes on the two sign
conventions that have to be got right, both of which fail *silently* (as a mirrored or
upside-down loop) rather than loudly.

Imports ``pyqtgraph.opengl``, so this module must only ever be imported *lazily*, from
inside a builder guarded by ``gl_support.gl_available()`` — never at package scope.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

from pyqtgraph.opengl import GLViewWidget
from PySide6.QtCore import QTimer, Signal
from PySide6.QtGui import QMatrix4x4, QQuaternion, QVector3D

if TYPE_CHECKING:
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QWidget

#: Coalescing window for `camera_changed` (~one frame at 60 Hz).
_COALESCE_MS = 16


class CameraGLView(GLViewWidget):  # type: ignore[misc]
    """A 3D view that emits :attr:`camera_changed` whenever the camera pose changes."""

    camera_changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        # Quaternion mode: the Euler camera cannot roll (and clamps elevation to ±90).
        super().__init__(parent, rotationMethod="quaternion")
        self._coalesce = QTimer(self)
        self._coalesce.setSingleShot(True)
        self._coalesce.setInterval(_COALESCE_MS)
        self._coalesce.timeout.connect(self.camera_changed)

    # -- projection ------------------------------------------------------------------

    def projectionMatrix(self, region: Any, viewport: Any) -> QMatrix4x4:  # noqa: N802
        """An **orthographic** projection, not pyqtgraph's default perspective frustum.

        MATLAB's 3D axes default to ``Projection='orthographic'`` (parallel
        projection): no foreshortening, so a plane-aligned view (the Frontal /
        Transverse / L-Sagital presets) renders a perfectly flat 2D grid — which is
        exactly the look the loop is being matched against. pyqtgraph's stock
        ``projectionMatrix`` builds a perspective ``frustum``, giving the box a
        vanishing-point skew that reads wrong at those views.

        The half-extent ``r`` is the perspective camera's view half-width *at the
        scene center* (``distance * tan(fov/2)``), so the loop keeps the same
        on-screen size and wheel-zoom — which scales ``fov``/``distance`` — still
        zooms exactly as before. The ``region``-vs-``viewport`` tiling math is kept
        verbatim so hi-res PNG export (which paints the scene in sub-tiles) stays
        correct.
        """
        x0, y0, w, h = viewport
        dist = self.opts["distance"]
        fov = self.opts["fov"]
        near_clip = dist * 0.001
        far_clip = dist * 1000.0

        r = dist * math.tan(0.5 * math.radians(fov))
        t = r * h / w

        left = r * ((region[0] - x0) * (2.0 / w) - 1)
        right = r * ((region[0] + region[2] - x0) * (2.0 / w) - 1)
        bottom = t * ((region[1] - y0) * (2.0 / h) - 1)
        top = t * ((region[1] + region[3] - y0) * (2.0 / h) - 1)

        tr = QMatrix4x4()
        tr.ortho(left, right, bottom, top, near_clip, far_clip)
        return tr

    # -- every pyqtgraph path that moves the camera ---------------------------------

    def orbit(self, azim: float, elev: float) -> Any:
        result = super().orbit(azim, elev)
        self._camera_moved()
        return result

    def pan(self, dx: float, dy: float, dz: float, relative: str = "global") -> Any:
        result = super().pan(dx, dy, dz, relative)
        self._camera_moved()
        return result

    def setCameraPosition(self, *args: Any, **kwargs: Any) -> Any:  # noqa: N802 (Qt API)
        result = super().setCameraPosition(*args, **kwargs)
        self._camera_moved()
        return result

    def wheelEvent(self, ev: QWheelEvent) -> None:  # noqa: N802 (Qt API)
        super().wheelEvent(ev)
        self._camera_moved()

    def mouseMoveEvent(self, ev: Any) -> None:  # noqa: N802 (Qt API)
        super().mouseMoveEvent(ev)
        self._camera_moved()

    def _camera_moved(self) -> None:
        self._coalesce.start()

    # -- pose ------------------------------------------------------------------------

    def set_pose(self, azimuth: float, elevation: float, roll: float = 0.0) -> None:
        """Aim the camera, in pyqtgraph degrees, with an optional roll.

        Deliberately *not* ``setCameraPosition(azimuth=…, elevation=…)``: in quaternion
        mode pyqtgraph 0.14 builds that pose with ``QQuaternion.fromEulerAngles(vec3)``,
        an overload PySide6 does not bind, so the call simply raises ``TypeError``.

        Building the rotation by hand instead means owning two conventions, neither of
        which announces itself — get either wrong and the loop still renders, just
        mirrored or upside down (both verified against the MATLAB reference views):

        * the rotation's local **+Z is the axis out of the screen**, toward the viewer —
          not the direction the camera looks;
        * and pyqtgraph reads the rotation's **rows**, not its columns, as the screen
          basis — hence the ``conjugated()``.
        """
        out = self._out_vector(azimuth, elevation)

        # The screen basis, in world coordinates. MATLAB keeps world +Z as "up" (its
        # default CameraUpVector), which is what makes the Z ruler run up the screen.
        world_up = QVector3D(0.0, 0.0, 1.0)
        if abs(QVector3D.dotProduct(out, world_up)) > 0.999:
            # Looking straight down a pole, world +Z is useless as "up" — and which
            # way Y then falls is not arbitrary: MATLAB's view(0,-90) (the Frontal
            # preset) views the XY plane from below with **+Y downward**, its view(0,90)
            # from above with +Y up. Following the elevation's sign reproduces both.
            world_up = QVector3D(0.0, math.copysign(1.0, elevation), 0.0)
        right = QVector3D.crossProduct(world_up, out).normalized()
        up = QVector3D.crossProduct(out, right).normalized()
        if roll:
            spin = QQuaternion.fromAxisAndAngle(out, roll)
            right = spin.rotatedVector(right)
            up = spin.rotatedVector(up)

        # ...conjugated, because pyqtgraph's view matrix reads the rotation's *rows* as
        # the screen basis, not its columns. Without it the loop renders mirrored: X and
        # Y land correctly and Z comes out upside down.
        self.setCameraParams(rotation=QQuaternion.fromAxes(right, up, out).conjugated())

    @staticmethod
    def _out_vector(azimuth: float, elevation: float) -> QVector3D:
        """The unit vector from the scene's center toward the camera."""
        a, e = math.radians(azimuth), math.radians(elevation)
        return QVector3D(
            math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)
        )

    def camera_position(self) -> QVector3D:
        """Where the camera actually is — which is *not* what pyqtgraph reports.

        In quaternion mode ``GLViewWidget.cameraPosition()`` negates the view axis, so
        it places the camera on the side of the scene opposite the one being rendered.
        Anything reasoning about which side is being looked at — the axes box picking
        its back-walls — needs the real one, or it draws the walls in front of the loop.
        """
        center = self.opts["center"]
        rotation: QQuaternion = self.opts["rotation"]
        out = rotation.conjugated().rotatedVector(QVector3D(0.0, 0.0, 1.0))
        origin = QVector3D(center.x(), center.y(), center.z())
        position: QVector3D = origin + out * self.opts["distance"]
        return position

    def roll(self, degrees: float) -> None:
        """Spin the camera about its own view axis — the pad's ``↶``/``↷``.

        Pre-multiplied, exactly as pyqtgraph's own ``orbit`` does: the stored rotation
        carries world coordinates *to* screen coordinates, so a spin of the view has to
        compose on the screen side.
        """
        spin = QQuaternion.fromAxisAndAngle(QVector3D(0.0, 0.0, 1.0), degrees)
        self.setCameraParams(rotation=spin * self.opts["rotation"])

    def setCameraParams(self, **kwargs: Any) -> Any:  # noqa: N802 (Qt API)
        result = super().setCameraParams(**kwargs)
        self._camera_moved()
        return result


__all__ = ["CameraGLView"]
