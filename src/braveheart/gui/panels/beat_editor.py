"""Section 8 — "Annotated Beats" + "Selected Beat Viewer".

The densest region of the app: the annotated-beat list (``Qon Rpk Qoff Toff``
columns + ``#``/``**`` flags), the zoomed Selected-Beat viewer, and the
Beat-Selection / Shift-Fiducial-Points / Add-Remove control sub-boxes. The Shift
buttons carry their fiducial's color (bold), as in ``braveheart_gui.fig`` — no
separate legend. Selection lands in F1, edits in F2, shifts in F3.

The runtime title becomes ``Annotated Beats (N)`` once beats exist (``calc_plot.m``).
"""

from __future__ import annotations

import math
from functools import partial
from typing import TYPE_CHECKING

import numpy as np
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
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from braveheart.gui.panels._widgets import (
    css_rgb,
    numeric_edit,
    set_bold,
    tiny,
)
from braveheart.gui.plots.selected_beat import SelectedBeatViewer
from braveheart.gui.theme import palette_for

if TYPE_CHECKING:
    from braveheart.core import Beats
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

#: Shift-button column key → internal fiducial name passed to the controller. The
#: Qoff→"S" / Toff→"Tend" mapping is load-bearing (shift_annotations_GUI.m cases).
_SHIFT_PT = {"qon": "Q", "rpk": "R", "qoff": "S", "toff": "Tend"}

#: Individual-mode ±1 nudge → the Beat-Selection textbox column it bumps (0-based
#: [Qon Rpk Qoff Toff]), the F2 textbox the user then commits via Update.
_TEXTBOX_IDX = {"qon": 0, "rpk": 1, "qoff": 2, "toff": 3}

#: The beat-list column header (text171 in the .fig). Monospace so the sample columns
#: line up with it. Single-space gaps keep the far-right column narrow (the fixed
#: 1648 px window budget); the data rows are formatted to match via _COLUMN_WIDTHS.
_LIST_HEADER = "  Qon   Rpk   Qoff  Toff   Flag"

#: Right-aligned field widths for the four fiducial columns, chosen so each column's
#: last digit lands under the last letter of its header above. MATLAB lets `num2str`
#: pick the widths per beat set (beats_to_listbox.m) and has no header to line up with;
#: fixed widths are the §4 cosmetic improvement that the header commits us to.
_COLUMN_WIDTHS = (5, 6, 7, 6)
#: Gap between the Toff column and the Flag column (aligns with the header's "Flag").
_FLAG_GAP = "   "

#: Beat-list flag markers (graph_outliers_pvcs.m appends '  **' then '  #'). NB the
#: PVC mask is inverted when `aps.keep_pvc` is set (Beats.find_pvcs), and MATLAB does
#: not compensate — so `#` reads as "flagged for the Remove button", not "is a PVC".
#: A beat that is both gets `** #` — one space tighter than MATLAB's two, so that even
#: the widest row stays inside the header's width and the list needs no h-scrollbar.
_OUTLIER_MARK = "**"
_PVC_MARK = "#"
_MARK_GAP = " "

_SHIFT_BUTTON_WIDTH = 40
_NUDGE_BUTTON_WIDTH = 22


def _mono_font() -> QFont:
    font = QFont()
    font.setStyleHint(QFont.StyleHint.Monospace)
    font.setFamily("monospace")
    return font


def _sample(value: float) -> str:
    """One fiducial as MATLAB displays it: 1-based, or ``NaN`` when absent.

    ``Beats`` stores fiducials 0-based (``beats.py``); MATLAB's listbox — and this
    port's own ``.anno``/CSV export, which lifts the same fields by +1 — show them
    1-based. The +1 lives here, in the view layer, and nowhere else.
    """
    return "NaN" if math.isnan(value) else str(int(value) + 1)


