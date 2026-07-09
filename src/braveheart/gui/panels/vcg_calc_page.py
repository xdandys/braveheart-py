"""Section 6.2 — the **VCG Calculations** page (``tab2`` of the center stack).

Stage A3b-2 is the static shell: the grouped GEH/VCG measurement grid (11 sub-panels,
51 readouts, all ``"0"`` until computed) plus the Data Export block. All inert; the
values are filled in Phase D3 (``update_gui_values.m``) into ``self.readouts``, keyed by
the MATLAB ``.fig`` ``*_txt`` tags, and the export controls are wired in H2.

Every label/value pair is built with :func:`~braveheart.gui.panels._widgets.value_grid`,
and the per-family label colors (``braveheart_gui.fig`` ForegroundColor: QRS=blue,
T=red, SVG=green, SAI QRST/vm=magenta, 3D-QRST angles=orange, rest=black) are driven
through :func:`~braveheart.gui.panels._widgets.recolor_labels` in :meth:`retheme`.

Inventory is authoritative from ``braveheart_gui.fig`` ``tab2`` (51 values), correcting
``PORTING-GUI.md``'s "~90" estimate — the rest live on ``tab3``/``tab5`` and other CSV
blocks. Dropped nothing: tab2 has no per-canvas Save/Pop-Out (it carries no plot).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from braveheart.gui.panels._widgets import (
    make_combo,
    recolor_labels,
    set_bold,
    tiny,
    tiny_title,
    value_grid,
)

if TYPE_CHECKING:
    from braveheart.gui.controller import Controller
    from braveheart.gui.panels._widgets import Cell

#: The Basic Parameters box (uipanel15) — 8 black values tiled 2 cols x 4 rows,
#: row-major (HR|QT, QRS|QTc-Baz, JT|QTc-Fr, Tpeak|Tpeak/QT). ``(tag, caption)``.
BASIC_PARAMS: list[tuple[tuple[str, str], tuple[str, str]]] = [
    (("hr_txt", "HR (bpm):"), ("qt_txt", "QT (ms):")),
    (("qrs_txt", "QRS (ms):"), ("qtc_b_txt", "QTc (Baz):")),
    (("jt_txt", "JT (ms):"), ("qtc_f_txt", "QTc (Fr):")),
    (("tpeak_txt", "Tpeak:"), ("tpeak_qt_txt", "Tpeak/QT:")),
]

#: The three Peak|Area vector boxes (uipanel23/24/25), each a uniform color over three
#: rows (Mag/Az/El). Each is
#: ``(title, color_field, [((peak_tag, peak_cap), (area_tag, area_cap)), ...])``.
#: Titles double the ``&`` (``&&``) so QGroupBox renders a literal ampersand instead of
#: swallowing it as a mnemonic accelerator.
VECTOR_BOXES: list[tuple[str, str, list[tuple[tuple[str, str], tuple[str, str]]]]] = [
    (
        "QRS Vector (mV·ms) && (°)",
        "blue_text",
        [
            (("q_peak_mag_txt", "Peak QRS Mag:"), ("q_area_mag_txt", "Area QRS Mag:")),
            (("q_peak_az_txt", "Peak QRS Az:"), ("q_area_az_txt", "Area QRS Az:")),
            (("q_peak_el_txt", "Peak QRS El:"), ("q_area_el_txt", "Area QRS El:")),
        ],
    ),
    (
        "T Vector (mV·ms) && (°)",
        "metric_t",
        [
            (("t_peak_mag_txt", "Peak T Mag:"), ("t_area_mag_txt", "Area T Mag:")),
            (("t_peak_az_txt", "Peak T Az:"), ("t_area_az_txt", "Area T Az:")),
            (("t_peak_el_txt", "Peak T El:"), ("t_area_el_txt", "Area T El:")),
        ],
    ),
    (
        "SVG Vector (mV·ms) && (°)",
        "metric_svg",
        [
            (
                ("svg_peak_mag_txt", "Peak SVG Mag:"),
                ("svg_area_mag_txt", "Area SVG Mag:"),
            ),
            (("svg_peak_az_txt", "Peak SVG Az:"), ("svg_area_az_txt", "Area SVG Az:")),
            (("svg_peak_el_txt", "Peak SVG El:"), ("svg_area_el_txt", "Area SVG El:")),
        ],
    ),
]

#: The single-column measurement boxes (uipanel36/18/19/21/123/89/87). Each row is
#: ``(tag, caption, color_field)`` — ``color_field`` ``None`` = default black.
COLUMN_BOXES: list[tuple[str, list[tuple[str, str, str | None]]]] = [
    (
        "SVG Components (mV·ms)",
        [
            ("svg_x_txt", "SVG x:", None),
            ("svg_y_txt", "SVG y:", None),
            ("svg_z_txt", "SVG z:", None),
        ],
    ),
    (
        "SAI QRST (mV·ms)",
        [
            ("sai_x_txt", "SAI x:", None),
            ("sai_y_txt", "SAI y:", None),
            ("sai_z_txt", "SAI z:", None),
            ("sai_qrst_txt", "SAI QRST:", "metric_sai"),
            ("sai_vm_txt", "SAI vm:", "metric_sai"),
        ],
    ),
    (
        # Paired 2-col (`_build_paired_box`): 3D (orange) in the left column, Frontal
        # (black) in the right — so order is Peak3D, PeakFront, Area3D, AreaFront.
        "QRST Angle (°)",
        [
            ("qrst_angle_peak_txt", "Peak 3D QRST Ang:", "metric_qrst"),
            ("qrst_angle_peak_frontal_txt", "Peak Front QRST Ang:", None),
            ("qrst_angle_area_txt", "Area 3D QRST Ang:", "metric_qrst"),
            ("qrst_angle_area_frontal_txt", "Area Front QRST Ang:", None),
        ],
    ),
    (
        "SVG Angles (°)",
        [
            ("svg_qrs_angle_peak_txt", "Peak SVG-Peak QRS Ang:", None),
            ("svg_t_angle_peak_txt", "Peak SVG-Peak T Ang:", None),
            ("svg_qrs_angle_area_txt", "Area SVG-Area QRS Ang:", None),
            ("svg_t_angle_area_txt", "Area SVG-Area T Ang:", None),
            ("svg_svg_angle_txt", "Area SVG-Area SVG Ang:", None),
            ("svg_area_qrs_peak_angle_txt", "Area SVG-Area QRS Ang:", None),
        ],
    ),
    (
        "Vector Ratios",
        [
            ("peak_qrst_ratio_txt", "Peak QRST Ratio:", None),
            ("area_qrst_ratio_txt", "Area QRST Ratio:", None),
        ],
    ),
    (
        "Vector Distances (mV)",
        [
            ("qrst_distance_area_txt", "Area QRS & T:", None),
            ("qrst_distance_peak_txt", "Peak QRS & T:", None),
        ],
    ),
    (
        "VCG Path Length (mV)",
        [
            ("vcg_length_qrst_txt", "QRST Path Length:", None),
            ("vcg_length_qrs_txt", "QRS Path Length:", None),
            ("vcg_length_t_txt", "T Path Length:", None),
        ],
    ),
]


class VcgCalcPage(QWidget):
    """Center page 6.2: the GEH/VCG measurement grid + Data Export (A3b-2 shell)."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller
        #: {matlab_tag: value label} — zero-filled now, filled in D3.
        self.readouts: dict[str, QLabel] = {}
        #: (label, palette-field) pairs recolored on theme toggle by :meth:`retheme`.
        self._colored: list[tuple[QLabel, str]] = []

        body = QHBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(4)

        left = QVBoxLayout()
        left.setSpacing(4)
        left.addWidget(self._build_basic_params())
        for title, field, rows in VECTOR_BOXES:
            left.addWidget(self._build_vector_box(title, field, rows))
        left.addWidget(self._build_row_box(*COLUMN_BOXES[0]))  # SVG Components (1 row)
        left.addWidget(self._build_column_box(*COLUMN_BOXES[1]))  # SAI QRST
        left.addStretch(1)
        body.addLayout(left)

        right = QVBoxLayout()
        right.setSpacing(4)
        right.addWidget(self._build_paired_box(*COLUMN_BOXES[2]))  # QRST Angle (2 cols)
        right.addWidget(self._build_column_box(*COLUMN_BOXES[3]))  # SVG Angles
        pair = QHBoxLayout()
        pair.setSpacing(4)
        pair.addWidget(self._build_column_box(*COLUMN_BOXES[4]))  # Vector Ratios
        pair.addWidget(self._build_column_box(*COLUMN_BOXES[5]))  # Vector Distances
        right.addLayout(pair)
        right.addWidget(self._build_column_box(*COLUMN_BOXES[6]))  # VCG Path Length
        right.addWidget(self._build_export())
        right.addStretch(1)
        body.addLayout(right)

        self.retheme()  # initial paint of the colored labels

    # -- measurement boxes -----------------------------------------------------

    def _build_basic_params(self) -> QGroupBox:
        box = QGroupBox("Basic Parameters (ms)")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)  # value_grid supplies the inner padding
        rows: list[list[Cell | None]] = [
            [(left[0], left[1], "0"), (right[0], right[1], "0")]
            for left, right in BASIC_PARAMS
        ]
        grid, readouts, colored = value_grid(rows, value_align="left")
        self.readouts.update(readouts)
        self._colored.extend(colored)
        layout.addWidget(grid)
        return tiny_title(box)

    def _build_vector_box(
        self,
        title: str,
        color_field: str,
        rows: list[tuple[tuple[str, str], tuple[str, str]]],
    ) -> QGroupBox:
        box = QGroupBox(title)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        cells: list[list[Cell | None]] = [
            [(peak[0], peak[1], "0"), (area[0], area[1], "0")] for peak, area in rows
        ]
        grid, readouts, colored = value_grid(
            cells, colors=color_field, value_align="left"
        )
        self.readouts.update(readouts)
        self._colored.extend(colored)
        layout.addWidget(grid)
        return tiny_title(box)

    def _build_row_box(
        self, title: str, rows: list[tuple[str, str, str | None]]
    ) -> QGroupBox:
        """Like :meth:`_build_column_box` but tiles the cells into a single row (used
        for SVG Components — svg x/y/z side by side). Cells share the row color."""
        box = QGroupBox(title)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        cells: list[list[Cell | None]] = [
            [(tag, caption, "0") for tag, caption, _ in rows]
        ]
        grid, readouts, colored = value_grid(cells, value_align="left")
        self.readouts.update(readouts)
        self._colored.extend(colored)
        layout.addWidget(grid)
        return tiny_title(box)

    def _build_column_box(
        self, title: str, rows: list[tuple[str, str, str | None]]
    ) -> QGroupBox:
        box = QGroupBox(title)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        grid, readouts, colored = value_grid(
            [[(tag, caption, "0")] for tag, caption, _ in rows],
            colors=[field for *_, field in rows],
        )
        self.readouts.update(readouts)
        self._colored.extend(colored)
        layout.addWidget(grid)
        return tiny_title(box)

    def _build_paired_box(
        self, title: str, rows: list[tuple[str, str, str | None]]
    ) -> QGroupBox:
        """Two-column variant of :meth:`_build_column_box`: consecutive rows are paired
        left|right into one grid row (used for QRST Angle — Peak row over Area row, each
        row 3D-orange | Frontal-black). Colors are carried per cell, so a row may mix
        colors."""
        box = QGroupBox(title)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        cells: list[list[Cell | None]] = []
        fields: list[str | None | list[str | None]] = []
        for i in range(0, len(rows), 2):
            pair = rows[i : i + 2]
            cells.append([(tag, caption, "0") for tag, caption, _ in pair])
            fields.append([field for *_, field in pair])
        grid, readouts, colored = value_grid(cells, colors=fields, value_align="left")
        self.readouts.update(readouts)
        self._colored.extend(colored)
        layout.addWidget(grid)
        return tiny_title(box)

    def retheme(self) -> None:
        """Recolor the QRS/T/SVG/SAI/angle metric labels for the active theme."""
        recolor_labels(self._colored, self.controller.state.theme)

    # -- Data Export -----------------------------------------------------------

    def _build_export(self) -> QGroupBox:
        box = QGroupBox("Data Export")
        outer = QVBoxLayout(box)
        outer.setContentsMargins(6, 2, 6, 4)
        outer.setSpacing(3)

        fields = QGridLayout()
        fields.setContentsMargins(0, 0, 0, 0)
        fields.setHorizontalSpacing(4)
        fields.setVerticalSpacing(3)
        fields.setColumnStretch(1, 1)  # let the edit fields absorb the width
        self.save_dir_edit = QLineEdit()
        self.select_dir_button = QPushButton("Select")
        self.filename_edit = QLineEdit("braveheart_output")
        self.export_fmt_combo = make_combo([".csv", ".xlsx"])
        self.note_edit = QLineEdit()
        for r, (caption, edit, trailing) in enumerate(
            (
                ("Dir.:", self.save_dir_edit, self.select_dir_button),
                ("File:", self.filename_edit, self.export_fmt_combo),
                ("Note:", self.note_edit, None),
            )
        ):
            fields.addWidget(tiny(QLabel(caption)), r, 0)
            fields.addWidget(edit, r, 1)
            if trailing is not None:
                fields.addWidget(trailing, r, 2)
        outer.addLayout(fields)

        buttons = QHBoxLayout()
        buttons.setSpacing(4)
        self.export_button = set_bold(QPushButton("Export Data (.csv)"))
        self.export_mat_button = set_bold(QPushButton("Export Signals (.mat)"))
        #: Hidden green "Success!" indicator; H2 shows it after a successful export.
        self.success_label = set_bold(tiny(QLabel("Success!")))
        self.success_label.setStyleSheet("color: rgb(0,179,0);")  # theme-invariant
        self.success_label.setVisible(False)
        buttons.addWidget(self.export_button)
        buttons.addWidget(self.export_mat_button)
        buttons.addStretch(1)
        buttons.addWidget(self.success_label)
        outer.addLayout(buttons)
        return set_bold(box)


__all__ = ["VcgCalcPage", "BASIC_PARAMS", "VECTOR_BOXES", "COLUMN_BOXES"]
