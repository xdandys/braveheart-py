"""The Animated VCG window (Section 6.1's **Animate** button, ``plot_animated_VCG.m``).

A standalone window (MATLAB opens a separate figure) that walks a red dot around the
median VCG loop, sample 1→N. It is a hybrid: the 3D loop on the **left** is GL
(:class:`AnimatedVcgView`, a :class:`~braveheart.gui.plots.vcg_loop_gl.VcgLoopView`
subclass) — three translucent projection walls, the loop's gray shadow on each wall,
moving shadow dots and dashed drop-lines; the six 2D side panels on the **right** are
matplotlib (:class:`AnimatedProjections`) — the XY/XZ/YZ projections + the X/Y/Z traces,
each with its own moving dot. A :class:`QTimer` drives both in lock-step.

All geometry lives in the Qt-free ``vcg_scene`` (``build_animation_scene`` /
``animation_frame``) so it is headlessly testable — GL cannot initialize under the
``offscreen`` platform the suite runs on (E1). The widgets only render + step frames.

**Deviations (PORTING-GUI.md §4).** Save writes an **MP4/H.264** by default (universally
playable) rather than MATLAB's Motion-JPEG AVI (``.avi`` is still accepted); the drop-
lines are solid, not dashed (GL has no native dash, and per-frame re-dashing is not
worth it); the 3D loop keeps the E1/E2 loop's orientation (no ``YDir``/``ZDir`` reverse)
so it matches the main VCG page the user already knows. The window carries the H4b
orientation inset (the little face avatar), always on. Displayed data still matches the
library exactly.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from braveheart.gui.plots.gl_support import gl_available
from braveheart.gui.plots.mpl_canvas import MplCanvas
from braveheart.gui.plots.vcg_loop_gl import VcgLoopView, _overlay_gl_options
from braveheart.gui.plots.vcg_scene import (
    ANIM_DOT_COLOR,
    ANIM_FRONTAL_COLOR,
    ANIM_LOOP_COLOR,
    ANIM_SAG_COLOR,
    ANIM_SHADOW_COLOR,
    ANIM_SHADOW_WIDTH,
    ANIM_TRANSVERSE_COLOR,
    ANIMATION_VIEW,
    animation_frame,
    build_animation_scene,
    frame_indices,
    shift_median_loop,
)

if TYPE_CHECKING:
    import numpy.typing as npt
    from matplotlib.axes import Axes
    from matplotlib.lines import Line2D
    from PySide6.QtGui import QResizeEvent

    from braveheart.gui.controller import Controller
    from braveheart.gui.plots.vcg_scene import AnimationScene, LoopScene
    from braveheart.gui.theme import RGB

#: Moving-marker pixel sizes (MATLAB ``scatter3`` areas 100 / 50). The loop dot is
#: bigger than its three wall shadows so the eye tracks it.
_MAIN_DOT_SIZE = 14.0
_SHADOW_DOT_SIZE = 10.0
#: 2D side-panel marker sizes and line widths (``plot_animated_VCG.m`` subplot block).
_PROJ_DOT_SIZE = 7.0
_PROJ_LOOP_LW = 1.0
_PROJ_MARKER_SIZE = 2.0
_TRACE_LW = 2.0
_TRACE_YPAD = 0.1  # MATLAB's ±0.1 mV shared trace headroom
#: Playback tick (ms). MATLAB paces off ``drawnow`` throughput; ~50 fps reads smoothly.
_FRAME_INTERVAL_MS = 20
#: Saved-video frame rate (MATLAB ``VideoWriter`` default).
_SAVE_FPS = 30
#: The whole window, ~MATLAB's ``center_gui_figure(1500, 800)``.
_WINDOW_W = 1500
_WINDOW_H = 800


def _tint(color: RGB) -> tuple[float, float, float]:
    """A panel background = ``wall*0.3 + white*0.7`` (``ax.Color = patch*a + ...``)."""
    return tuple(0.3 * c + 0.7 for c in color)  # type: ignore[return-value]


# ==============================================================================
# The GL 3D loop
# ==============================================================================


class AnimatedVcgView(VcgLoopView):
    """The animated 3D VCG loop: the E1 renderer + projection walls + a moving dot.

    Reuses :class:`VcgLoopView` wholesale (camera, axes box, chart menu, GL fallback);
    only the scene differs (``_build_scene`` → ``build_animation_scene``) and a few
    *moving* GL items are retained and updated per frame by :meth:`set_frame` rather
    than rebuilt — the loop, walls and shadows are static, only the dots/lines move.
    """

    def __init__(
        self,
        controller: Controller,
        *,
        square_axes: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        # These must exist before super().__init__ runs its first refresh -> _draw.
        self._anim: AnimationScene | None = None
        self._frame = 0
        self._dot_item: Any | None = None
        self._shadow_items: list[Any] = []
        self._drop_items: list[Any] = []
        super().__init__(controller, parent)
        # Base __init__ hard-sets square_axes=True and _view=DEFAULT_VIEW; override to
        # the animation's own settings (mirrors VcgMorphView) and rebuild on live data.
        self._square_axes = square_axes
        self._view = ANIMATION_VIEW
        self.refresh()
        if self._had_data:
            self.reset_view()

    @property
    def sample_count(self) -> int:
        """Number of samples in the loop (0 before Calculate) — the animation length."""
        return 0 if self._anim is None else int(self._anim.path.shape[0])

    def _build_scene(self) -> LoopScene | None:
        state = self.controller.state
        self._anim = build_animation_scene(
            state.median_vcg,
            state.aps,
            self.plot_palette,
            square_axes=self._square_axes,
        )
        return self._anim.loop if self._anim is not None else None

    def reset_view(self) -> None:
        """Frame the loop at the animation's isometric pose (``view(-37.5, 30)``)."""
        if self._gl is not None:
            self._gl.setCameraParams(center=self._center(), distance=self._distance())
        self.apply_view(ANIMATION_VIEW)

    def _draw(self) -> None:
        # Static geometry (loop, walls, shadows, origin dots) first, then re-create the
        # moving items on top and re-apply the current frame. super()._draw() cleared
        # the old ones (they live in _scene_items), so the handles are rebuilt here.
        super()._draw()
        self._dot_item = None
        self._shadow_items = []
        self._drop_items = []
        if self._gl is None or self._anim is None or self._scene is None:
            return
        self._dot_item = self._add_moving_dot(_MAIN_DOT_SIZE)
        self._shadow_items = [self._add_moving_dot(_SHADOW_DOT_SIZE) for _ in range(3)]
        self._drop_items = [self._add_moving_line() for _ in range(3)]
        self.set_frame(self._frame)

    def _add_moving_dot(self, size: float) -> Any:
        from pyqtgraph.opengl import GLScatterPlotItem

        # Depth test off (like a Marker's face dot): the moving dot must always show
        # over the loop and walls, mirroring MATLAB's `uistack(p3d, 'top')`.
        item = GLScatterPlotItem(
            pos=np.zeros((1, 3), dtype=np.float32),
            color=(*ANIM_DOT_COLOR, 1.0),
            size=size,
            pxMode=True,
            glOptions=_overlay_gl_options(),
        )
        self._add(item)
        return item

    def _add_moving_line(self) -> Any:
        from pyqtgraph.opengl import GLLinePlotItem

        item = GLLinePlotItem(
            pos=np.zeros((2, 3), dtype=np.float32),
            color=(*ANIM_SHADOW_COLOR, 1.0),
            width=ANIM_SHADOW_WIDTH,
            antialias=True,
            glOptions="translucent",
        )
        self._add(item)
        return item

    def set_frame(self, i: int) -> None:
        """Move every retained item to frame ``i`` (a no-op without GL / data)."""
        if self._anim is None:
            return
        n = int(self._anim.path.shape[0])
        if n == 0:
            return
        self._frame = max(0, min(int(i), n - 1))
        if self._gl is None or self._dot_item is None:
            return
        fg = animation_frame(self._anim, self._frame)
        self._dot_item.setData(pos=fg.main_dot.reshape(1, 3).astype(np.float32))
        for item, point in zip(
            self._shadow_items, (fg.floor_dot, fg.back_dot, fg.right_dot), strict=True
        ):
            item.setData(pos=point.reshape(1, 3).astype(np.float32))
        for item, seg in zip(
            self._drop_items,
            (fg.drop_floor, fg.drop_back, fg.drop_right),
            strict=True,
        ):
            item.setData(pos=seg.astype(np.float32))

    def export_name(self) -> str:
        return super().export_name().replace("_vcg_loop", "_animated_vcg")


