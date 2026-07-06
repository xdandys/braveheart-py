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
from braveheart.gui.panels._widgets import numeric_edit, titled_combo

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
        self.controller = controller

        body = QHBoxLayout(self)
        body.setContentsMargins(6, 4, 6, 4)
        body.addWidget(self._build_search_params(), stretch=1)

        right = QVBoxLayout()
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
        layout.setContentsMargins(6, 4, 6, 4)

        # Left: Auto-Width + the four width fields.
        fields = QGridLayout()
        fields.setHorizontalSpacing(6)
        rpeak_header = QLabel("% Rpeak")
        rpeak_header.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        fields.addWidget(rpeak_header, 0, 1)

        self.auto_width_check = QCheckBox("Auto Width")
        self.auto_width_check.setChecked(True)
        self.auto_width_edit = numeric_edit("20")
        fields.addWidget(self.auto_width_check, 1, 0)
        fields.addWidget(self.auto_width_edit, 1, 1)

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
            fields.addWidget(QLabel(label), r, 0)
            fields.addWidget(edit, r, 1)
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
        middle.addStretch(1)
        layout.addLayout(middle)

        # Right: action buttons + flags.
        actions = QVBoxLayout()
        self.calculate_button = QPushButton("Calculate")
        self.reset_button = QPushButton("Reset")
        self.import_button = QPushButton("Import")
        for b in (self.calculate_button, self.reset_button, self.import_button):
            actions.addWidget(b)
        self.debug_check = QCheckBox("Debug")
        self.all_auto_check = QCheckBox("All Auto")
        self.all_auto_check.setChecked(True)
        actions.addWidget(self.debug_check)
        actions.addWidget(self.all_auto_check)
        self.param_info_button = QPushButton("Parameter Info")
        actions.addWidget(self.param_info_button)
        actions.addStretch(1)
        layout.addLayout(actions)
        return box

    # -- Fiducial Point Statistics ---------------------------------------------

    def _build_statistics(self) -> QGroupBox:
        box = QGroupBox("Fiducial Point Statistics")
        grid = QGridLayout(box)
        grid.setContentsMargins(6, 2, 6, 6)
        grid.setHorizontalSpacing(10)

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
            grid.addWidget(QLabel(row_name), r, 0)
            for c, col_name in enumerate(_STAT_COLS, start=1):
                value = QLabel("0")
                value.setAlignment(Qt.AlignmentFlag.AlignHCenter)
                self.stat_labels[row_name, col_name] = value
                grid.addWidget(value, r, c)
        grid.setColumnStretch(0, 1)
        return box

    # -- Export Annotations ----------------------------------------------------

    def _build_export(self) -> QGroupBox:
        box = QGroupBox("Export Annotations/Annoparams (.anno)")
        layout = QHBoxLayout(box)
        layout.setContentsMargins(6, 2, 6, 6)
        self.include_beats_check = QCheckBox("Include Beats")
        self.include_beats_check.setChecked(True)
        self.export_button = QPushButton("Export")
        layout.addWidget(self.include_beats_check)
        layout.addStretch(1)
        layout.addWidget(self.export_button)
        return box


__all__ = [
    "AnnotationPanel",
    "TEND_METHODS",
    "ALIGN_METHODS",
    "ZERO_REF",
    "VCG_ORIGIN",
    "MEDIAN_ANNO",
]
