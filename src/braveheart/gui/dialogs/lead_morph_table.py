"""Lead Morphology values table (``PORTING-GUI.md`` G4).

Port of ``lead_morph_uitable.m``: a 16-lead × 14-metric table of the
:class:`~braveheart.metrics.lead_morphology.LeadMorphology` values. MATLAB renders it
as a ``uitable``; the port uses a native read-only ``QTableWidget`` (selectable /
copyable) in its own window — a data table is not a plot, so it carries no Save-.png /
Pop-Out chart contract.

Pure view logic — every cell is read from ``state.lead_morph`` (with the VCG-row
area/SVG cells sourced from ``state.geh``, exactly as ``lead_morph_uitable.m:120-134``
does, since :class:`LeadMorphology` holds no VCG areas). Rendered once at construction
(a snapshot); it does not subscribe to ``state_changed``.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QMenu,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

if TYPE_CHECKING:
    from braveheart.gui.controller import Controller

#: Row order — the augmented leads run avR, avL, avF here (lead_morph_uitable.m:47),
#: which differs from the figure's avF, avL, avR order. L1/L2/L3 are the field
#: prefixes for I/II/III.
_ROWS: tuple[str, ...] = (
    "L1", "L2", "L3", "avR", "avL", "avF",
    "V1", "V2", "V3", "V4", "V5", "V6",
    "X", "Y", "Z", "VM",
)  # fmt: skip

#: (column header, LeadMorphology field suffix) in table order (uitable.m:50).
_COLUMNS: tuple[tuple[str, str], ...] = (
    ("r_wave (mV)", "r_wave"),
    ("r_wave_loc (ms)", "r_wave_loc"),
    ("s_wave (mV)", "s_wave"),
    ("s_wave_loc (ms)", "s_wave_loc"),
    ("rs_wave (mV)", "rs_wave"),
    ("rs_ratio", "rs_ratio"),
    ("sr_ratio", "sr_ratio"),
    ("t_max (mV)", "t_max"),
    ("t_max_loc (ms)", "t_max_loc"),
    ("qrs_area (mV•ms)", "qrs_area"),
    ("t_area (mV•ms)", "t_area"),
    ("qrst_area (mV•ms)", "qrst_area"),
    ("jpt (mV)", "jpt"),
    ("jpt60 (mV)", "jpt60"),
)

#: The three time columns render at 1 decimal; every other numeric cell at 3
#: (lead_morph_uitable.m:88-106).
_TIME_FIELDS = frozenset({"r_wave_loc", "s_wave_loc", "t_max_loc"})

#: VCG rows → (QRS-area, T-area, QRST-area) cells pulled from GEH (uitable.m:120-134).
#: For X/Y/Z the QRST-area cell is the SVG component (svg_x/y/z), matching MATLAB.
_GEH_VCG_AREAS: dict[str, tuple[str, str, str]] = {
    "X": ("XQ_area", "XT_area", "svg_x"),
    "Y": ("YQ_area", "YT_area", "svg_y"),
    "Z": ("ZQ_area", "ZT_area", "svg_z"),
}

_PREFERRED_SIZE = (1500, 440)


class LeadMorphTableDialog(QWidget):
    """A read-only 16×14 Lead Morphology values table in its own window."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.WindowType.Window)
        self.controller = controller
        state = controller.state
        stem = Path(state.filename or "figure").stem
        self.setWindowTitle(f"{stem} — Lead Morphology Data Table")
        self.resize(*_PREFERRED_SIZE)

        layout = QVBoxLayout(self)
        title = QLabel(f"Median Beat Morphology Data Table - {stem}")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        font = title.font()
        font.setBold(True)
        font.setPointSize(font.pointSize() + 3)
        title.setFont(font)
        layout.addWidget(title)

        self.table = QTableWidget(len(_ROWS), 1 + len(_COLUMNS), self)
        self.table.setHorizontalHeaderLabels(
            ["Lead", *(header for header, _ in _COLUMNS)]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        layout.addWidget(self.table)

        self._populate()
        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )

        # Multi-cell copy: Qt's default Ctrl+C only grabs the current cell, so wire a
        # proper range-copy shortcut + a right-click "Copy to clipboard as CSV" menu.
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_menu)
        self._copy_shortcut = QShortcut(QKeySequence.StandardKey.Copy, self.table)
        self._copy_shortcut.activated.connect(self._copy_selection)

    # -- copy support ----------------------------------------------------------

    def _show_menu(self, pos: QPoint) -> None:
        menu = QMenu(self.table)
        menu.addAction("Copy Selection (CSV)", self._copy_selection)
        menu.addAction("Copy to clipboard as CSV", self._copy_all_csv)
        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _copy_selection(self) -> None:
        """Copy the selected cells as CSV (no header)."""
        ranges = self.table.selectedRanges()
        if not ranges:
            return
        rows = sorted({r for rng in ranges for r in _rng_rows(rng)})
        cols = sorted({c for rng in ranges for c in _rng_cols(rng)})
        grid = [[self._cell(r, c) for c in cols] for r in rows]
        QGuiApplication.clipboard().setText(_to_csv(grid))

    def _copy_all_csv(self) -> None:
        """Copy the whole table as CSV, including the column header row."""
        header = ["Lead", *(title for title, _ in _COLUMNS)]
        grid = [header]
        grid += [
            [self._cell(r, c) for c in range(self.table.columnCount())]
            for r in range(self.table.rowCount())
        ]
        QGuiApplication.clipboard().setText(_to_csv(grid))

    def _cell(self, row: int, col: int) -> str:
        item = self.table.item(row, col)
        return item.text() if item is not None else ""

    def _populate(self) -> None:
        state = self.controller.state
        lead_morph = state.lead_morph
        geh = state.geh
        for row, lead in enumerate(_ROWS):
            self._set_cell(row, 0, lead)
            for col, (_, field) in enumerate(_COLUMNS, start=1):
                value = _get(lead_morph, f"{lead}_{field}")
                self._set_cell(row, col, _format(value, field))

        # Overwrite the VCG rows' area/SVG cells from GEH (columns 10-12, 1-based
        # here 0-based +1 for the Lead col → indices 10, 11, 12).
        if geh is not None:
            for lead, fields in _GEH_VCG_AREAS.items():
                row = _ROWS.index(lead)
                for offset, geh_field in enumerate(fields):
                    self._set_cell(row, 10 + offset, _fmt3(_get(geh, geh_field)))
            vm_row = _ROWS.index("VM")
            vmq = _get(geh, "VMQ_area")
            vmt = _get(geh, "VMT_area")
            self._set_cell(vm_row, 10, _fmt3(vmq))
            self._set_cell(vm_row, 11, _fmt3(vmt))
            self._set_cell(vm_row, 12, _fmt3(vmq + vmt))

    def _set_cell(self, row: int, col: int, text: str) -> None:
        item = QTableWidgetItem(text)
        if col != 0:
            item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
        self.table.setItem(row, col, item)


