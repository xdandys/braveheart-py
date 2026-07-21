"""``FaceInset`` — the little 3D orientation avatar (``face_figure.m``).

A blue-sphere head with two black eyes, a blue nose, a white filled-semicircle mouth and
a red cylinder, in a small GL view pinned to the top-left corner of the 3D VCG loop and
**slaved to the loop's camera** so it shows which way the loop is being viewed. It is
MATLAB's ``face_figure``/``toggle_face_figure`` on the main GUI (the *Show body* toggle,
``face_flag``, default off) and the inline inset ``plot_animated_VCG.m`` draws in the
Animated-VCG window (always on).

Pure decorative chrome (``PORTING-GUI.md`` §3 view-layer, no signal transform) — so the
geometry is built straight from ``pyqtgraph`` mesh primitives and tested lightly
(existence + toggle state, not pixels). GL-only: the whole thing lives behind
:func:`~braveheart.gui.plots.gl_support.gl_available`, so under the ``offscreen`` test
platform it simply never gets built.

**Camera slaving (deviation, PORTING-GUI.md §4).** MATLAB links loop and face axes with
``linkprop(...,{'CameraPosition','CameraTarget','CameraUpVector'})``
(``braveheart_gui.m:117``). The port copies only the **rotation** quaternion — the inset
stays centred on the origin at a fixed distance framing ``[-1.2, 1.2]³`` — which is
cleaner and gives exactly "rotate the loop → rotate the avatar". The same rotation is
slaved in both the loop and the animation window (no ``YDir``/``ZDir`` reverse), keeping
them consistent with each other and with the main VCG page, matching H4's orientation
choice. The inset's background is opaque (it tracks the loop's), not MATLAB's clear axes
— this avoids translucent-GL compositing and reads as a small panel in the corner.

Imports ``pyqtgraph.opengl``, so — like every module under ``plots/`` — it must only be
imported lazily, from inside a builder guarded by ``gl_available()``.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

if TYPE_CHECKING:
    from pyqtgraph.opengl import GLMeshItem

    from braveheart.gui.plots.gl_view import CameraGLView
    from braveheart.gui.theme import RGB

# -- geometry constants (MATLAB face_figure.m / plot_animated_VCG.m) ------------------
#: Axis half-extent the avatar is framed in (MATLAB ``xlim([-1.2 1.2])``).
FACE_LIM = 1.2
#: MATLAB's default "blue" head colour ([0 0.4470 0.7410]) and its 0.7 face alpha.
_HEAD_COLOR: RGB = (0.0, 0.4470, 0.7410)
_HEAD_ALPHA = 0.7
_EYE_COLOR: RGB = (0.0, 0.0, 0.0)
_NOSE_COLOR: RGB = (0.0, 0.0, 1.0)
_MOUTH_COLOR: RGB = (1.0, 1.0, 1.0)
_RED: RGB = (1.0, 0.0, 0.0)
#: Mesh tessellation — plenty smooth for a ~110px avatar, cheap to build.
_SPHERE_ROWS = _SPHERE_COLS = 20
_CYL_COLS = 20

# -- on-screen placement --------------------------------------------------------------
#: Inset side length (px) and its inset from the loop's top-left corner.
_INSET_SIZE = 110
_INSET_MARGIN = 6
#: Framing slack around ``FACE_LIM`` so the avatar is not clipped at the panel edge.
_FRAME_MARGIN = 1.18


def build_face_items() -> list[GLMeshItem]:
    """The seven meshes of the avatar, placed as in ``face_figure.m``.

    head, left eye, right eye, nose, mouth, red cylinder, cylinder cap — in draw order.
    Item construction is lazy (no GL context needed until paint), so this is safe to
    call for a geometry-count test even under the ``offscreen`` platform.
    """
    from pyqtgraph.opengl import GLMeshItem, MeshData

    def sphere(radius: float, color: RGB, alpha: float = 1.0) -> GLMeshItem:
        mesh = MeshData.sphere(rows=_SPHERE_ROWS, cols=_SPHERE_COLS, radius=radius)
        opts = "translucent" if alpha < 1.0 else "opaque"
        return GLMeshItem(
            meshdata=mesh,
            color=(*color, alpha),
            smooth=True,
            shader="shaded",
            glOptions=opts,
        )

    # Head — unit sphere, translucent blue with MATLAB's gouraud-lit look.
    head = sphere(1.0, _HEAD_COLOR, _HEAD_ALPHA)

    # Eyes — sphere*.2 at (±0.3, -0.7, -0.7); nose — sphere*.15 at (0, -0.3, -1).
    eye_l = sphere(0.2, _EYE_COLOR)
    eye_l.translate(-0.3, -0.7, -0.7)
    eye_r = sphere(0.2, _EYE_COLOR)
    eye_r.translate(0.3, -0.7, -0.7)
    nose = sphere(0.15, _NOSE_COLOR)
    nose.translate(0.0, -0.3, -1.0)

    # Mouth — filled semicircle r=0.5, theta 0..pi, in the XY plane at z=-1.
    mouth = GLMeshItem(
        meshdata=_semicircle_mesh(0.5, -1.0),
        color=(*_MOUTH_COLOR, 1.0),
        smooth=False,
        drawEdges=False,
        glOptions="opaque",
    )

    # Red cylinder — MATLAB maps unit cylinder to (x*.3, z*.3+.9, y*.3): radius 0.3 on
    # +Y from y=0.9 to y=1.2. Build it along +Z, rotate +Z->+Y, then lift to y=0.9.
    cyl_mesh = MeshData.cylinder(rows=1, cols=_CYL_COLS, radius=[0.3, 0.3], length=0.3)
    cylinder = GLMeshItem(
        meshdata=cyl_mesh, color=(*_RED, 1.0), smooth=True, shader="shaded"
    )
    cylinder.rotate(-90.0, 1.0, 0.0, 0.0)
    cylinder.translate(0.0, 0.9, 0.0)

    # Cap disc closing the cylinder's far end (MATLAB's ``fill3`` cap at y=1.15).
    cap = GLMeshItem(
        meshdata=_disc_mesh(0.3, axis=1, at=1.2),
        color=(*_RED, 1.0),
        smooth=False,
        drawEdges=False,
        glOptions="opaque",
    )

    return [head, eye_l, eye_r, nose, mouth, cylinder, cap]


def _semicircle_mesh(radius: float, z: float) -> Any:
    """A filled half-disk (theta 0..pi) in the XY plane at ``z`` (a triangle fan)."""
    from pyqtgraph.opengl import MeshData

    theta = np.arange(0.0, math.pi + 1e-9, 0.1)
    arc = np.column_stack(
        (radius * np.cos(theta), radius * np.sin(theta), np.full(theta.size, z))
    )
    verts = np.vstack(((0.0, 0.0, z), arc))  # centre first, then the arc
    faces = np.array([(0, i, i + 1) for i in range(1, len(arc))], dtype=np.int64)
    return MeshData(vertexes=verts, faces=faces)


def _disc_mesh(radius: float, *, axis: int, at: float) -> Any:
    """A filled disc perpendicular to ``axis`` at coordinate ``at`` (a triangle fan)."""
    from pyqtgraph.opengl import MeshData

    theta = np.linspace(0.0, 2.0 * math.pi, _CYL_COLS + 1)
    u, v = (i for i in range(3) if i != axis)
    rim = np.zeros((theta.size, 3))
    rim[:, axis] = at
    rim[:, u] = radius * np.cos(theta)
    rim[:, v] = radius * np.sin(theta)
    centre = np.zeros(3)
    centre[axis] = at
    verts = np.vstack((centre, rim))
    faces = np.array([(0, i, i + 1) for i in range(1, len(rim))], dtype=np.int64)
    return MeshData(vertexes=verts, faces=faces)


class FaceInset:
    """A camera-slaved orientation avatar over a host :class:`CameraGLView`.

    Owns a small child GL view pinned to the host's top-left corner; its rotation tracks
    the host's on every ``camera_changed``. Built only on the GL path — the host builds
    it in a ``gl_available()``-guarded method, so nothing here runs offscreen.
    """

    def __init__(self, host: CameraGLView) -> None:
        from pyqtgraph import Vector

        from braveheart.gui.plots.gl_view import CameraGLView

        self._host = host
        view = CameraGLView(host)
        view.setFixedSize(_INSET_SIZE, _INSET_SIZE)
        # Drags over the corner should still rotate the loop underneath, not the avatar
        # (which is a passive indicator) — let mouse events fall through to the host.
        view.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        for item in build_face_items():
            view.addItem(item)
        fov = float(view.opts["fov"])
        distance = _FRAME_MARGIN * FACE_LIM / math.tan(math.radians(fov) / 2.0)
        view.setCameraParams(center=Vector(0.0, 0.0, 0.0), distance=distance)
        view.hide()
        self._view = view
        host.camera_changed.connect(self.sync_pose)
        self.sync_pose()

    def sync_pose(self) -> None:
        """Copy the host camera's rotation onto the inset (orientation only)."""
        self._view.setCameraParams(rotation=self._host.opts["rotation"])

    def set_visible(self, visible: bool) -> None:
        """Show/hide the avatar (the *Show body* toggle / always-on for animation)."""
        self._view.setVisible(visible)
        if visible:
            self.reposition()
            self.sync_pose()
            self._view.raise_()

    def reposition(self) -> None:
        """Pin to the host's top-left corner (like the E1 legend/colorbar overlays)."""
        self._view.move(_INSET_MARGIN, _INSET_MARGIN)

    def raise_(self) -> None:
        """Keep the inset above the GL surface after a re-layout."""
        if self._view.isVisible():
            self._view.raise_()

    def set_background(self, color: RGB) -> None:
        """Match the loop's background so the corner panel blends in."""
        self._view.setBackgroundColor(QColor.fromRgbF(*color))


__all__ = ["FACE_LIM", "FaceInset", "build_face_items"]
