"""2D overlays floated over the 3D VCG loop: the legend and the Speed colorbar.

pyqtgraph GL has neither a legend nor a colorbar, and MATLAB draws both
(``build_legend``, ``plot_speed_colored``'s ``colorbar``). These are plain ``QWidget``s
**parented to the GL view** — a child of a ``QOpenGLWidget`` composites over its
framebuffer, whereas a sibling would hide behind the native GL surface. No
``pyqtgraph.opengl`` import here, so the module stays importable/testable offscreen; the
renderer only *creates* them when a real GL view exists.

Both read their colours from the active :class:`~braveheart.gui.theme.Palette` (Qt's own
palette cannot reach GL-sibling content), and the colorbar's gradient is the very
:data:`~braveheart.gui.plots.vcg_scene.SPEED_COLORMAP` the loop segments use, so bar and
loop always agree.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from PySide6.QtCore import QPointF, QRect, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QWidget

from braveheart.gui.plots.vcg_scene import SPEED_COLORMAP

if TYPE_CHECKING:
    from PySide6.QtGui import QPaintEvent

    from braveheart.gui.plots.vcg_scene import LegendEntry
    from braveheart.gui.theme import RGB, Palette

#: Legend swatch size (px), glyph metrics and font point size.
_SWATCH_W = 22
_SWATCH_H = 12
_GLYPH_LINE_W = 2.0
_GLYPH_RADIUS = 3.5
_LEGEND_FONT_PT = 8
#: Fill opacity of the "patch" (best-fit-plane) legend swatch — echoes the plane.
_PATCH_ALPHA = 0.35
#: Colorbar geometry (px): the gradient bar, the eight-tick text column, the title.
_BAR_W = 16
_BAR_MARGIN = 8
_COLORBAR_W = 74
_COLORBAR_FONT_PT = 8
_N_TICKS = 8


def _qcolor(rgb: RGB) -> QColor:
    return QColor.fromRgbF(*rgb)


def _jet_qimage() -> QImage:
    """A 1x256 image of :data:`SPEED_COLORMAP` (row 0 = speed 0), owned (detached)."""
    rgba = np.ascontiguousarray((SPEED_COLORMAP * 255.0).round().astype(np.uint8))
    rgba = rgba.reshape(256, 1, 4)
    image = QImage(rgba.data, 1, 256, 4, QImage.Format.Format_RGBA8888)
    return image.copy()  # detach from the transient numpy buffer


class _LegendSwatch(QWidget):
    """One row's symbol, drawn the way the scene draws the element it stands for."""

    def __init__(self, entry: LegendEntry, parent: QWidget) -> None:
        super().__init__(parent)
        self._entry = entry
        self.setFixedSize(_SWATCH_W, _SWATCH_H)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 (Qt override)
        entry = self._entry
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = _qcolor(entry.color)
        mid = QPointF(self.width() / 2.0, self.height() / 2.0)
        if entry.glyph == "dot":
            edge = entry.edge if entry.edge is not None else entry.color
            painter.setPen(QPen(_qcolor(edge), _GLYPH_LINE_W))
            painter.setBrush(color)
            painter.drawEllipse(mid, _GLYPH_RADIUS, _GLYPH_RADIUS)
        elif entry.glyph == "patch":  # the best-fit plane: a filled translucent square
            fill = _qcolor(entry.color)
            fill.setAlphaF(_PATCH_ALPHA)
            painter.setPen(QPen(color, 1.0))
            painter.setBrush(fill)
            painter.drawRect(QRect(2, 1, _SWATCH_W - 5, _SWATCH_H - 3))
        else:
            pen = QPen(color, _GLYPH_LINE_W)
            if entry.glyph == "dotted":
                pen.setStyle(Qt.PenStyle.DashLine)  # GL renders the dots as dashes
            painter.setPen(pen)
            painter.drawLine(QPointF(0.0, mid.y()), QPointF(self.width(), mid.y()))
            if entry.glyph == "ring":  # the loops' open sample rings, line showing
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(mid, _GLYPH_RADIUS, _GLYPH_RADIUS)
        painter.end()


class LegendOverlay(QFrame):
    """A floating legend: one swatch + label row per :class:`LegendEntry`."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(6, 4, 6, 4)
        self._grid.setHorizontalSpacing(6)
        self._grid.setVerticalSpacing(2)

    def set_entries(self, entries: tuple[LegendEntry, ...], palette: Palette) -> None:
        """Rebuild the rows for ``entries`` and recolour for the active theme."""
        while self._grid.count():
            item = self._grid.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.hide()
                widget.deleteLater()

        fg = _qcolor(palette.vert_lines)
        self.setStyleSheet(
            f"LegendOverlay {{ background: {_qcolor(palette.fig_bg).name()};"
            f" border: 1px solid {fg.name()}; }}"
        )
        font = QFont()
        font.setPointSize(_LEGEND_FONT_PT)
        for row, entry in enumerate(entries):
            swatch = _LegendSwatch(entry, self)
            label = QLabel(entry.label, self)
            label.setFont(font)
            label.setStyleSheet(
                f"color: {fg.name()}; background: transparent; border: none;"
            )
            self._grid.addWidget(swatch, row, 0)
            self._grid.addWidget(label, row, 1)
            # Children born under a visible parent stay hidden until the deferred
            # layout activation, and layouts size hidden widgets as empty — without
            # this, adjustSize() below collapses the frame to its margins.
            swatch.show()
            label.show()
        self._grid.activate()
        self.adjustSize()


class ColorbarOverlay(QWidget):
    """A vertical jet colorbar for the Speed overlay (``colorbar`` eastoutside)."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setFixedWidth(_COLORBAR_W)
        self._smax = 1.0
        self._bg: RGB = (1.0, 1.0, 1.0)
        self._fg: RGB = (0.0, 0.0, 0.0)
        self._gradient = _jet_qimage()

    def set_data(self, smax: float, palette: Palette) -> None:
        self._smax = smax if smax > 0.0 else 1.0
        self._bg = palette.fig_bg
        self._fg = palette.vert_lines
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 (Qt override)
        painter = QPainter(self)
        painter.fillRect(self.rect(), _qcolor(self._bg))
        painter.setPen(_qcolor(self._fg))
        font = QFont()
        font.setPointSize(_COLORBAR_FONT_PT)
        painter.setFont(font)

        bar_h = max(self.height() - 2 * _BAR_MARGIN, 1)
        bar = QRect(4, _BAR_MARGIN, _BAR_W, bar_h)
        # Speed 0 at the bottom, smax at the top: the image is 0-at-row-0, so flip it.
        painter.drawImage(bar, self._gradient.flipped(Qt.Orientation.Vertical))
        painter.drawRect(bar)

        for i in range(_N_TICKS):
            frac = i / (_N_TICKS - 1)
            y = int(round(bar.bottom() - frac * bar_h))
            painter.drawText(bar.right() + 3, y + 4, f"{frac * self._smax:.2f}")

        painter.save()
        painter.translate(self.width() - 3, self.height() // 2)
        painter.rotate(-90)
        painter.drawText(
            -self.height() // 2,
            0,
            self.height(),
            12,
            Qt.AlignmentFlag.AlignHCenter,
            "Speed (mV/ms)",
        )
        painter.restore()
        painter.end()


__all__ = ["ColorbarOverlay", "LegendOverlay"]