def _beat_rows(beats: Beats) -> list[str]:
    """The listbox rows for ``beats`` (= ``beats_to_listbox.m`` + the flag suffixes).

    Columns are ``[Qon, Rpk, Qoff, Toff]`` = ``Beats.beatmatrix()``; the flag column
    carries ``**`` for an outlier and ``#`` for a PVC (both, when a beat is both).
    The masks are empty on a ``Beats`` whose flags were never computed, so they are
    length-checked rather than indexed blindly.
    """
    matrix = beats.beatmatrix()
    flagged = beats.length()
    outlier = beats.outlier if beats.outlier.size == flagged else None
    pvc = beats.pvc if beats.pvc.size == flagged else None

    rows = []
    for i, fiducials in enumerate(matrix):
        cells = (
            _sample(value).rjust(width)
            for value, width in zip(fiducials, _COLUMN_WIDTHS, strict=True)
        )
        marks = []
        if outlier is not None and outlier[i]:
            marks.append(_OUTLIER_MARK)
        if pvc is not None and pvc[i]:
            marks.append(_PVC_MARK)
        rows.append("".join(cells) + _FLAG_GAP + _MARK_GAP.join(marks))
    return rows


class BeatEditor(QGroupBox):
    """Section 8: annotated-beat list + selected-beat editor."""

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

        # Refill the list on every Calculate / removal, and empty it whenever the
        # results clear (Load/Reload = clear_beat_listbox_GUI.m).
        controller.state_changed.connect(self.refresh_beats)

        # F1 selection (= activebeats_list_Callback read path). The list drives the
        # controller; the controller's selection_changed drives the textbox + list sync.
        self.beat_list.currentRowChanged.connect(controller.select_beat)
        self.prev_button.clicked.connect(lambda: self._step(-1))
        self.next_button.clicked.connect(lambda: self._step(1))
        controller.selection_changed.connect(self._on_selection_changed)

        # F2 beat editing (= remove/add/update_selectbeat button callbacks). Each
        # mutates the beat set through the controller, which recomputes and re-emits
        # state_changed — refresh_beats then re-fills list/textbox/selection (F1 path).
        self.remove_beat_button.clicked.connect(controller.delete_beat)
        self.add_beat_button.clicked.connect(self._on_add_beat)
        self.update_beat_button.clicked.connect(self._on_update_beat)

        # F5 draggable fiducials: a drag-release in the viewer writes its sample into
        # the matching Beat-Selection textbox column (like the ±1 nudge), which Update
        # then commits — the same drag→textbox→Update decoupling as the nudge.
        self.selected_beat_plot.fiducial_dragged.connect(self._on_fiducial_dragged)

        # F3 shift fiducials (= the *_shift_button / *_plus/minus_button callbacks +
        # shift_median_checkbox). The big buttons always call the controller (which
        # branches on `median`); each ±1 nudge either shifts the median or — in
        # individual mode — bumps the F2 Beat-Selection textbox (committed by Update).
        for key, pt in _SHIFT_PT.items():
            getattr(self, f"{key}_shift_button").clicked.connect(
                partial(self._on_shift, pt)
            )
            getattr(self, f"{key}_minus_button").clicked.connect(
                partial(self._on_nudge, key, pt, -1)
            )
            getattr(self, f"{key}_plus_button").clicked.connect(
                partial(self._on_nudge, key, pt, 1)
            )
        self.shift_median_check.toggled.connect(self._on_median_toggled)
        self._on_median_toggled(self.shift_median_check.isChecked())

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

    def refresh_beats(self) -> None:
        """Sync the beat list + panel title to the current state.

        Ports ``calc_plot.m:25-31`` (fill the listbox, retitle the panel
        ``Annotated Beats (N)``) and, on cleared results, ``clear_beat_listbox_GUI.m``
        (empty list, empty Beat-Selection box, bare title).

        The refill happens with ``beat_list`` signals blocked so ``clear()`` doesn't
        fire a spurious ``currentRowChanged(-1)``; afterwards a single ``setCurrentRow``
        re-selects the surviving beat (clamped) and drives the controller's selection
        path. MATLAB defaults the listbox to beat 1 after Calculate, so an absent or
        invalid selection lands on row 0. The textbox is refilled unconditionally at the
        end, so it stays correct when the index is unchanged but the beats moved.
        """
        beats = self.controller.state.beats
        self.beat_list.blockSignals(True)
        self.beat_list.clear()
        if beats is None:
            self.beat_list.blockSignals(False)
            self.beat_selection_edit.clear()
            self.setTitle("Annotated Beats")
            return
        self.beat_list.addItems(_beat_rows(beats))
        self.beat_list.blockSignals(False)
        self.setTitle(f"Annotated Beats ({beats.length()})")

        # Keep the selection where it was, clamped to the (possibly smaller) beat set —
        # dropping the selected beat lands on the new last beat, not back at row 0.
        sel = self.controller.state.selection
        target = 0 if sel is None else max(0, min(sel, beats.length() - 1))
        # setCurrentRow → currentRowChanged → controller.select_beat.
        self.beat_list.setCurrentRow(target)
        self._fill_selection_textbox()

    # -- selection (F1 = activebeats_list_Callback read path) ------------------

    def _step(self, delta: int) -> None:
        """Prev/Next: nudge the active beat by ``delta`` (the controller clamps)."""
        current = self.controller.state.selection or 0
        self.controller.select_beat(current + delta)

    def _on_selection_changed(self) -> None:
        """Sync the list row + Beat-Selection textbox to ``state.selection``."""
        sel = self.controller.state.selection
        if sel is not None and self.beat_list.currentRow() != sel:
            # Re-entrancy guard: setting the row would re-fire select_beat.
            self.beat_list.blockSignals(True)
            self.beat_list.setCurrentRow(sel)
            self.beat_list.blockSignals(False)
        self._fill_selection_textbox()

    def _fill_selection_textbox(self) -> None:
        """Write the selected beat's 1-based ``[Qon Rpk Qoff Toff]`` to the textbox."""
        state = self.controller.state
        beats = state.beats
        sel = state.selection
        if beats is None or sel is None or not (0 <= sel < beats.length()):
            self.beat_selection_edit.clear()
            return
        row = beats.beatmatrix()[sel]
        self.beat_selection_edit.setText(" ".join(_sample(value) for value in row))

    # -- beat editing (F2 = add/update button callbacks) -----------------------

    def _parse_selection_textbox(self) -> np.ndarray | None:
        """The textbox as a 0-based ``[Q QRS S Tend]`` array, or ``None`` if malformed.

        The box shows 1-based samples (the ``_sample`` +1 convention); the −1 back to
        0-based ``Beats`` coordinates lives here, in the view, and nowhere else.
        Malformed input (not four numbers, = MATLAB's ``str2num`` returning ``[]``)
        warns and returns ``None`` so the caller aborts. ``NaN`` is an accepted Tend.
        """
        tokens = self.beat_selection_edit.text().split()
        try:
            values = np.array([float(t) for t in tokens], dtype=float)
        except ValueError:
            values = np.array([], dtype=float)
        if values.size != 4:
            QMessageBox.warning(
                self,
                "Invalid beat",
                "Enter exactly four numbers: Qon Rpk Qoff Toff.",
            )
            return None
        return values - 1.0  # 1-based display -> 0-based Beats

    def _on_add_beat(self) -> None:
        """Add a beat from the textbox (= ``add_newbeat_button_Callback``)."""
        newbeat = self._parse_selection_textbox()
        if newbeat is not None:
            self.controller.add_beat(newbeat)

    def _on_update_beat(self) -> None:
        """Replace the selected beat from the textbox (= update_selectbeat_button)."""
        newbeat = self._parse_selection_textbox()
        if newbeat is not None:
            self.controller.update_beat(newbeat)

    # -- shift fiducials (F3 = *_shift_button / *_plus/minus_button callbacks) --

    def _shift_amount(self) -> int | None:
        """The Shift-amount textbox as a signed integer, or ``None`` if empty/malformed.

        MATLAB reads it with ``str2num`` (any number); shifts are whole samples, so the
        value is rounded to an int. A blank or non-numeric box aborts the shift.
        """
        text = self.shift_edit.text().strip()
        try:
            return int(round(float(text)))
        except ValueError:
            return None

    def _on_shift(self, pt: str) -> None:
        """Shift-by-N button: move ``pt`` by the textbox amount in the current mode."""
        shift = self._shift_amount()
        if shift is None:
            return
        self.controller.shift_fiducial(
            pt, shift, median=self.shift_median_check.isChecked()
        )

    def _on_nudge(self, key: str, pt: str, delta: int) -> None:
        """±1 nudge: shift the median in median mode; else bump the textbox (F2).

        In individual mode the nudge is deliberately view-only — it edits the
        Beat-Selection textbox that the F2 Update button commits (the drag→textbox→
        Update decoupling F5 also relies on), never the beat set directly.
        """
        if self.shift_median_check.isChecked():
            self.controller.shift_fiducial(pt, delta, median=True)
        else:
            self._nudge_textbox(key, delta)

    def _set_textbox_column(self, idx: int, value: int) -> None:
        """Write ``value`` (1-based sample) into textbox column ``idx``, clamped.

        The box shows 1-based samples, so the clamp floor is 1 and the ceiling is the
        signal length (``len(VM)``). A no-op if the box is not four valid numbers.
        Shared by the ±1 nudge (F3) and the drag write-back (F5).
        """
        tokens = self.beat_selection_edit.text().split()
        try:
            values = [int(round(float(t))) for t in tokens]
        except ValueError:
            return
        if len(values) != 4:
            return
        vcg = self.controller.state.vcg
        hi = len(vcg.VM) if vcg is not None else value
        values[idx] = min(max(value, 1), hi)
        self.beat_selection_edit.setText(" ".join(str(v) for v in values))

    def _nudge_textbox(self, key: str, delta: int) -> None:
        """Bump one Beat-Selection textbox column by ``delta``, clamped to ``[1, len]``.

        Ports the individual-mode branch of ``qon_plus_button_Callback`` et al. A no-op
        if the box is not four valid numbers.
        """
        tokens = self.beat_selection_edit.text().split()
        try:
            values = [int(round(float(t))) for t in tokens]
        except ValueError:
            return
        if len(values) != 4:
            return
        idx = _TEXTBOX_IDX[key]
        self._set_textbox_column(idx, values[idx] + delta)

    def _on_fiducial_dragged(self, key: str, sample: int) -> None:
        """Write a dragged fiducial (F5) into its textbox column (= ``update_drag_*``).

        ``sample`` is the viewer's snapped 0-based position; the box is 1-based, so the
        +1 view convention (``_sample``) applies here. The drag stages the value only —
        the F2 Update button commits + recomputes (``draggable.m`` decoupling).
        """
        self._set_textbox_column(_TEXTBOX_IDX[key], sample + 1)

    def _on_median_toggled(self, checked: bool) -> None:  # noqa: FBT001
        """Disable the R-peak shift controls in median mode (= shift_median_checkbox).

        R-peak cannot be shifted on the median beat, so its named + ±1 buttons are
        greyed while Median is checked and re-enabled for individual editing.
        """
        for name in ("rpk_shift_button", "rpk_minus_button", "rpk_plus_button"):
            getattr(self, name).setEnabled(not checked)

    # -- Selected Beat Viewer --------------------------------------------------

    def _build_selected_viewer(self) -> QWidget:
        holder = QWidget()
        layout = QVBoxLayout(holder)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        caption = set_bold(QLabel("Selected Beat Viewer"))
        caption.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.selected_beat_plot = SelectedBeatViewer(self.controller)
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
        self.rpk_minus_button, self.rpk_plus_button = self._nudge_pair()
        self.qoff_minus_button, self.qoff_plus_button = self._nudge_pair()
        self.toff_minus_button, self.toff_plus_button = self._nudge_pair()
        columns = (
            ("qon", self.qon_shift_button, self.qon_minus_button, self.qon_plus_button),
            (
                "rpk",
                self.rpk_shift_button,
                self.rpk_minus_button,
                self.rpk_plus_button,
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
        box = QGroupBox("Add/Remove Selected Beats")
        row = QHBoxLayout(box)
        row.setContentsMargins(4, 2, 4, 3)
        row.setSpacing(4)
        self.remove_beat_button = set_bold(QPushButton("Remove Beat"))
        self.add_beat_button = QPushButton("Add Beat")
        row.addWidget(self.remove_beat_button, stretch=1)
        row.addWidget(self.add_beat_button, stretch=1)
        return set_bold(box)


__all__ = ["BeatEditor"]
