"""Writing a chart out as a 600-DPI PNG (= ``save_fig_from_button.m``).

The backend-neutral sink behind the chart-interaction contract (``PORTING-GUI.md`` §3),
which replaces every explicit Save button in the MATLAB GUI with a right-click menu
item.

Two backends feed it. The GL views (E1) grab their on-screen framebuffer 1:1 and hand
the resulting :class:`QImage` to :func:`save_qimage_png`. The matplotlib canvases (E3)
re-render their :class:`~matplotlib.figure.Figure` off-screen at 600 DPI — genuinely
more pixels, not just DPI metadata — via :func:`render_figure_qimage` /
:func:`save_figure_png`. Both are WYSIWYG in the active theme (the MATLAB light→white
print swap is not reproduced, matching the GL half).
"""

from __future__ import annotations

import io
from typing import TYPE_CHECKING

from PySide6.QtGui import QImage

if TYPE_CHECKING:
    from matplotlib.figure import Figure

#: MATLAB exports its figures at 600 DPI; the contract keeps that.
SAVE_DPI = 600
#: 600 dots per inch, in the dots-per-metre PNG metadata actually stores.
_DOTS_PER_METRE = round(SAVE_DPI / 0.0254)


def save_qimage_png(image: QImage, path: str) -> bool:
    """Write an already-rendered image, tagging it 600 DPI. True on success.

    The caller is responsible for rendering *large* — DPI metadata alone does not add
    pixels. The GL views capture the on-screen framebuffer 1:1 (WYSIWYG), so a bigger
    PNG comes from popping the figure out and enlarging its window before saving.
    """
    image.setDotsPerMeterX(_DOTS_PER_METRE)
    image.setDotsPerMeterY(_DOTS_PER_METRE)
    # Format as a `str`, not `bytes`: despite QImage.save's signature advertising
    # `bytes | bytearray | memoryview | None`, this PySide6 build raises ValueError on a
    # bytes literal and only accepts str (or None, which infers from the .png suffix).
    return bool(image.save(path, "PNG"))  # type: ignore[call-overload]  # see above


def render_figure_qimage(figure: Figure) -> QImage:
    """Render a matplotlib figure to a 600-DPI :class:`QImage` off-screen.

    ``savefig`` spins up its own Agg canvas, so this re-renders at print resolution
    without disturbing the figure's live on-screen canvas or its DPI. The figure's
    own face/edge colours are kept (WYSIWYG in the active theme).
    """
    buf = io.BytesIO()
    figure.savefig(
        buf,
        format="png",
        dpi=SAVE_DPI,
        facecolor=figure.get_facecolor(),
        edgecolor=figure.get_edgecolor(),
    )
    image = QImage()
    image.loadFromData(buf.getvalue())  # format inferred from the PNG header
    return image


def save_figure_png(figure: Figure, path: str) -> bool:
    """Render a figure at 600 DPI and write it to ``path``. True on success."""
    image = render_figure_qimage(figure)
    return not image.isNull() and save_qimage_png(image, path)


__all__ = ["SAVE_DPI", "render_figure_qimage", "save_figure_png", "save_qimage_png"]
