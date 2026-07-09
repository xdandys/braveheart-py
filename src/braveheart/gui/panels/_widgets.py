"""Small shared widget factories for the Section panels.

Titled dropdowns, labelled numeric edits, the sunken "empty plot" placeholder,
the lead-name label block, and a few font/size helpers. Pure view scaffolding —
nothing here computes.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QGroupBox,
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
    Theme,
    palette_for,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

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


#: One ``caption  value`` cell in a :func:`value_grid`: ``(tag, caption, value)``.
Cell = tuple[str, str, str]

#: Extra left padding on the caption of every cell after the first in a multi-cell
#: :func:`value_grid` row, so adjacent column-pairs read as distinct columns rather than
#: running together at the base 6 px spacing.
_MULTI_COL_GAP = 32


def value_grid(
    rows: Sequence[Sequence[Cell | None]],
    *,
    colors: str | Sequence[str | None | Sequence[str | None]] | None = None,
    value_align: Literal["right", "left"] = "right",
) -> tuple[QWidget, dict[str, QLabel], list[tuple[QLabel, str]]]:
    """An aligned grid of ``caption  value`` cells — 1..N column-pairs per row.

    ``rows`` is a list of rows, each a list of :data:`Cell` s (``None`` skips a cell).
    Cell *i* occupies two grid columns: caption at ``2*i``, value at ``2*i+1``. Columns
    are shared across rows, so values line up vertically — the VCG-Morphology
    (single-column) and VCG-Speed (two-column) readout panels, and later the ~90-value
    VCG-Calculations grid, all build from this. Both caption and value are :func:`tiny`.

    ``value_align="right"`` stretches the value columns so each value sits at the grid's
    right edge (single-cell rows — the old ``labeled_value`` look). ``"left"`` keeps
    cells content-sized with a trailing stretch column, so multi-cell rows pack left
    while their value columns still align.

    ``colors`` names a :class:`~braveheart.gui.theme.Palette` field applied to a row's
    caption+value set — one name for every row, one per row, or (for mixed rows like the
    orange-3D/black-Frontal QRST-Angle grid) a per-*cell* sequence in that row's slot
    (``None`` = default black). Coloring itself is deferred to :func:`recolor_labels`
    (kept theme-agnostic here); the third return value is the flat
    ``[(label, field), …]`` list of caption **and** value labels to recolor, which the
    page stores for ``retheme()``.

    Returns ``(grid_widget, {tag: value_label}, colored)``.
    """
    holder = QWidget()
    grid = QGridLayout(holder)
    grid.setContentsMargins(6, 2, 6, 4)
    grid.setHorizontalSpacing(6)
    grid.setVerticalSpacing(2)

    # Normalise `colors` to one entry per row; each entry is a field, None, or (for a
    # mixed row) a per-cell sequence of fields/None.
    if colors is None or isinstance(colors, str):
        fields: list[str | None | Sequence[str | None]] = [colors] * len(rows)
    else:
        fields = list(colors)

    right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
    readouts: dict[str, QLabel] = {}
    colored: list[tuple[QLabel, str]] = []
    max_cols = 0

    for r, cells in enumerate(rows):
        row_spec = fields[r]
        for i, cell in enumerate(cells):
            if cell is None:
                continue
            # A sequence in this row's slot colors per cell; a str/None colors the row.
            if isinstance(row_spec, str) or row_spec is None:
                field = row_spec
            else:
                field = row_spec[i] if i < len(row_spec) else None
            tag, caption, value = cell
            caption_label = set_bold(tiny(QLabel(caption)))
            if i > 0:  # separate this column-pair from the one on its left
                caption_label.setContentsMargins(_MULTI_COL_GAP, 0, 0, 0)
            value_label = tiny(QLabel(value))
            value_label.setAlignment(right)
            grid.addWidget(caption_label, r, 2 * i)
            grid.addWidget(value_label, r, 2 * i + 1)
            readouts[tag] = value_label
            if field is not None:
                colored.append((caption_label, field))
                colored.append((value_label, field))
            max_cols = max(max_cols, 2 * i + 2)

    if value_align == "right":
        for c in range(1, max_cols, 2):  # stretch each value column to the right edge
            grid.setColumnStretch(c, 1)
    else:  # pack cells left, absorb the slack in a trailing column
        grid.setColumnStretch(max_cols, 1)
    return holder, readouts, colored


def recolor_labels(pairs: Iterable[tuple[QLabel, str]], theme: Theme) -> None:
    """Repaint each label's foreground from its ``Palette`` field — the shared
    ``retheme()`` body for the readout pages. ``color:``-only keeps the :func:`tiny`
    font; mirrors ``BeatEditor.retheme`` for the theme-variant (blue) labels.
    """
    palette = palette_for(theme)
    for label, field in pairs:
        label.setStyleSheet(f"color: {css_rgb(getattr(palette, field))};")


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
