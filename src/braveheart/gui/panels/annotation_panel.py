"""Section 3 — "Fiducial Point Detection & Annotation".

The ECG Search Parameters box (Auto-Width + the four width fields, the Tend-Method /
Beat-Alignment / Preset dropdowns, the Calculate/Reset/Import buttons and
Debug/All-Auto/Parameter-Info controls), the Fiducial Point Statistics 3x4 table, the
Zero-Reference / VCG-Origin dropdowns, the Export-Annotations box, and the
Median-Beat-Annotation dropdown. Calculate is wired in Phase D1, the ``Annoparams``
round-trip in C1.

Dropdown option lists are transcribed from ``braveheart_gui.fig`` +
``push_guiparams.m`` (the load-bearing enum order); ``params.py`` (C1) reuses them.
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
from braveheart.gui.links import doc_url, open_url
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
#: medianreanno_popup; default NNetV2. MATLAB offers NNetV2/NNet/Std, but "NNet"
#: (V1/FSST) is intentionally not ported (core.beats raises for it), so only the two
#: supported annotators are exposed here.
MEDIAN_ANNO = ["NNetV2", "Std"]

_STAT_ROWS = ("QRS Duration (ms)", "JT Interval (ms)", "QT Interval (ms)")
_STAT_COLS = ("Med", "Min", "Max", "IQR")


class AnnotationPanel(QGroupBox):
    """Section 3: fiducial detection / annotation controls."""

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

        # Auto-Width enable-coupling (C2, = MATLAB autocl_checkbox_Callback): when
        # Auto Width is on the QR/RS widths are computed, so their edits grey out and
        # the "% Rpeak" edit is live; when off it is the reverse. Sync initial state.
        self.auto_width_check.toggled.connect(self.refresh_autowidth_enable)
        self.refresh_autowidth_enable()

    # -- auto-width enable-coupling (C2) ---------------------------------------

    def refresh_autowidth_enable(self) -> None:
        """Grey QR/RS width vs the % edit per the Auto-Width checkbox.

        Ports ``autocl_checkbox_Callback``: Auto on → QR/RS disabled, ``% Rpeak``
        enabled; Auto off → the reverse. Public so Reset re-syncs after
        ``params.from_annoparams``. Qt drops the ``toggled(bool)`` payload.
        """
        auto = self.auto_width_check.isChecked()
        self.qr_width_edit.setEnabled(not auto)
        self.rs_width_edit.setEnabled(not auto)
        self.auto_width_edit.setEnabled(auto)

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

        # Right-aligned captions so each edit sits directly beside its caption.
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
        # Trailing spacer row so the fields top-pack against the "% Rpeak" header.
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
        # Parameter Info sits under the Preset Values combo, not in the action column.
        # = fid_param_help_button_Callback: open the first-pass docs (H7).
        self.param_info_button = QPushButton("Parameter Info")
        self.param_info_button.clicked.connect(
            lambda: open_url(doc_url("braveheart_firstpass.pdf"))
        )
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
            label = set_bold(QLabel(header))
            label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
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
        # Spread the value columns evenly, with a floor that fits D1's 3-digit values.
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
