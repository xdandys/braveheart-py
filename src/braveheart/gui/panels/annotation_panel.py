"""Section 3 — "Fiducial Point Detection & Annotation".

Stage A2 is the static shell: the ECG Search Parameters box (Auto-Width + the four
width fields, the Tend-Method / Beat-Alignment / Preset dropdowns, the
Calculate/Reset/Import buttons and Debug/All-Auto/Parameter-Info controls), the
Fiducial Point Statistics 3x4 table (zeros), the Zero-Reference / VCG-Origin
dropdowns, the Export-Annotations box, and the Median-Beat-Annotation dropdown.
All inert — Calculate is wired in Phase D1, the ``Annoparams`` round-trip in C1.

Dropdown option lists are transcribed from ``braveheart_gui.fig`` +
``push_guiparams.m`` (the load-bearing enum order). **C1 hand-off:** ``params.py``
owns the widget↔``Annoparams`` marshalling and should reuse these constants.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from braveheart.gui import resources
from braveheart.gui.panels._widgets import (
    PRIMARY_BUTTON_HEIGHT,
    numeric_edit,
    set_bold,
    tiny,
    tiny_title,
    titled_combo,
)

if TYPE_CHECKING:
    from braveheart.gui.controller import Controller

# -- dropdown option lists (MATLAB parity; see module docstring) ----------------
TEND_METHODS = ["Energy", "Tangent", "Baseline"]
ALIGN_METHODS = ["CoV", "Rpeak"]
#: zero_ref_list; default = index 3 ("Zero Baseline").
ZERO_REF = ["T End", "QRS Onset", "Avg T End & QRS Onset", "Zero Baseline"]
#: vcg_origin_list; default = index 2 ("(0,0,0) / Zero Baseline").
VCG_ORIGIN = ["Avg T End & QRS Onset", "T End", "(0,0,0) / Zero Baseline"]
#: medianreanno_popup; 1=NNetV2, 2=NNet, 3=Std (default NNetV2).
MEDIAN_ANNO = ["NNetV2", "NNet", "Std"]

_STAT_ROWS = ("QRS Duration (ms)", "JT Interval (ms)", "QT Interval (ms)")
_STAT_COLS = ("Med", "Min", "Max", "IQR")


class AnnotationPanel(QGroupBox):
    """Section 3: fiducial detection / annotation controls (A2 shell)."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__("Fiducial Point Detection && Annotation", parent)
        set_bold(self)
        self.controller = controller

        body = QHBoxLayout(self)
        body.setContentsMargins(6, 2, 6, 2)
        body.setSpacing(4)
        body.addWidget(self._build_search_params(), stretch=1)

        right = QVBoxLayout()
        right.setSpacing(5)
        right.addWidget(self._build_statistics())
        area_row = QHBoxLayout()
        zero_box, self.zero_ref_combo = titled_combo(
            "Zero Reference for Area Calcs", ZERO_REF, current_index=3
        )
        origin_box, self.vcg_origin_combo = titled_combo(
            "VCG Origin", VCG_ORIGIN, current_index=2
        )
        area_row.addWidget(zero_box)
        area_row.addWidget(origin_box)
        right.addLayout(area_row)

        export_row = QHBoxLayout()
        export_row.addWidget(self._build_export())
        anno_box, self.median_anno_combo = titled_combo(
            "Median Beat Annotation", MEDIAN_ANNO
        )
        export_row.addWidget(anno_box)
        right.addLayout(export_row)
        body.addLayout(right)

    # -- ECG Search Parameters -------------------------------------------------

    def _build_search_params(self) -> QGroupBox:
        box = QGroupBox("ECG Search Parameters")
        layout = QHBoxLayout(box)
        layout.setContentsMargins(6, 2, 6, 2)

        # Left: Auto-Width + the four width fields.
        fields = QGridLayout()
        fields.setHorizontalSpacing(6)
        fields.setVerticalSpacing(6)
        rpeak_header = QLabel("% Rpeak")
        rpeak_header.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        fields.addWidget(rpeak_header, 0, 1)

        # Captions are right-aligned so each edit box sits directly beside its
        # caption (matching the reference), instead of a left-aligned label with a
        # wide gap before a far-right edit column. Edits stay left-aligned in col 1.
        cap_align = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        edit_align = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        self.auto_width_check = QCheckBox("Auto Width")
        self.auto_width_check.setChecked(True)
        self.auto_width_edit = numeric_edit("20")
        fields.addWidget(self.auto_width_check, 1, 0, cap_align)
        fields.addWidget(self.auto_width_edit, 1, 1, edit_align)

        self.qr_width_edit = numeric_edit("100")
        self.rs_width_edit = numeric_edit("100")
        self.st_start_edit = numeric_edit("100")
        self.st_end_edit = numeric_edit("45")
        for r, (label, edit) in enumerate(
            (
                ("QR Width (ms):", self.qr_width_edit),
                ("RS Width (ms):", self.rs_width_edit),
                ("ST Start (ms):", self.st_start_edit),
                ("ST End (%RR):", self.st_end_edit),
            ),
            start=2,
        ):
            fields.addWidget(QLabel(label), r, 0, cap_align)
            fields.addWidget(edit, r, 1, edit_align)
        # Collect slack in a trailing spacer row so the fields top-pack and the
        # "% Rpeak" header hugs the Auto-Width edit directly beneath it (otherwise
        # Qt spreads the six rows across the taller neighbouring columns' height).
        fields.setRowStretch(fields.rowCount(), 1)
        layout.addLayout(fields)

        # Middle: the three annotation-method dropdowns.
        middle = QVBoxLayout()
        tend_box, self.tend_method_combo = titled_combo("Tend Method", TEND_METHODS)
        align_box, self.align_combo = titled_combo("Beat Alignment", ALIGN_METHODS)
        preset_box, self.preset_combo = titled_combo(
            "Preset Values", [p.name for p in resources.search_presets()]
        )
        middle.addWidget(tend_box)
        middle.addWidget(align_box)
        middle.addWidget(preset_box)
        # Parameter Info sits directly under the Preset Values combo (matching the
        # reference), not in the Calculate/Reset/Import action column.
        self.param_info_button = QPushButton("Parameter Info")
        middle.addWidget(self.param_info_button)
        middle.addStretch(1)
        layout.addLayout(middle)

        # Right: action buttons + flags.
        actions = QVBoxLayout()
        # Emphasise Calculate/Import (Reset stays normal).
        self.calculate_button = set_bold(QPushButton("Calculate"))
        self.reset_button = QPushButton("Reset")
        self.import_button = set_bold(QPushButton("Import"))
        for b in (self.calculate_button, self.reset_button, self.import_button):
            b.setMinimumHeight(PRIMARY_BUTTON_HEIGHT)
            actions.addWidget(b)
        self.debug_check = set_bold(QCheckBox("Debug"))
        self.all_auto_check = QCheckBox("All Auto")
        self.all_auto_check.setChecked(True)
        actions.addWidget(self.debug_check)
        actions.addWidget(self.all_auto_check)
        actions.addStretch(1)
        layout.addLayout(actions)

        # Caption tiny (contents stay readable); the "% Rpeak" header is tiny too.
        tiny_title(box)
        tiny(rpeak_header)
        return box

    # -- Fiducial Point Statistics ---------------------------------------------

    def _build_statistics(self) -> QGroupBox:
        box = QGroupBox("Fiducial Point Statistics")
        grid = QGridLayout(box)
        grid.setContentsMargins(6, 1, 6, 2)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(4)

        for c, header in enumerate(_STAT_COLS, start=1):
            label = QLabel(header)
            label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            font = label.font()
            font.setBold(True)
            label.setFont(font)
            grid.addWidget(label, 0, c)

        #: {(row_name, col_name): value label} — filled with metrics in D1.
        self.stat_labels: dict[tuple[str, str], QLabel] = {}
        for r, row_name in enumerate(_STAT_ROWS, start=1):
            # Emphasise the metric names (QRS/JT/QT).
            grid.addWidget(set_bold(QLabel(row_name)), r, 0)
            for c, col_name in enumerate(_STAT_COLS, start=1):
                value = QLabel("0")
                value.setAlignment(Qt.AlignmentFlag.AlignHCenter)
                self.stat_labels[row_name, col_name] = value
                grid.addWidget(value, r, c)
        # Spread Med/Min/Max/IQR evenly across the box (like the reference) with a
        # per-column floor that fits the 3-digit values D1 fills in — instead of
        # stretching col 0 and bunching the value columns tightly on the right.
        for c in range(1, len(_STAT_COLS) + 1):
            grid.setColumnStretch(c, 1)
            grid.setColumnMinimumWidth(c, 40)
        # Caption tiny; bold row/column names preserved.
        return tiny_title(box)

    # -- Export Annotations ----------------------------------------------------

    def _build_export(self) -> QGroupBox:
        box = QGroupBox("Export Annotations/Annoparams")
        layout = QHBoxLayout(box)
        layout.setContentsMargins(6, 1, 6, 2)
        self.include_beats_check = QCheckBox("Include Beats")
        self.include_beats_check.setChecked(True)
        self.export_button = set_bold(QPushButton("Export"))
        layout.addWidget(self.include_beats_check)
        layout.addStretch(1)
        layout.addWidget(self.export_button)
        # Caption tiny; bold Export preserved.
        return tiny_title(box)


__all__ = [
    "AnnotationPanel",
    "TEND_METHODS",
    "ALIGN_METHODS",
    "ZERO_REF",
    "VCG_ORIGIN",
    "MEDIAN_ANNO",
]