# ==============================================================================
# The 2D side panels (3 projections + 3 traces)
# ==============================================================================


class AnimatedProjections(MplCanvas):
    """The six 2D panels beside the loop: XY/XZ/YZ projections + X/Y/Z traces.

    A ``GridSpec(3, 2)``: column 0 the plane projections (tinted to their wall colour),
    column 1 the lead traces vs sample index (sharing one y-scale). Each carries a red
    moving dot :meth:`set_frame` advances in lock-step with the GL loop.
    """

    def __init__(self, controller: Controller, *, square_axes: bool = True) -> None:
        self._square_axes = square_axes
        self._frame = 0
        self._dot_artists: list[Line2D] = []
        self._backgrounds: list[Any] | None = None
        self._x: npt.NDArray[np.float64] | None = None
        self._y: npt.NDArray[np.float64] | None = None
        self._z: npt.NDArray[np.float64] | None = None
        self._t: npt.NDArray[np.float64] | None = None
        super().__init__(controller)

    def _make_twin(self) -> AnimatedProjections:
        return AnimatedProjections(self.controller, square_axes=self._square_axes)

    def export_name(self) -> str:
        return f"{super().export_name()}_animated_projections"

    def _build(self) -> None:
        gs = self._figure.add_gridspec(3, 2, hspace=0.6, wspace=0.4)
        self._ax_xy: Axes = self._figure.add_subplot(gs[0, 0])
        self._ax_xz: Axes = self._figure.add_subplot(gs[1, 0])
        self._ax_yz: Axes = self._figure.add_subplot(gs[2, 0])
        self._ax_x: Axes = self._figure.add_subplot(gs[0, 1])
        self._ax_y: Axes = self._figure.add_subplot(gs[1, 1])
        self._ax_z: Axes = self._figure.add_subplot(gs[2, 1])
        self.refresh()

    def _axes(self) -> list[Axes]:
        return [
            self._ax_xy,
            self._ax_xz,
            self._ax_yz,
            self._ax_x,
            self._ax_y,
            self._ax_z,
        ]

    def refresh(self) -> None:
        palette = self.plot_palette
        self._figure.set_facecolor(palette.fig_bg)
        for ax in self._axes():
            ax.clear()

        points = shift_median_loop(
            self.controller.state.median_vcg, self.controller.state.aps
        )
        if points is None:
            self._x = self._y = self._z = self._t = None
            self._dot_artists = []
            self._backgrounds = None
            for ax in self._axes():
                ax.set_facecolor(palette.fig_bg)
                ax.tick_params(colors=palette.vert_lines, labelsize=7)
                for spine in ax.spines.values():
                    spine.set_color(palette.vert_lines)
            self.draw()  # type: ignore[no-untyped-call]
            return

        x, y, z = points[:, 0], points[:, 1], points[:, 2]
        n = x.size
        t = np.arange(n, dtype=np.float64)

        dot_xy = self._projection(
            self._ax_xy, x, y, "X (mV)", "Y (mV)", "Frontal (XY)", ANIM_FRONTAL_COLOR
        )
        dot_xz = self._projection(
            self._ax_xz,
            x,
            z,
            "X (mV)",
            "Z (mV)",
            "Transverse (XZ)",
            ANIM_TRANSVERSE_COLOR,
        )
        dot_yz = self._projection(
            self._ax_yz,
            z,
            y,
            "Z (mV)",
            "Y (mV)",
            "Left Sagittal (YZ)",
            ANIM_SAG_COLOR,
            invert_y=True,
        )

        span = (
            float(min(x.min(), y.min(), z.min())) - _TRACE_YPAD,
            float(max(x.max(), y.max(), z.max())) + _TRACE_YPAD,
        )
        dot_x = self._trace(self._ax_x, t, x, "X", span)
        dot_y = self._trace(self._ax_y, t, y, "Y", span)
        dot_z = self._trace(self._ax_z, t, z, "Z", span)

        self._x, self._y, self._z, self._t = x, y, z, t
        self._dot_artists = [dot_xy, dot_xz, dot_yz, dot_x, dot_y, dot_z]
        # Blitting fast-path: the dots are drawn manually over a cached static scene,
        # so mark them animated (excluded from the full draw) and drop any stale cache.
        for dot in self._dot_artists:
            dot.set_animated(True)
        self._backgrounds = None
        self.set_frame(self._frame)

    def _projection(
        self,
        ax: Axes,
        hx: npt.NDArray[np.float64],
        hy: npt.NDArray[np.float64],
        xlabel: str,
        ylabel: str,
        title: str,
        wall_color: RGB,
        *,
        invert_y: bool = False,
    ) -> Line2D:
        palette = self.plot_palette
        ax.set_facecolor(_tint(wall_color))
        ax.plot(
            hx,
            hy,
            color=ANIM_LOOP_COLOR,
            linewidth=_PROJ_LOOP_LW,
            marker="o",
            markersize=_PROJ_MARKER_SIZE,
            markerfacecolor=ANIM_LOOP_COLOR,
            markeredgecolor=ANIM_LOOP_COLOR,
            zorder=2,
        )
        ax.plot(
            [0.0], [0.0], marker="o", markersize=5, color=palette.loop_origin, zorder=3
        )
        (dot,) = ax.plot(
            [hx[0]],
            [hy[0]],
            marker="o",
            markersize=_PROJ_DOT_SIZE,
            markerfacecolor=ANIM_DOT_COLOR,
            markeredgecolor=ANIM_DOT_COLOR,
            linestyle="None",
            zorder=4,
        )
        self._style(ax, xlabel, ylabel, title)
        ax.grid(True, alpha=0.3)
        if invert_y:
            ax.invert_yaxis()
        if self._square_axes:
            ax.set_aspect("equal", adjustable="datalim")
        return dot

    def _trace(
        self,
        ax: Axes,
        t: npt.NDArray[np.float64],
        h: npt.NDArray[np.float64],
        title: str,
        ylim: tuple[float, float],
    ) -> Line2D:
        ax.set_facecolor(self.plot_palette.fig_bg)
        ax.plot(t, h, color=ANIM_LOOP_COLOR, linewidth=_TRACE_LW, zorder=2)
        (dot,) = ax.plot(
            [t[0]],
            [h[0]],
            marker="o",
            markersize=_PROJ_DOT_SIZE,
            markerfacecolor=ANIM_DOT_COLOR,
            markeredgecolor=ANIM_DOT_COLOR,
            linestyle="None",
            zorder=4,
        )
        self._style(ax, "Samples", "mV", title)
        ax.set_xlim(0.0, float(t.size))
        ax.set_ylim(*ylim)
        ax.grid(True, alpha=0.3)
        return dot

    def _style(self, ax: Axes, xlabel: str, ylabel: str, title: str) -> None:
        fg = self.plot_palette.vert_lines
        ax.set_xlabel(xlabel, fontsize=8, fontweight="bold", color=fg)
        ax.set_ylabel(ylabel, fontsize=8, fontweight="bold", color=fg)
        ax.set_title(title, fontsize=9, color=fg)
        ax.tick_params(colors=fg, labelsize=7)
        for spine in ax.spines.values():
            spine.set_color(fg)

    def set_frame(self, i: int) -> None:
        """Move the six dots to frame ``i``.

        Unlike the GL view's ``set_frame``, this one runs headlessly (matplotlib needs
        no display), so the tests assert on the moved artists here.
        """
        if self._x is None or not self._dot_artists:
            return
        n = self._x.size
        self._frame = max(0, min(int(i), n - 1))
        j = self._frame
        assert self._y is not None and self._z is not None and self._t is not None
        coords = (
            (self._x[j], self._y[j]),  # XY
            (self._x[j], self._z[j]),  # XZ
            (self._z[j], self._y[j]),  # YZ
            (self._t[j], self._x[j]),  # X trace
            (self._t[j], self._y[j]),  # Y trace
            (self._t[j], self._z[j]),  # Z trace
        )
        for artist, (cx, cy) in zip(self._dot_artists, coords, strict=True):
            artist.set_data([cx], [cy])
        self._blit_frame()

    def _blit_frame(self) -> None:
        """Repaint only the six moving dots over cached static backgrounds (blitting).

        A full ``draw`` re-renders all six subplots — grids, ticks, and the projection
        loops that carry a marker on *every* sample — which at ~50 fps is what pinned
        the CPU. Instead the static scene is rendered once and captured per axes; each
        tick then just restores that pixel background and repaints the single moving
        dot on top. This is matplotlib's standard animation fast-path.
        """
        axes = self._axes()
        if self._backgrounds is None:
            # First frame (or after data/theme/resize change): render the static scene
            # once (the animated dots are skipped) and cache each axes' pixels.
            self.draw()  # type: ignore[no-untyped-call]
            self._backgrounds = [
                self.copy_from_bbox(ax.bbox)  # type: ignore[no-untyped-call]
                for ax in axes
            ]
        for ax, bg, dot in zip(axes, self._backgrounds, self._dot_artists, strict=True):
            self.restore_region(bg)  # type: ignore[no-untyped-call]
            ax.draw_artist(dot)
            self.blit(ax.bbox)  # type: ignore[no-untyped-call]

    def resizeEvent(self, event: QResizeEvent) -> None:
        # Cached backgrounds are pixel-exact for one canvas size; a resize invalidates
        # them. Drop the cache (the next frame re-captures) and repaint the current one
        # so a paused dot survives the resize.
        self._backgrounds = None
        super().resizeEvent(event)
        if self._x is not None and self._dot_artists:
            self.set_frame(self._frame)


