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
    QLabel,
    QLineEdit,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from braveheart.gui.theme import COMPACT_FONT_PT, RGB, TINY_FONT_PT

# The font helpers below return the widget they were given, so they can wrap a
# constructor inline (``self.b = set_bold(QPushButton("Batch"))``). The generic
# ``[W: QWidget]`` type parameter preserves the concrete subclass type through
# the call, so mypy still sees a QPushButton / QCheckBox / etc. on the other side.

#: Minimum height (px) for the primary action buttons (Load/Reload/Batch/
#: Calculate/Reset/Import). In the MATLAB reference these are distinctly taller
#: than the secondary buttons; the global button padding alone doesn't reproduce
#: that contrast, so those six opt in via ``setMinimumHeight(PRIMARY_BUTTON_HEIGHT)``.
PRIMARY_BUTTON_HEIGHT = 32

#: Taller still for the Load-bar action buttons (Load / Reload), which the MATLAB
#: reference draws distinctly tall (~30 px) — noticeably above the flat secondary
#: buttons. We have the vertical budget: MATLAB's figure menubar/toolbar eats top
#: space we don't. NB these heights only take effect because the app QSS no longer
#: sets ``QPushButton{min-height:0}`` (which had silently overridden every
#: ``setMinimumHeight``).
LOAD_BUTTON_HEIGHT = 34

#: Batch is the tallest button (the reference draws it ~39 px, spanning two rows).
BATCH_BUTTON_HEIGHT = 40


def set_bold[W: QWidget](widget: W) -> W:
    """Make ``widget``'s text bold, leaving its size unchanged; returns it.

    Also the way to bold a ``QGroupBox`` *title*: a ``QGroupBox::title`` QSS rule
    is silently ignored by Qt for ``font-weight``, and the title is painted in the
    widget's own font — so bolding the group box bolds its title. Child controls
    are unaffected: they resolve against the app-global font (``apply_compact_chrome``
    calls ``app.setFont``), whose weight attribute shields them from the parent's.
    """
    font = widget.font()
    font.setBold(True)
    widget.setFont(font)
    return widget


def tiny[W: QWidget](widget: W, pt: int = TINY_FONT_PT) -> W:
    """Shrink ``widget``'s own font to ``pt`` and return it.

    Note this does *not* reliably reach child widgets: the app stylesheet
    (``_COMPACT_QSS``) suppresses Qt's container→child font inheritance, so a bare
    ``tiny(box)`` only shrinks the box's own text (e.g. a group-box title). Use
    :func:`tiny_tree` to shrink a whole subtree.
    """
    font = widget.font()
    font.setPointSize(pt)
    widget.setFont(font)
    return widget


def tiny_tree[W: QWidget](box: W, pt: int = TINY_FONT_PT) -> W:
    """Shrink ``box`` and every descendant to ``pt`` (preserving weight); returns it.

    Sets the font explicitly on every child because — with the app stylesheet
    active — container→child font inheritance does not propagate (a bare
    ``box.setFont`` would leave the children at the base size).
    """
    tiny(box, pt)
    for child in box.findChildren(QWidget):
        font = child.font()
        font.setPointSize(pt)
        child.setFont(font)
    return box


def tiny_title[G: QGroupBox](box: G) -> G:
    """Shrink only ``box``'s *title*, keeping its contents at the base size.

    Qt paints a group box's title with the box's own font and offers no separate
    title font, so we protect the direct contents with an explicit base-size font
    (an explicit font wins over the inherited one) and then shrink the box font —
    which now only affects the title. Nested group boxes are skipped: they manage
    their own explicit fonts (e.g. a :func:`titled_combo` caption must stay tiny),
    so re-asserting a base font over them would undo that. Call after the box has
    been populated; returns the box.
    """
    for child in box.findChildren(QWidget):
        if isinstance(child, QGroupBox) or _within_nested_group_box(child, box):
            continue
        # Pin the child's *size* to base while preserving its own weight/style, so
        # a bold label (e.g. a stat name) set earlier stays bold.
        child_font = child.font()
        child_font.setPointSize(COMPACT_FONT_PT)
        child.setFont(child_font)
    title = box.font()
    title.setPointSize(TINY_FONT_PT)
    box.setFont(title)
    return box


