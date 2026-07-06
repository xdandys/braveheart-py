"""Small shared widget factories for the Section panels.

These keep the panel code declarative and reproduce a couple of MATLAB-GUIDE
idioms that recur across Sections 1-4: a titled ``uipanel`` that wraps a single
dropdown (rendered as a small titled :class:`QGroupBox`), a labelled numeric edit
field, and the sunken "empty plot" placeholder that Stage B1/D1 later swaps for a
real matplotlib canvas. Nothing here computes; it is pure view scaffolding.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGroupBox,
    QLineEdit,
    QVBoxLayout,
)

from braveheart.gui.theme import RGB


def make_combo(items: list[str], current_index: int = 0) -> QComboBox:
    """A dropdown pre-filled with ``items`` and a default selection."""
    combo = QComboBox()
    combo.addItems(items)
    combo.setCurrentIndex(current_index)
    return combo


def titled_combo(
    title: str, items: list[str], current_index: int = 0
) -> tuple[QGroupBox, QComboBox]:
    """A small titled box wrapping one dropdown.

    Mirrors the MATLAB pattern of a titled ``uipanel`` containing a single
    ``popupmenu`` (e.g. "Tend Method", "ECG Format"). Returns the box and the
    combo so callers can wire the combo later without a dynamic attribute.
    """
    box = QGroupBox(title)
    layout = QVBoxLayout(box)
    layout.setContentsMargins(6, 2, 6, 6)
    combo = make_combo(items, current_index)
    layout.addWidget(combo)
    return box, combo


def numeric_edit(value: str, width: int = 44) -> QLineEdit:
    """A short editable field showing a default numeric ``value`` (inert in A2)."""
    edit = QLineEdit(value)
    edit.setMaximumWidth(width)
    edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return edit


def plot_placeholder(min_height: int = 60) -> QFrame:
    """An empty, sunken, base-colored frame standing in for a plot canvas.

    Stage B1 (rhythm strip) and D1 (median beats) replace these with the real
    themed matplotlib ``LeadPanel`` / median canvas; keeping the plot region a
    swappable child means the surrounding controls never move when that happens.
    """
    frame = QFrame()
    frame.setObjectName("plotPlaceholder")
    frame.setFrameShape(QFrame.Shape.StyledPanel)
    frame.setFrameShadow(QFrame.Shadow.Sunken)
    frame.setMinimumHeight(min_height)
    # Follow the Qt palette's Base role so the "empty plot" reads white in light
    # mode and dark in dark mode, tracking the theme toggle automatically.
    frame.setAutoFillBackground(True)
    frame.setBackgroundRole(QPalette.ColorRole.Base)
    return frame


def css_rgb(color: RGB) -> str:
    """Convert a 0..1 :data:`~braveheart.gui.theme.RGB` triplet to a CSS ``rgb()``."""
    r, g, b = (int(round(c * 255)) for c in color)
    return f"rgb({r},{g},{b})"


__all__ = [
    "make_combo",
    "titled_combo",
    "numeric_edit",
    "plot_placeholder",
    "css_rgb",
]
