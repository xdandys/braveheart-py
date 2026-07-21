"""``VcgLoopView`` — the Section-6.1 3D VCG loop (= ``plot_vcg_gui.m``, ``plot_loops``).

The rendering half of E1; all the geometry lives in
:mod:`~braveheart.gui.plots.vcg_scene`, and this only pushes a :class:`LoopScene` into
pyqtgraph. That split is what makes the loop testable: OpenGL cannot initialize under
the
``offscreen`` Qt platform the test suite runs on, so when
:func:`~braveheart.gui.plots.gl_support.gl_available` says no, the view swaps its 3D
canvas for a :class:`~braveheart.gui.plots.gl_support.GLPlaceholder` — but still builds
its scene, so the geometry stays under test.

Hence a plain ``QWidget`` *containing* a GL view, rather than a ``GLViewWidget``
subclass: the widget has to exist either way. ``pyqtgraph.opengl`` is imported inside
:meth:`_build_gl`, never at module scope — ``InfoStack`` builds this page eagerly at
startup, and a top-level GL import would reach every test process.

Camera, deviating from MATLAB (``PORTING-GUI.md`` §4.1): MATLAB re-applies
``view(23,-45)`` on *every* redraw, so ticking a checkbox throws away whatever rotation
you had. Here the camera is preserved across redraws and reset only on new data or on
**Refresh** — which makes Refresh double as "reset view".
"""

from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QVBoxLayout, QWidget

from braveheart.gui.plots.chart_menu import ChartMenuMixin
from braveheart.gui.plots.gl_support import GLPlaceholder, gl_available
from braveheart.gui.plots.vcg_scene import (
    DEFAULT_VIEW,
    DotCloud,
    LoopScene,
    LoopView,
    Marker,
    OverlayOptions,
    PlaneMesh,
    Polyline,
    SpeedOverlay,
    Vector,
    build_full_vcg_scene,
    build_loop_scene,
    dashed_segments,
)
from braveheart.gui.theme import palette_for

if TYPE_CHECKING:
    from PySide6.QtGui import QImage

    from braveheart.gui.controller import Controller
    from braveheart.gui.plots.face_inset import FaceInset
    from braveheart.gui.theme import Palette

#: Shown in place of the 3D canvas when OpenGL is unavailable.
_NO_GL_MESSAGE = "3D view unavailable — OpenGL could not be initialized."

#: Slack around the fitted bounding sphere. The sphere is the box's *diagonal*, so it
#: already fits the box at any rotation; the names now live inside the box, so only a
#: hair of slack is needed and the loop can sit larger in the viewport.
_CAMERA_MARGIN = 0.8
#: The face dot's size as a fraction of the edge dot behind it — this makes the rim.
_MARKER_FACE_FRACTION = 0.65
#: Dash length of the dotted (area) vectors, as a fraction of the box extent. GL has no
#: native dash, so they are drawn as short on/off spans (`vcg_scene.dashed_segments`).
_VECTOR_DASH_FRACTION = 0.02
#: Inset (px) of the floating legend from the panel's top-right corner.
_OVERLAY_MARGIN = 6
#: Best-fit-plane face/edge opacity (MATLAB ``alpha(0.1)`` for the face; the grid a
#: touch firmer so the mesh reads).
_PLANE_ALPHA = 0.16
_PLANE_EDGE_ALPHA = 0.35


@lru_cache(maxsize=1)
def _overlay_gl_options() -> dict[Any, Any]:
    """``translucent``, but with the depth test off — for co-located items on top.

    Cached because the dict is keyed by OpenGL enums, which are only importable once GL
    is around.
    """
    from OpenGL.GL import GL_DEPTH_TEST
    from pyqtgraph.opengl.GLGraphicsItem import GLOptions

    options = dict(GLOptions["translucent"])
    options[GL_DEPTH_TEST] = False
    return options