def _rng_rows(rng: object) -> range:
    return range(rng.topRow(), rng.bottomRow() + 1)  # type: ignore[attr-defined]


def _rng_cols(rng: object) -> range:
    return range(rng.leftColumn(), rng.rightColumn() + 1)  # type: ignore[attr-defined]


def _to_csv(grid: list[list[str]]) -> str:
    """Render a grid of strings as CSV (quoting only cells that need it)."""
    return "\n".join(",".join(_csv_escape(cell) for cell in row) for row in grid)


def _csv_escape(text: str) -> str:
    if any(ch in text for ch in ',"\n'):
        return '"' + text.replace('"', '""') + '"'
    return text


def _get(obj: object, name: str) -> float:
    """A missing field (VCG leads have no ``*_qrs_area``) reads as NaN."""
    return float(getattr(obj, name, float("nan")))


def _format(value: float, field: str) -> str:
    """Match ``lead_morph_uitable.m``: NaN → ``N/A``, time cols 1 dp, else 3 dp."""
    if math.isnan(value):
        return "N/A"
    return f"{value:.1f}" if field in _TIME_FIELDS else f"{value:.3f}"


def _fmt3(value: float) -> str:
    return "N/A" if math.isnan(value) else f"{value:.3f}"


__all__ = ["LeadMorphTableDialog"]