# ==============================================================================
# The window
# ==============================================================================


class AnimatedVcgWindow(QWidget):
    """The standalone Animated-VCG window: GL loop + 2D panels + Step/Play/Save."""

    def __init__(
        self, controller: Controller, *, step: int = 1, square_axes: bool = True
    ) -> None:
        super().__init__(None, Qt.WindowType.Window)
        self.controller = controller
        self.setWindowTitle("Animated VCG")
        self.resize(_WINDOW_W, _WINDOW_H)

        self.gl_view = AnimatedVcgView(controller, square_axes=square_axes)
        # The orientation avatar (H4b) is always on here — MATLAB draws it inline in the
        # animation figure (a no-op on the GL-fallback path).
        self.gl_view.set_show_body(True)
        self.projections = AnimatedProjections(controller, square_axes=square_axes)

        plots = QHBoxLayout()
        plots.setContentsMargins(0, 0, 0, 0)
        plots.addWidget(self.gl_view, stretch=3)
        plots.addWidget(self.projections, stretch=2)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Step"))
        self.step_edit = QLineEdit(str(max(1, int(step))))
        self.step_edit.setFixedWidth(40)
        controls.addWidget(self.step_edit)
        controls.addStretch(1)
        self.play_button = QPushButton("Play")
        self.save_button = QPushButton("Save video")
        controls.addWidget(self.play_button)
        controls.addWidget(self.save_button)

        layout = QVBoxLayout(self)
        layout.addLayout(plots, stretch=1)
        layout.addLayout(controls)

        self._timer = QTimer(self)
        self._timer.setInterval(_FRAME_INTERVAL_MS)
        self._timer.timeout.connect(self._on_tick)
        self._spacing: list[int] = []
        self._play_pos = 0

        self.play_button.clicked.connect(self.play)
        self.save_button.clicked.connect(self.save_video)
        # Save composites the GL framebuffer, which is blank without a real display.
        if not gl_available():
            self.save_button.setEnabled(False)
            self.save_button.setToolTip("Video export needs a display (OpenGL).")

    # -- controls ---------------------------------------------------------------------

    def _current_step(self) -> int:
        text = self.step_edit.text().strip()
        return int(text) if text.isdigit() and int(text) > 0 else 1

    def _sample_count(self) -> int:
        return self.gl_view.sample_count

    def play(self) -> None:
        """Reset to sample 1 and replay once (= MATLAB ``play_callback``)."""
        n = self._sample_count()
        if n == 0:
            return
        self._spacing = list(frame_indices(n, self._current_step()))
        self._play_pos = 0
        self._set_frame(0)
        self.play_button.setEnabled(False)
        self._timer.start()

    def _on_tick(self) -> None:
        self._play_pos += 1
        if self._play_pos >= len(self._spacing):
            self._timer.stop()
            self.play_button.setEnabled(True)
            return
        self._set_frame(self._spacing[self._play_pos])

    def _set_frame(self, i: int) -> None:
        self.gl_view.set_frame(i)
        self.projections.set_frame(i)

    # -- video export -----------------------------------------------------------------

    def save_video(self) -> None:
        """Capture every frame and encode a video (= MATLAB ``save_movie_callback``)."""
        if not gl_available() or self._sample_count() == 0:
            return
        filename = self.controller.state.filename
        stem = Path(filename).stem if filename else "vcg"
        path, _ = QFileDialog.getSaveFileName(
            self, "Save animation as", f"{stem}_movie.mp4", "Video (*.mp4 *.avi)"
        )
        if not path:
            return
        frames: list[npt.NDArray[np.uint8]] = []
        for i in frame_indices(self._sample_count(), self._current_step()):
            self._set_frame(i)
            QApplication.processEvents()
            frame = self._grab_composite()
            if frame is not None:
                frames.append(frame)
        self._set_frame(0)
        if not frames:
            return
        # h264/yuv420p needs even dimensions; crop the shared even extent.
        h = frames[0].shape[0] & ~1
        w = frames[0].shape[1] & ~1
        write_video(path, [f[:h, :w] for f in frames], (w, h), fps=_SAVE_FPS)

    def _grab_composite(self) -> npt.NDArray[np.uint8] | None:
        """One video frame: the whole window with the live GL framebuffer painted in.

        ``QWidget.grab`` captures the chrome + the matplotlib panels but renders the GL
        viewport black (a known Qt limitation), so the GL framebuffer is grabbed
        separately and composited over its mapped rectangle. Everything is forced to
        physical pixels (DPR 1) so the paint math is a plain scale by the device ratio.
        """
        dpr = self.devicePixelRatioF()
        base = self.grab().toImage().convertToFormat(QImage.Format.Format_RGB888)
        base.setDevicePixelRatio(1.0)
        gl = self.gl_view._gl
        if gl is not None:
            gl_img = gl.grabFramebuffer().convertToFormat(QImage.Format.Format_RGB888)
            gl_img.setDevicePixelRatio(1.0)
            top_left = self.gl_view.mapTo(self, QPoint(0, 0))
            target = QRect(
                round(top_left.x() * dpr),
                round(top_left.y() * dpr),
                round(self.gl_view.width() * dpr),
                round(self.gl_view.height() * dpr),
            )
            painter = QPainter(base)
            painter.drawImage(target, gl_img)
            painter.end()
        return _qimage_to_array(base)