class VcgLoopView(ChartMenuMixin, QWidget):
    """The median VCG loop in 3D, with the chart-interaction contract on right-click."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller
        self._scene: LoopScene | None = None
        self._square_axes = True
        # Overlay toggles — defaults match braveheart_gui.fig (_VIS_OPTIONS_CHECKED):
        # page re-asserts them once at construction, so these are only the fallback.
        self._propagation = False
        self._speed = False
        self._vectors = True
        self._legend = True
        self._axes_at_origin = True
        self._view: LoopView = DEFAULT_VIEW
        self._had_data = False
        # Show-body orientation inset (H4b) — the little face avatar, off by default
        # (MATLAB `face_flag = 0`). Built only on the GL path; None on the fallback.
        self._show_body = False
        self._face: FaceInset | None = None
        self._gl: Any | None = None
        self._axes: Any | None = None
        self._legend_overlay: Any | None = None
        self._colorbar_overlay: Any | None = None
        self._scene_items: list[
            Any
        ] = []  # only these get cleared; the box owns its own
        self._popped: QWidget | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._build_canvas())

        # Same contract as MplCanvas: new data repaints, a theme toggle recolors.
        controller.state_changed.connect(self.refresh)
        controller.theme_changed.connect(self.retheme)
        self.refresh()

    def _build_canvas(self) -> QWidget:
        if gl_available():
            try:
                return self._build_gl()
            except Exception:  # noqa: BLE001
                # MATLAB wraps its whole plot in try/catch — a broken driver must not
                # take the app down with it, it just costs you the picture.
                self._gl = self._axes = None
        return GLPlaceholder(self.controller, _NO_GL_MESSAGE)

    def _build_gl(self) -> QWidget:
        from braveheart.gui.plots.face_inset import FaceInset  # lazy: needs OpenGL
        from braveheart.gui.plots.gl_axes import GLAxesBox
        from braveheart.gui.plots.gl_view import CameraGLView
        from braveheart.gui.plots.vcg_overlays import ColorbarOverlay, LegendOverlay

        self._gl = CameraGLView()
        self._axes = GLAxesBox(self._gl)
        # The legend + Speed colorbar float over the GL framebuffer as children of the
        # view (a sibling would hide behind the native GL surface). The filter keeps
        # them pinned to the corners as the view resizes.
        self._legend_overlay = LegendOverlay(self._gl)
        self._colorbar_overlay = ColorbarOverlay(self._gl)
        self._legend_overlay.hide()
        self._colorbar_overlay.hide()
        # The Show-body orientation inset (H4b) — another corner child, camera-slaved.
        self._face = FaceInset(self._gl)
        self._face.set_background(self.plot_palette.fig_bg)
        self._face.set_visible(self._show_body)
        self._gl.installEventFilter(self)
        return self._gl

    def eventFilter(self, obj: Any, event: Any) -> bool:  # noqa: N802 (Qt override)
        from PySide6.QtCore import QEvent

        if obj is self._gl and event.type() in (
            QEvent.Type.Resize,
            QEvent.Type.Show,
        ):
            self._position_overlays()
        return super().eventFilter(obj, event)

    # -- state ------------------------------------------------------------------------

    @property
    def scene(self) -> LoopScene | None:
        """The scene currently drawn — the geometry the tests assert on."""
        return self._scene

    @property
    def plot_palette(self) -> Palette:
        """Plot-signifier colors for the active theme (as on ``MplCanvas``)."""
        return palette_for(self.controller.state.theme)

    def _build_scene(self) -> LoopScene | None:
        state = self.controller.state
        return build_loop_scene(
            state.median_vcg,
            state.medianbeat,
            state.aps,
            self.plot_palette,
            square_axes=self._square_axes,
            geh=state.geh,
            options=OverlayOptions(
                propagation=self._propagation,
                speed=self._speed,
                vectors=self._vectors,
            ),
        )

    def refresh(self) -> None:
        """Rebuild from ``controller.state``; blank until Calculate has run."""
        self._scene = self._build_scene()
        # Only *new* data re-frames the camera; a checkbox or a theme toggle must not.
        fresh = self._scene is not None and not self._had_data
        self._had_data = self._scene is not None
        self._draw()
        if fresh:
            self.reset_view()

    def retheme(self) -> None:
        """Recolor for the active theme, keeping the camera where the user left it."""
        self._scene = self._build_scene()
        self._draw()

    def set_square_axes(self, enabled: bool) -> None:
        """MATLAB's ``daspect([1 1 1])`` vs ``daspect('auto')`` (see ``vcg_scene``)."""
        self._square_axes = enabled
        self.refresh()

    # -- rendering --------------------------------------------------------------------

    def _draw(self) -> None:
        if self._gl is None or self._axes is None:
            return
        for item in self._scene_items:
            self._gl.removeItem(item)
        self._scene_items = []

        scene = self._scene
        if scene is None:
            self._gl.setBackgroundColor(QColor.fromRgbF(*self.plot_palette.fig_bg))
            if self._face is not None:
                self._face.set_background(self.plot_palette.fig_bg)
            self._axes.clear()
            self._update_overlays(None)
            return

        self._gl.setBackgroundColor(QColor.fromRgbF(*scene.bg))
        if self._face is not None:
            self._face.set_background(scene.bg)
        # Surfaces first so the translucent plane sits behind the loops that pierce it.
        for surface in scene.surfaces:
            self._add_surface(surface)
        for line in scene.polylines:
            self._add_polyline(line)
        for marker in scene.markers:
            self._add_marker(marker)
        for cloud in scene.dots:
            self._add_dot_cloud(cloud)
        for vector in scene.vectors:
            self._add_vector(vector, scene)
        if scene.speed is not None:
            self._add_speed(scene.speed)
        self._axes.set_bounds(scene.data_bounds, scene.scale, scene.axis_color)
        self._axes.set_axes_at_origin(self._axes_at_origin)
        self._update_overlays(scene)

    def _add(self, item: Any) -> None:
        assert self._gl is not None
        self._gl.addItem(item)
        self._scene_items.append(item)

    def _add_polyline(self, line: Polyline) -> None:
        from pyqtgraph.opengl import GLLinePlotItem, GLScatterPlotItem

        from braveheart.gui.plots.gl_scatter import RingScatterPlotItem

        points = np.ascontiguousarray(line.points, dtype=np.float32)
        color = (*line.color, 1.0)
        # MATLAB draws each loop twice: a scatter of its samples plus a connecting line.
        # `translucent`, not pyqtgraph's default `additive` — additive blending would
        # wash the loop out to nothing against the light theme's white background.
        self._add(
            GLLinePlotItem(
                pos=points,
                color=color,
                width=line.width,
                antialias=True,
                glOptions="translucent",
            )
        )
        # The median loops draw open rings (MATLAB's `MarkerFaceColor 'none'`) in the
        # line's own colour so the line shows through their centers; the Full VCG figure
        # instead draws filled dots (`scatter3 'filled'`) in a different colour (blue,
        # under an orange line). One `Polyline` covers both (marker_color/filled).
        marker_color = (*(line.marker_color or line.color), 1.0)
        item_cls = GLScatterPlotItem if line.marker_filled else RingScatterPlotItem
        self._add(
            item_cls(
                pos=points,
                color=marker_color,
                size=line.marker_size,
                pxMode=True,
                glOptions="translucent",
            )
        )

    def _add_marker(self, marker: Marker) -> None:
        from pyqtgraph.opengl import GLScatterPlotItem

        point = np.ascontiguousarray(marker.point.reshape(1, 3), dtype=np.float32)
        # GLScatterPlotItem has no edge color, so MATLAB's face+edge dots become two
        # stacked dots: the bigger edge-colored one behind, the face-colored one on top.
        # The face has to skip the depth test: the two sit at the *same* depth, so the
        # default GL_LESS rejects the second and leaves a plain edge-colored dot.
        for color, size, options in (
            (marker.edge, marker.size, "translucent"),
            (marker.face, marker.size * _MARKER_FACE_FRACTION, _overlay_gl_options()),
        ):
            self._add(
                GLScatterPlotItem(
                    pos=point,
                    color=(*color, 1.0),
                    size=size,
                    pxMode=True,
                    glOptions=options,
                )
            )

    def _add_dot_cloud(self, cloud: DotCloud) -> None:
        """A Propagation start-dot cloud: *filled* discs with an edge (two stacked
        scatters, like :meth:`_add_marker` but over the whole point array)."""
        from pyqtgraph.opengl import GLScatterPlotItem

        points = np.ascontiguousarray(cloud.points, dtype=np.float32)
        for color, size, options in (
            (cloud.edge, cloud.size, "translucent"),
            (cloud.face, cloud.size * _MARKER_FACE_FRACTION, _overlay_gl_options()),
        ):
            self._add(
                GLScatterPlotItem(
                    pos=points,
                    color=(*color, 1.0),
                    size=size,
                    pxMode=True,
                    glOptions=options,
                )
            )

    def _add_surface(self, mesh: PlaneMesh) -> None:
        """The translucent, gridded best-fit plane (MATLAB ``surf(..., alpha 0.1)``).

        One :class:`GLMeshItem`: a translucent green interior with the depth test off
        (so the piercing loops always show through), plus grid lines (``drawEdges``) —
        unless ``mesh.draw_edges`` is off, as for the animation's flat projection walls.
        """
        from pyqtgraph.opengl import GLMeshItem

        self._add(
            GLMeshItem(
                vertexes=np.ascontiguousarray(mesh.verts, dtype=np.float32),
                faces=np.ascontiguousarray(mesh.faces, dtype=np.uint32),
                color=(*mesh.color, _PLANE_ALPHA),
                edgeColor=(*mesh.edge, _PLANE_EDGE_ALPHA),
                drawEdges=mesh.draw_edges,
                drawFaces=True,
                smooth=False,
                computeNormals=False,
                glOptions=_overlay_gl_options(),
            )
        )

    def _add_vector(self, vector: Vector, scene: LoopScene) -> None:
        """One peak/area/basis vector, ``tail`` (origin unless set) -> ``tip``."""
        from pyqtgraph.opengl import GLLinePlotItem

        origin = np.zeros(3) if vector.tail is None else vector.tail
        if vector.dotted:
            extent = float(
                np.max((scene.data_bounds[1] - scene.data_bounds[0]) * scene.scale)
            )
            dash = max(extent * _VECTOR_DASH_FRACTION, 1e-6)
            pos = dashed_segments(origin, vector.tip, dash)
            mode = "lines"
        else:
            pos = np.vstack((origin, vector.tip))
            mode = "line_strip"
        self._add(
            GLLinePlotItem(
                pos=np.ascontiguousarray(pos, dtype=np.float32),
                color=(*vector.color, 1.0),
                width=vector.width,
                antialias=True,
                mode=mode,
                glOptions="translucent",
            )
        )

    def _add_speed(self, speed: SpeedOverlay) -> None:
        """The jet-colored speed loop: one line item, per-vertex color, hard segs."""
        from pyqtgraph.opengl import GLLinePlotItem

        self._add(
            GLLinePlotItem(
                pos=np.ascontiguousarray(speed.points, dtype=np.float32),
                color=np.ascontiguousarray(speed.colors, dtype=np.float32),
                width=speed.width,
                antialias=True,
                mode="lines",
                glOptions="translucent",
            )
        )

    # -- overlay toggles --------------------------------------------------------------

    def set_propagation(self, enabled: bool) -> None:
        """The Propagation checkbox — start-dot clouds (rebuilds the scene)."""
        self._propagation = enabled
        self.refresh()

    def set_speed(self, enabled: bool) -> None:
        """The Speed checkbox — jet-colored loop + colorbar (rebuilds the scene)."""
        self._speed = enabled
        self.refresh()

    def set_vectors(self, enabled: bool) -> None:
        """The Vectors checkbox — peak/area vectors (rebuilds the scene)."""
        self._vectors = enabled
        self.refresh()

    def set_axes_at_origin(self, enabled: bool) -> None:
        """The Axes-at-Origin checkbox — pure axis chrome, no scene rebuild."""
        self._axes_at_origin = enabled
        if self._axes is not None:
            self._axes.set_axes_at_origin(enabled)

    def set_legend(self, enabled: bool) -> None:
        """The Legend checkbox — display-only, no scene rebuild."""
        self._legend = enabled
        self._update_overlays(self._scene)

    def set_show_body(self, enabled: bool) -> None:
        """The Show-body toggle (H4b) — the orientation-avatar inset.

        Pure chrome: no scene rebuild, and a no-op on the GL-fallback path (``_face`` is
        None offscreen), mirroring MATLAB ``toggle_face_figure``.
        """
        self._show_body = enabled
        if self._face is not None:
            self._face.set_visible(enabled)

    # -- the legend + colorbar overlays -----------------------------------------------

    def _update_overlays(self, scene: LoopScene | None) -> None:
        if (
            self._gl is None
            or self._legend_overlay is None
            or self._colorbar_overlay is None
        ):
            return
        palette = self.plot_palette
        show_legend = self._legend and scene is not None and bool(scene.legend)
        if show_legend:
            assert scene is not None
            self._legend_overlay.set_entries(scene.legend, palette)
        self._legend_overlay.setVisible(show_legend)

        show_bar = scene is not None and scene.speed is not None
        if show_bar:
            assert scene is not None and scene.speed is not None
            self._colorbar_overlay.set_data(scene.speed.smax, palette)
        self._colorbar_overlay.setVisible(show_bar)
        self._position_overlays()

    def _position_overlays(self) -> None:
        if (
            self._gl is None
            or self._legend_overlay is None
            or self._colorbar_overlay is None
        ):
            return
        width, height = self._gl.width(), self._gl.height()
        right = width - _OVERLAY_MARGIN
        if self._colorbar_overlay.isVisible():
            bar_w = self._colorbar_overlay.width()
            self._colorbar_overlay.setGeometry(width - bar_w, 0, bar_w, height)
            right = width - bar_w - _OVERLAY_MARGIN
        if self._legend_overlay.isVisible():
            legend_w = self._legend_overlay.width()
            self._legend_overlay.move(
                max(right - legend_w, _OVERLAY_MARGIN), _OVERLAY_MARGIN
            )
            self._legend_overlay.raise_()
        # The Show-body inset rides the opposite (top-left) corner; keep it pinned + on
        # top as the view resizes, like the legend/colorbar overlays beside it.
        if self._face is not None:
            self._face.reposition()
            self._face.raise_()

    # -- camera -----------------------------------------------------------------------

    def apply_view(self, view: LoopView) -> None:
        """Point the camera at a preset pose (the three Views buttons)."""
        self._view = view
        if self._gl is not None:
            self._gl.set_pose(view.azimuth, view.elevation, view.roll)

    def reset_view(self) -> None:
        """Back to MATLAB's ``view(23,-45)``, framing the whole loop."""
        if self._gl is not None:
            self._gl.setCameraParams(center=self._center(), distance=self._distance())
        self.apply_view(DEFAULT_VIEW)

    def orbit(self, azimuth: float, elevation: float) -> None:
        """Swing the camera around the loop (the Move-Camera pad)."""
        if self._gl is not None:
            self._gl.orbit(azimuth, elevation)

    def roll(self, degrees: float) -> None:
        """Spin the camera about the view axis (the pad's ``↶``/``↷``)."""
        if self._gl is not None:
            self._gl.roll(degrees)

    def _frame_bounds(self) -> tuple[np.ndarray, np.ndarray] | None:
        """The ``(lo, hi)`` the camera frames on, in display space.

        Normally ``data_bounds`` clamped to include the origin — the loop view always
        draws an origin dot at ``(0,0,0)``, so it must stay in view. When a scene sets
        ``focus_bounds`` (E4: the main loop + plane + basis, minus the big secondary
        loop) the camera frames exactly that subset, with **no** origin clamp — the
        morphology figure has no origin dot to keep on screen.
        """
        if self._scene is None:
            return None
        if self._scene.focus_bounds is not None:
            lo, hi = self._scene.focus_bounds * self._scene.scale
            return lo, hi
        lo, hi = self._scene.data_bounds * self._scene.scale
        return np.minimum(lo, 0.0), np.maximum(hi, 0.0)

    def _center(self) -> Any:
        from pyqtgraph import Vector

        bounds = self._frame_bounds()
        if bounds is None:
            return Vector(0.0, 0.0, 0.0)
        lo, hi = bounds
        return Vector(*(0.5 * (lo + hi)))

    def _fit_distance(self, radius: float) -> float:
        """How far back the camera must sit for a ``radius`` sphere to fit the widget.

        pyqtgraph's ``fov`` is the *horizontal* field of view, deriving the vertical one
        from the aspect ratio — so on this page, far wider than tall, height is the
        binding constraint. Fitting the narrower of the two keeps the loop (and the axis
        labels around it) inside the panel.
        """
        assert self._gl is not None
        width = max(self._gl.width(), 1)
        height = max(self._gl.height(), 1)
        half_fov = math.radians(self._gl.opts["fov"]) / 2.0
        tan_horizontal = math.tan(half_fov)
        tan_vertical = tan_horizontal * height / width
        tightest = max(min(tan_horizontal, tan_vertical), 1e-6)
        return float(_CAMERA_MARGIN * radius / tightest)

    def _distance(self) -> float:
        bounds = self._frame_bounds()
        if bounds is None or self._gl is None:
            return 1.0
        lo, hi = bounds
        radius = float(np.linalg.norm(hi - lo)) / 2.0
        return self._fit_distance(max(radius, 1e-6))

    # -- the chart-interaction contract -----------------------------------------------

    def export_name(self) -> str:
        filename = self.controller.state.filename
        stem = Path(filename).stem if filename else "vcg"
        return f"{stem}_vcg_loop"

    def export_image(self) -> QImage | None:
        """Grab the on-screen framebuffer 1:1 — exactly what the view shows.

        A WYSIWYG capture, not an oversample: ``grabFramebuffer`` reads back the
        widget's own render, so the loop, rings, axes box and the ``QPainter``-drawn
        labels all come through at the size they appear (× the display's device-pixel
        ratio). This sidesteps ``renderToArray`` entirely, which cannot render
        :class:`GLTextItem` — that item paints through a ``QPainter`` that leaves the GL
        context not-current, so every GL item drawn after it is silently dropped. For a
        higher-resolution PNG, pop the view out (right-click → Pop Out) and enlarge the
        window before saving.

        The legend and Speed colorbar are child ``QWidget``s Qt composites over the GL
        surface on screen, but ``grabFramebuffer`` reads only the GL framebuffer — so
        they are painted back in here, at their on-screen positions, to match WYSIWYG.
        """
        if self._gl is None:
            return None
        image: QImage = self._gl.grabFramebuffer()
        if image.isNull():
            return None
        self._paint_overlays_onto(image)
        return image

    def _paint_overlays_onto(self, image: QImage) -> None:
        """Composite the visible legend/colorbar onto the grabbed framebuffer.

        Both sides carry device-pixel ratios (the framebuffer's from the GL widget, each
        overlay's from ``grab()``), so once ``image`` is tagged with the widget DPR the
        painter works in logical coordinates: draw each overlay at its widget position
        and Qt scales both to physical pixels — no manual ``* dpr`` arithmetic.
        """
        assert self._gl is not None
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QPainter

        image.setDevicePixelRatio(self._gl.devicePixelRatioF())
        painter = QPainter(image)
        for overlay in (self._legend_overlay, self._colorbar_overlay):
            if overlay is None or not overlay.isVisible():
                continue
            painter.drawPixmap(QPointF(overlay.x(), overlay.y()), overlay.grab())
        painter.end()

    def pop_out(self) -> None:
        """Reopen the loop in its own resizable window (same menu, bigger canvas).

        The popped copy inherits the live view's overlay toggles and camera pose, so
        Pop Out reproduces exactly what is on screen rather than resetting to defaults.
        """
        window = _LoopWindow(self.controller, "VCG Loop", source=self)
        window.show()
        self._popped = window  # keep it alive

    def adopt_state(self, source: VcgLoopView) -> None:
        """Copy ``source``'s overlay toggles and camera pose onto this view.

        Used by Pop Out: the flags are set *before* the rebuild so the scene is built
        with them, and the camera is copied *after* — a redraw on already-present data
        does not re-frame the camera (only fresh data does), so the copied pose sticks.
        """
        self._propagation = source._propagation
        self._speed = source._speed
        self._vectors = source._vectors
        self._legend = source._legend
        self._axes_at_origin = source._axes_at_origin
        self._square_axes = source._square_axes
        self._view = source._view
        self.set_show_body(source._show_body)
        self.refresh()
        if self._gl is not None and source._gl is not None:
            self._gl.setCameraParams(
                **{
                    k: source._gl.opts[k]
                    for k in ("center", "distance", "fov", "rotation")
                }
            )


