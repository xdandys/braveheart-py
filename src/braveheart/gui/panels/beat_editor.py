"""Section 8 — "Annotated Beats" + "Selected Beat Viewer".

Stage A3a is the static shell for the densest region of the app: the annotated-beat
list (``Qon Rpk Qoff Toff`` columns + ``#``/``**`` flags, filled in D2), the
zoomed Selected-Beat viewer (a plot placeholder), and the Beat-Selection /
Shift-Fiducial-Points / Add-Remove control sub-boxes. The Shift buttons carry their
fiducial's color (bold), as in ``braveheart_gui.fig`` — no separate legend. All
inert — selection lands in F1, edits in F2, shifts in F3.

The runtime title becomes ``Annotated Beats (N)`` once beats exist (``calc_plot.m``);
static here it is just ``Annotated Beats``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QCheckBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from braveheart.gui.panels._widgets import (
    css_rgb,
    numeric_edit,
    plot_placeholder,
    set_bold,
    tiny,
)
from braveheart.gui.theme import palette_for

if TYPE_CHECKING:
    from braveheart.gui.controller import Controller

#: Shift-button text color = its fiducial's color, keyed by palette field
#: (braveheart_gui.fig: bold + colored Qon/Rpk/Qoff/Toff shift + -1/+1 buttons —
#: MATLAB's substitute for a legend). Qon/Qoff are theme-variant, so re-applied on
#: theme change; Rpk green / Toff red are shared.
_FIDUCIAL_COLOR = {
    "qon": "vert_lines",
    "rpk": "fiducial_rpk",
    "qoff": "blue_text",
    "toff": "fiducial_toff",
}

#: The beat-list column header (text171 in the .fig). Monospace so the num2str
#: sample columns line up with it once D2 fills the list. Single-space gaps keep the
#: far-right column narrow (the fixed 1648 px window budget); D2 formats the data
#: rows to match this header when it fills the list.
_LIST_HEADER = "  Qon   Rpk   Qoff  Toff   Flag"

_SHIFT_BUTTON_WIDTH = 40
_NUDGE_BUTTON_WIDTH = 22


def _mono_font() -> QFont:
    font = QFont()
    font.setStyleHint(QFont.StyleHint.Monospace)
    font.setFamily("monospace")
    return font


class BeatEditor(QGroupBox):
    """Section 8: annotated-beat list + selected-beat editor (A3a shell)."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__("Annotated Beats", parent)
        set_bold(self)
        self.controller = controller

        body = QVBoxLayout(self)
        body.setContentsMargins(4, 2, 4, 2)
        body.setSpacing(4)

        body.addWidget(self._build_beat_list(), stretch=1)
        body.addWidget(self._build_selected_viewer(), stretch=1)
        body.addWidget(self._build_beat_selection())
        body.addWidget(self._build_shift_fiducial())
        body.addWidget(self._build_add_remove())
        self.retheme()

    # -- annotated-beat list ---------------------------------------------------

    def _build_beat_list(self) -> QWidget:
        holder = QWidget()
        layout = QVBoxLayout(holder)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(1)
        self.beat_list_header = QLabel(_LIST_HEADER)
        self.beat_list_header.setFont(_mono_font())
        set_bold(self.beat_list_header)
        tiny(self.beat_list_header)  # shrink after the mono font reset the point size
        self.beat_list = QListWidget()  # populated in D2
        self.beat_list.setFont(_mono_font())
        self.beat_list.setMinimumHeight(120)
        # Qt gives item views a fixed ~256 px preferred width regardless of content,
        # which would drive the whole far-right column too wide for the fixed window.
        # AdjustToContents lets the (empty→short) list size to its rows instead; the
        # column stretch still expands it to fill the available width.
        self.beat_list.setSizeAdjustPolicy(
            QAbstractScrollArea.SizeAdjustPolicy.AdjustToContents
        )
        layout.addWidget(self.beat_list_header)
        layout.addWidget(self.beat_list, stretch=1)
        return holder

    # -- Selected Beat Viewer --------------------------------------------------

    def _build_selected_viewer(self) -> QWidget:
        holder = QWidget()
        layout = QVBoxLayout(holder)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        caption = set_bold(QLabel("Selected Beat Viewer"))
        caption.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.selected_beat_plot = plot_placeholder()  # real canvas in F1
        layout.addWidget(caption)
        layout.addWidget(self.selected_beat_plot, stretch=1)
        return holder

    # -- Beat Selection --------------------------------------------------------

    def _build_beat_selection(self) -> QGroupBox:
        box = QGroupBox("Beat Selection")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(4, 2, 4, 3)
        layout.setSpacing(4)
        self.beat_selection_edit = QLineEdit()  # shows [Qon Rpk Qoff Toff] in F1
        layout.addWidget(self.beat_selection_edit)
        row = QHBoxLayout()
        row.setSpacing(4)
        self.update_beat_button = set_bold(QPushButton("Update Beat"))
        self.prev_button = QPushButton("Prev")
        self.next_button = QPushButton("Next")
        row.addWidget(self.update_beat_button, stretch=1)
        row.addWidget(self.prev_button)
        row.addWidget(self.next_button)
        layout.addLayout(row)
        return set_bold(box)

    # -- Shift Fiducial Points -------------------------------------------------

    def _build_shift_fiducial(self) -> QGroupBox:
        box = QGroupBox("Shift Fiducial Points")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(4, 2, 4, 3)
        layout.setSpacing(4)

        # Top row: shift amount + Median toggle.
        top = QHBoxLayout()
        top.setSpacing(4)
        self.shift_edit = numeric_edit("")
        top.addWidget(self.shift_edit)
        top.addWidget(QLabel("+/- # Samples"))
        top.addStretch(1)
        top.addWidget(set_bold(QLabel("Median")))
        self.shift_median_check = QCheckBox()
        self.shift_median_check.setChecked(True)
        top.addWidget(self.shift_median_check)
        layout.addLayout(top)

        # 4 columns (Qon/Rpk/Qoff/Toff): a named shift button over a -1/+1 pair.
        grid = QGridLayout()
        grid.setHorizontalSpacing(2)
        grid.setVerticalSpacing(2)
        self.qon_shift_button = QPushButton("Qon")
        self.rpk_shift_button = QPushButton("Rpk")
        self.qoff_shift_button = QPushButton("Qoff")
        self.toff_shift_button = QPushButton("Toff")
        self.qon_minus_button, self.qon_plus_button = self._nudge_pair()
        self.rpeak_minus_button, self.rpeak_plus_button = self._nudge_pair()
        self.qoff_minus_button, self.qoff_plus_button = self._nudge_pair()
        self.toff_minus_button, self.toff_plus_button = self._nudge_pair()
        columns = (
            ("qon", self.qon_shift_button, self.qon_minus_button, self.qon_plus_button),
            (
                "rpk",
                self.rpk_shift_button,
                self.rpeak_minus_button,
                self.rpeak_plus_button,
            ),
            (
                "qoff",
                self.qoff_shift_button,
                self.qoff_minus_button,
                self.qoff_plus_button,
            ),
            (
                "toff",
                self.toff_shift_button,
                self.toff_minus_button,
                self.toff_plus_button,
            ),
        )
        # button -> palette field, so retheme() can recolor the theme-variant ones.
        self._fiducial_buttons: dict[QPushButton, str] = {}
        for col, (key, named, minus, plus) in enumerate(columns):
            named.setMaximumWidth(_SHIFT_BUTTON_WIDTH)
            grid.addWidget(named, 0, col, Qt.AlignmentFlag.AlignHCenter)
            pair = QHBoxLayout()
            pair.setContentsMargins(0, 0, 0, 0)
            pair.setSpacing(0)
            pair.addWidget(minus)
            pair.addWidget(plus)
            grid.addLayout(pair, 1, col)
            grid.setColumnStretch(col, 1)
            for b in (named, minus, plus):
                self._fiducial_buttons[b] = _FIDUCIAL_COLOR[key]
        layout.addLayout(grid)
        return set_bold(box)

    def retheme(self) -> None:
        """Color each fiducial button's text with its fiducial's palette color, bold."""
        palette = palette_for(self.controller.state.theme)
        for button, field in self._fiducial_buttons.items():
            color = css_rgb(getattr(palette, field))
            button.setStyleSheet(f"color: {color}; font-weight: bold;")

    @staticmethod
    def _nudge_pair() -> tuple[QPushButton, QPushButton]:
        minus = QPushButton("-1")
        plus = QPushButton("+1")
        for b in (minus, plus):
            b.setMaximumWidth(_NUDGE_BUTTON_WIDTH)
        return minus, plus

    # -- Add/Remove Selected Beats ---------------------------------------------

    def _build_add_remove(self) -> QGroupBox:
        box = set_bold(QGroupBox("Add/Remove Selected Beats"))
        row = QHBoxLayout(box)
        row.setContentsMargins(4, 2, 4, 3)
        row.setSpacing(4)
        self.remove_beat_button = set_bold(QPushButton("Remove Beat"))
        self.add_beat_button = QPushButton("Add Beat")
        row.addWidget(self.remove_beat_button, stretch=1)
        row.addWidget(self.add_beat_button, stretch=1)
        return box


__all__ = ["BeatEditor"]
