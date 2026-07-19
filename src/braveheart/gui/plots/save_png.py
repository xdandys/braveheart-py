"""Writing a chart out as a 600-DPI PNG (= ``save_fig_from_button.m``).

The backend-neutral sink behind the chart-interaction contract (``PORTING-GUI.md`` §3),
which replaces every explicit Save button in the MATLAB GUI with a right-click menu
item.

Only the GL half exists so far, because the 3D VCG loop (E1) is the first chart to carry
the contract. **G1 owes the matplotlib half**: fill in :func:`save_figure_png` and mix
:class:`~braveheart.gui.plots.chart_menu.ChartMenuMixin` into ``MplCanvas``, and every
2D canvas inherits the same menu.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PySide6.QtGui import QImage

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


__all__ = ["SAVE_DPI", "save_qimage_png"]