class FullVcgWindow(QWidget):
    """The *Full VCG* button's figure (= ``full_vcg_button_Callback``, "Raw VCG Data").

    The whole filtered rhythm VCG in 3D — every sample, no beat removal, no QRS/T split.
    """

    def __init__(self, controller: Controller) -> None:
        super().__init__(None, Qt.WindowType.Window)
        self.setWindowTitle("Raw VCG Data")
        self.resize(900, 900)  # MATLAB's center_gui_figure(900, 900)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.loop_view = _FullVcgView(controller)
        layout.addWidget(self.loop_view)


class _FullVcgView(VcgLoopView):
    """A :class:`VcgLoopView` fed the rhythm VCG instead of the median loop."""

    def _build_scene(self) -> LoopScene | None:
        return build_full_vcg_scene(
            self.controller.state.vcg,
            self.plot_palette,
            square_axes=self._square_axes,
        )

    def export_name(self) -> str:
        return super().export_name().replace("_vcg_loop", "_full_vcg")


class _LoopWindow(QWidget):
    """A popped-out copy of the median loop, seeded from the live view's state."""

    def __init__(
        self, controller: Controller, title: str, source: VcgLoopView | None = None
    ) -> None:
        super().__init__(None, Qt.WindowType.Window)
        self.setWindowTitle(title)
        self.resize(900, 900)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        # A popped view must be the same class as its source (a VcgMorphView reopens as
        # a VcgMorphView), so its overridden scene builder and toggles carry over.
        view_cls = type(source) if source is not None else VcgLoopView
        self.loop_view = view_cls(controller)
        layout.addWidget(self.loop_view)
        if source is not None:
            self.loop_view.adopt_state(source)


__all__ = ["FullVcgWindow", "VcgLoopView"]