def _within_nested_group_box(widget: QWidget, box: QGroupBox) -> bool:
    """True if ``widget`` lives inside a group box nested under ``box``."""
    parent = widget.parentWidget()
    while parent is not None and parent is not box:
        if isinstance(parent, QGroupBox):
            return True
        parent = parent.parentWidget()
    return False


def make_combo(items: list[str], current_index: int = 0) -> QComboBox:
    """A dropdown pre-filled with ``items`` and a default selection."""
    combo = QComboBox()
    combo.addItems(items)
    combo.setCurrentIndex(current_index)
    return combo


def titled_combo(
    title: str, items: list[str], current_index: int = 0
) -> tuple[QWidget, QComboBox]:
    """A small caption above a single dropdown (no surrounding frame).

    Matches the MATLAB reference, where these dropdowns (ECG Format, Tend Method,
    Zero Reference, …) are a bare label directly above a flat ``popupmenu`` — *not*
    a bordered ``uipanel``. Wrapping each one in a :class:`QGroupBox` (the earlier
    A2 approach) added a title band + frame per dropdown: wasted vertical space and
    a rectangle of visual clutter the original doesn't have. Returns the container
    and the combo so callers can wire the combo later without a dynamic attribute.
    """
    box = QWidget()
    # Fixed vertical policy so the container never stretches taller than its
    # caption+combo: in a tall row (e.g. the load bar, sized by the tall Load/Batch
    # buttons) an expandable box would let the QLabel grow and vertically-centre its
    # text, floating the caption far above the combo. Fixed height keeps them tight
    # and the row centres the whole pair.
    box.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    caption = QLabel(title)
    tiny(caption)  # captions are in the user's "tiny" set; the value stays base size
    combo = make_combo(items, current_index)
    layout.addWidget(caption)
    layout.addWidget(combo)
    return box, combo


def numeric_edit(value: str, width: int = 40) -> QLineEdit:
    """A short editable field showing a default numeric ``value`` (inert in A2)."""
    edit = QLineEdit(value)
    edit.setMaximumWidth(width)
    edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return edit


#: Minimum height of one lead-trace plot, shared by the rhythm (Section 2) and
#: median (Section 4) panels. Sized to be >= the tallest thing that sits *beside* a
#: single lead row, so that every lead row is driven by the *chart* and all eight
#: traces come out the exact same height. The binding constraint is the median VM
#: row's quality block (Quality button + the stacked Prob/Counts panels, ~109 px) —
#: making the chart at least that tall lets the whole block fit within the VM chart
#: row, so the median panel needs no extra bottom chrome and its charts match the
#: rhythm panel's. This also matches the MATLAB window's chart proportions (~90-95
#: px traces in a ~1090 px window) far better than the old cramped 64 px. Runners-up
#: it must also clear: the X/Y/Z lead-label stacks (name + ``mV`` + ``X-Corr:`` +
#: value, ~62 px). Raise this if the quality block or those labels grow past it.
#: Every extra px here costs 8 px of window height (4 lead rows x 2 panels), so it
#: is kept as low as the quality block allows to stay within MATLAB's ~1060 px.
LEAD_PLOT_MIN_HEIGHT = 96

#: Shared width of the left lead-label column (col 0) and the right button/readout
#: column (col 2) in BOTH the rhythm and median panels. Pinning them equal is what
#: makes the chart columns (col 1) start and end at the same x in both panels, so
#: the traces line up horizontally. Sized to fit the widest content: the median
#: ``X-Corr:`` labels for col 0, and the bold ``Quality`` button for col 2.
LEAD_LABEL_COL_WIDTH = 48
LEAD_SIDE_COL_WIDTH = 64


def plot_placeholder(min_height: int = LEAD_PLOT_MIN_HEIGHT) -> QFrame:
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
    "PRIMARY_BUTTON_HEIGHT",
    "set_bold",
    "tiny",
    "tiny_tree",
    "tiny_title",
    "make_combo",
    "titled_combo",
    "numeric_edit",
    "plot_placeholder",
    "css_rgb",
]