def _qimage_to_array(img: QImage) -> npt.NDArray[np.uint8]:
    """An RGB888 :class:`QImage` as an ``(h,w,3)`` uint8 array (handles row padding)."""
    img = img.convertToFormat(QImage.Format.Format_RGB888)
    w, h, bpl = img.width(), img.height(), img.bytesPerLine()
    buffer = np.frombuffer(memoryview(img.constBits()), dtype=np.uint8)
    return buffer.reshape(h, bpl)[:, : w * 3].reshape(h, w, 3).copy()


def write_video(
    path: str,
    frames: list[npt.NDArray[np.uint8]],
    size: tuple[int, int],
    *,
    fps: int = _SAVE_FPS,
) -> None:
    """Encode ``frames`` (each ``(h, w, 3)`` uint8) to ``path`` via imageio-ffmpeg.

    Kept free of Qt/GL so it is unit-testable with synthetic frames. ``size`` is
    ``(width, height)``; ``macro_block_size=1`` keeps the exact dimensions (the caller
    guarantees even ones for ``yuv420p``) rather than padding to a multiple of 16.
    """
    import imageio_ffmpeg

    writer = imageio_ffmpeg.write_frames(path, size, fps=fps, macro_block_size=1)
    writer.send(None)  # seed the generator
    try:
        for frame in frames:
            writer.send(np.ascontiguousarray(frame, dtype=np.uint8).tobytes())
    finally:
        writer.close()


__all__ = [
    "AnimatedProjections",
    "AnimatedVcgView",
    "AnimatedVcgWindow",
    "write_video",
]
