"""Small shared widget factories for the Section panels.

Titled dropdowns, labelled numeric edits, the sunken "empty plot" placeholder,
the lead-name label block, and a few font/size helpers. Pure view scaffolding —
nothing here computes.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from braveheart.gui.theme import (
    COMPACT_FONT_PT,
    LEAD_LABEL_FONT_PT,
    RGB,
    SMALL_FONT_PT,
    TINY_FONT_PT,
)

#: The four traces stacked top-to-bottom (display_leads.m), shared by the rhythm
#: (Section 2) and median (Section 4) panels.
LEAD_ROWS = ("X", "Y", "Z", "VM")

#: Primary-action button heights. The MATLAB reference draws these distinctly
#: taller than the flat secondary buttons; the global padding alone doesn't
#: reproduce that, so the buttons opt in via setMinimumHeight.
PRIMARY_BUTTON_HEIGHT = 32  # Calculate/Reset/Import
LOAD_BUTTON_HEIGHT = 34  # Load/Reload
BATCH_BUTTON_HEIGHT = 40  # Batch (tallest; spans two rows in the reference)

#: Minimum height of one lead-trace plot, shared by the rhythm and median panels
#: so every trace comes out the same height. Sized to hold the tallest thing
#: beside a single lead row — the median VM row's quality block (Quality button +
#: stacked Prob/Counts, ~109 px) — so the median panel needs no extra bottom
#: chrome. Every extra px here costs 8 px of window height (4 rows x 2 panels).
LEAD_PLOT_MIN_HEIGHT = 96

#: Shared widths of the left lead-label column and the right button/readout column
#: in BOTH panels — pinning them equal makes the chart columns start and end at
#: the same x, so the traces line up horizontally across panels.
LEAD_LABEL_COL_WIDTH = 48
LEAD_SIDE_COL_WIDTH = 64


# The font helpers return the widget they were given, so a constructor can be
# wrapped inline (``self.b = set_bold(QPushButton("Batch"))``). The ``[W: QWidget]``
# type parameter preserves the concrete subclass type through the call.


def set_bold[W: QWidget](widget: W) -> W:
    """Make ``widget``'s text bold, leaving its size unchanged; returns it.

    Also bolds a ``QGroupBox`` *title*: a ``QGroupBox::title`` QSS rule is ignored
    by Qt for ``font-weight``, but the title is painted in the box's own font.
    """
    font = widget.font()
    font.setBold(True)
    widget.setFont(font)
    return widget


def tiny[W: QWidget](widget: W, pt: int = TINY_FONT_PT) -> W:
    """Shrink ``widget``'s own font to ``pt`` and return it.

    Only the widget's own text — the app stylesheet suppresses container→child
    font inheritance, so use :func:`tiny_tree` to shrink a whole subtree.
    """
    font = widget.font()
    font.setPointSize(pt)
    widget.setFont(font)
    return widget


def tiny_tree[W: QWidget](box: W, pt: int = TINY_FONT_PT) -> W:
    """Shrink ``box`` and every descendant to ``pt`` (preserving weight); returns it.

    Must set the font on every child explicitly — with the app stylesheet active,
    a bare ``box.setFont`` does not propagate to descendants.
    """
    tiny(box, pt)
    for child in box.findChildren(QWidget):
        font = child.font()
        font.setPointSize(pt)
        child.setFont(font)
    return box


def tiny_title[G: QGroupBox](box: G) -> G:
    """Shrink only ``box``'s *title*, keeping its contents at the base size.

    Qt paints the title in the box's own font, so we pin the direct contents to
    base size (an explicit font wins over the inherited one) and then shrink the
    box font — which now only affects the title. Nested group boxes are skipped:
    they manage their own explicit fonts. Call after the box is populated.
    """
    for child in box.findChildren(QWidget):
        if isinstance(child, QGroupBox) or _within_nested_group_box(child, box):
            continue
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

    Matches the MATLAB reference, where these dropdowns are a bare label directly
    above a flat ``popupmenu``, not a bordered ``uipanel``. Returns the container
    and the combo so callers can wire the combo without a dynamic attribute.
    """
    box = QWidget()
    # Fixed vertical policy so the caption+combo stay tight in a tall row instead
    # of the label growing and floating its text away from the combo.
    box.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    caption = tiny(QLabel(title))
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


def lead_label(name: str, *, show_xcorr: bool = False) -> tuple[QWidget, QLabel | None]:
    """Left ``<name>`` / ``mV`` (+ optional ``X-Corr: 0.000``) block for a lead row.

    Shared by the rhythm and median panels; ``show_xcorr`` adds the median panel's
    per-lead correlation readout. Returns the block and the X-Corr value label
    (``None`` when omitted).
    """
    block = QWidget()
    layout = QVBoxLayout(block)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    layout.addStretch(1)
    title = set_bold(QLabel(name))
    title.setAlignment(Qt.AlignmentFlag.AlignHCenter)
    tiny(title, LEAD_LABEL_FONT_PT)
    unit = tiny(QLabel("mV"), SMALL_FONT_PT)
    unit.setAlignment(Qt.AlignmentFlag.AlignHCenter)
    layout.addWidget(title)
    layout.addWidget(unit)

    xcorr_value: QLabel | None = None
    if show_xcorr:
        caption = tiny(QLabel("X-Corr:"))
        caption.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        xcorr_value = tiny(QLabel("0.000"))
        xcorr_value.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(caption)
        layout.addWidget(xcorr_value)
    layout.addStretch(1)
    # Shared width so both panels' chart columns line up.
    block.setFixedWidth(LEAD_LABEL_COL_WIDTH)
    return block, xcorr_value


def labeled_value(caption: str, value: str = "0") -> tuple[QWidget, QLabel]:
    """A ``caption   value`` readout row; returns ``(row, value_label)``.

    The caption sits left, the value right-aligned across a stretch — the layout the
    VCG-Speed and VCG-Morphology readout panels repeat ~22 times. Both are tiny. The
    value label is returned (not stashed) so the page can register it in its own
    ``readouts`` dict for a later phase (D3/E) to fill — the same "return the
    fillable label" idiom as :func:`lead_label` and ``AnnotationPanel.stat_labels``.
    Inert here.
    """
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(4)
    caption_label = tiny(QLabel(caption))
    value_label = tiny(QLabel(value))
    right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
    value_label.setAlignment(right)
    layout.addWidget(caption_label)
    layout.addStretch(1)
    layout.addWidget(value_label)
    return row, value_label


def plot_placeholder(min_height: int = LEAD_PLOT_MIN_HEIGHT) -> QFrame:
    """An empty, sunken, base-colored frame standing in for a plot canvas.

    Stages B1/D1 replace these with the real themed canvas; keeping the plot
    region a swappable child means the surrounding controls never move.
    """
    frame = QFrame()
    frame.setObjectName("plotPlaceholder")
    frame.setFrameShape(QFrame.Shape.StyledPanel)
    frame.setFrameShadow(QFrame.Shadow.Sunken)
    frame.setMinimumHeight(min_height)
    # Follow the palette's Base role so the "empty plot" tracks the theme toggle.
    frame.setAutoFillBackground(True)
    frame.setBackgroundRole(QPalette.ColorRole.Base)
    return frame


def css_rgb(color: RGB) -> str:
    """Convert a 0..1 :data:`~braveheart.gui.theme.RGB` triplet to a CSS ``rgb()``."""
    r, g, b = (int(round(c * 255)) for c in color)
    return f"rgb({r},{g},{b})"
