"""Section 6.6 — the **Utilities** page (``tab4`` of the center stack).

The heterogeneous grab-bag page — spatial-angle converter, demographics,
parallel-batch core count, the three analysis-module flags, Safe Mode / Error
Logging / Highlight toggles, the "other programs" action buttons, and the info/PDF
launchers. All inert except the **Dark Mode** button, which is wired to
:meth:`~braveheart.gui.controller.Controller.toggle_theme` (theme-toggling is
view-layer logic per ``PORTING-GUI.md`` §3) — a working duplicate of the top-left
toggle. The rest wire in Phase H3.

**Deferred compute-escape (§3):** the angle converter's ``azel2xyz`` + spatial angle
is non-trivial computation. It is laid out inert here; H3 must extract it into a
``math/`` module with its own golden test before wiring ``Calculate Angle``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from braveheart.gui.panels._readout_page import ReadoutPage
from braveheart.gui.panels._widgets import (
    LOAD_BUTTON_HEIGHT,
    make_combo,
    numeric_edit,
    set_bold,
    tiny,
    tiny_title,
)
from braveheart.gui.theme import Theme
from braveheart.math import azel2xyz, matlab_round, spatial_angle
from braveheart.pipeline import detect_num_cores

if TYPE_CHECKING:
    from braveheart.gui.controller import Controller

#: BRAVEHEART GitHub repo + the doc PDFs at its root (main branch); the info buttons
#: open these instead of bundling the PDFs (H3).
_REPO_URL = "https://github.com/BIVectors/BRAVEHEART"
_DOC_URL = _REPO_URL + "/blob/main/{}"


def _fmt_round(value: float, decimals: int) -> str:
    """MATLAB-round then display, trimming a trailing ``.0`` (``round(x, n)``)."""
    r = float(matlab_round(value, decimals=decimals))
    return str(int(r)) if r.is_integer() else str(r)


#: The two coordinate sub-panels of the angle converter — ``(title, tag_prefix)``. Each
#: carries Magnitude/Azimuth/Elevation edits and computed X/Y/Z readouts
#: (``v1_*``/``v2_*`` MATLAB tags).
ANGLE_VECTORS = [("Vector 1", "v1"), ("Vector 2", "v2")]

#: The three analysis-module flags (braveheart_gui.fig uipanel127), all default checked.
#: ``(attr, caption)``; the flags gate the Phase-D modules (``vcg_calc``/``lead_morph``/
#: ``vcg_morph``) when Calculate runs.
MODULE_FLAGS = [
    ("geh_option_check", "Calculate Standard Vectors"),
    ("lead_morph_option_check", "Calculate 12-Lead ECG Morphology"),
    ("vcg_morph_option_check", "Calculate VCG Morphology"),
]

#: The Information panel's web launchers — ``(attr, caption, url)``, in 3x2 grid order
#: (Check Updates | Equations | Variables, then User Manual | Angle Info). Each opens
#: the BRAVEHEART GitHub page in the browser (the doc PDFs live at the repo root);
#: Check Updates opens the repo itself (= ``check_version_button``, a plain ``web``).
INFO_BUTTONS = [
    ("check_updates_button", "Check Updates", _REPO_URL),
    ("equations_button", "Equations", _DOC_URL.format("braveheart_equations.pdf")),
    ("variables_button", "Variables", _DOC_URL.format("braveheart_variables.pdf")),
    ("user_manual_button", "User Manual", _DOC_URL.format("braveheart_userguide.pdf")),
    ("angle_info_button", "Angle Info", _DOC_URL.format("anglesfig.pdf")),
]


class UtilitiesPage(ReadoutPage):
    """Center page 6.6: the Utilities grab-bag (Dark Mode button live)."""

    # The module-flag checkboxes are created dynamically from MODULE_FLAGS via
    # setattr; declare them so static tooling (and params.pull_module_flags) see them.
    geh_option_check: QCheckBox
    lead_morph_option_check: QCheckBox
    vcg_morph_option_check: QCheckBox

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__(controller, parent)
        #: {matlab_tag: edit} — the editable inputs (angle mag/az/el, age, bmi,
        #: sensitivity step), read by H3.
        self.inputs: dict[str, QLineEdit] = {}

        body = QHBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(4)

        left = QVBoxLayout()
        left.setSpacing(4)
        left.addWidget(self._build_angle_converter())
        left.addWidget(self._build_module_flags())
        left.addWidget(self._build_multicore())
        left.addStretch(1)
        body.addLayout(left)

        right = QVBoxLayout()
        right.setSpacing(4)
        right.addWidget(self._build_demographics())
        right.addWidget(self._build_other_programs())
        right.addWidget(self._build_information())
        right.addWidget(self._build_safe_mode())
        right.addWidget(self._build_normal_ranges())
        right.addWidget(self._build_error_logging())
        right.addStretch(1)
        body.addLayout(right)

        # Uniform button height across the page (matches Calculate Angle / Load).
        for button in self.findChildren(QPushButton):
            button.setMinimumHeight(LOAD_BUTTON_HEIGHT)

        self.retheme()  # sets the Dark Mode button label for the launch theme

    # -- angle converter -------------------------------------------------------

    def _build_angle_converter(self) -> QGroupBox:
        box = QGroupBox("Calculate Spatial Angle Between 2 Vectors (°)")
        outer = QVBoxLayout(box)
        outer.setContentsMargins(6, 2, 6, 4)
        outer.setSpacing(4)

        vectors = QHBoxLayout()
        vectors.setSpacing(4)
        for title, prefix in ANGLE_VECTORS:
            vectors.addWidget(self._build_vector_box(title, prefix))
        outer.addLayout(vectors)

        # Center the taller Calculate-Angle button and the Angle readout as one group,
        # with a gap between them (stretches on both sides keep the group centered).
        result = QHBoxLayout()
        result.setSpacing(6)
        self.calc_angle_button = QPushButton("Calculate Angle")
        self.calc_angle_button.clicked.connect(self._on_calc_angle)
        angle_value = tiny(QLabel("0"))
        self.readouts["v1_v2_angle_txt"] = angle_value
        angle_caption = set_bold(tiny(QLabel("Angle:")))
        angle_unit = tiny(QLabel("°"))
        # The Angle caption + result + ° unit read in red (metric_t, theme-invariant).
        self._colored.append((angle_caption, "metric_t"))
        self._colored.append((angle_value, "metric_t"))
        self._colored.append((angle_unit, "metric_t"))
        result.addStretch(1)
        result.addWidget(self.calc_angle_button)
        result.addSpacing(20)
        result.addWidget(angle_caption)
        result.addWidget(angle_value)
        result.addWidget(angle_unit)
        result.addStretch(1)
        outer.addLayout(result)
        return tiny_title(set_bold(box))

    def _build_vector_box(self, title: str, prefix: str) -> QGroupBox:
        box = QGroupBox(title)
        grid = QGridLayout(box)
        grid.setContentsMargins(6, 2, 6, 4)
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(2)
        # Magnitude/Azimuth/Elevation are editable inputs (default 1/0/0); X/Y/Z are the
        # computed readout labels.
        edits = (
            ("Magnitude:", f"{prefix}_mag_txt", "1"),
            ("Azimuth (°):", f"{prefix}_az_txt", "0"),
            ("Elevation (°):", f"{prefix}_el_txt", "0"),
        )
        for r, (caption, tag, value) in enumerate(edits):
            edit = numeric_edit(value, width=44)
            self.inputs[tag] = edit
            grid.addWidget(set_bold(tiny(QLabel(caption))), r, 0)
            grid.addWidget(edit, r, 1)
        readouts = (
            ("X:", f"{prefix}_x_txt"),
            ("Y:", f"{prefix}_y_txt"),
            ("Z:", f"{prefix}_z_txt"),
        )
        for r, (caption, tag) in enumerate(readouts, start=len(edits)):
            value_label = tiny(QLabel("0"))
            self.readouts[tag] = value_label
            grid.addWidget(set_bold(tiny(QLabel(caption))), r, 0)
            grid.addWidget(value_label, r, 1)
        grid.setColumnStretch(1, 1)
        return tiny_title(box)

    def _on_calc_angle(self) -> None:
        """Convert the two az/el vectors to X/Y/Z and their spatial angle.

        Port of ``braveheart_gui.m:5333-5363``: read the six magnitude/azimuth/
        elevation edits, convert each vector with :func:`azel2xyz` (the existing,
        golden library function), show X/Y/Z at 3 decimals and the between-vectors
        :func:`spatial_angle` at 2 — the ``round(...,3)`` / ``round(...,2)`` MATLAB
        applies. Rounding/formatting is view logic; the vectors themselves come from
        the library. Non-numeric input is a no-op (= MATLAB's ``str2num`` → empty).
        """
        coords: dict[str, tuple[float, float, float]] = {}
        for _title, prefix in ANGLE_VECTORS:
            try:
                mag = float(self.inputs[f"{prefix}_mag_txt"].text())
                az = float(self.inputs[f"{prefix}_az_txt"].text())
                el = float(self.inputs[f"{prefix}_el_txt"].text())
            except ValueError:
                return
            xyz = azel2xyz(mag, az, el)
            coords[prefix] = xyz
            for axis, value in zip("xyz", xyz, strict=True):
                self.readouts[f"{prefix}_{axis}_txt"].setText(_fmt_round(value, 3))
        angle = spatial_angle(coords["v1"], coords["v2"])
        self.readouts["v1_v2_angle_txt"].setText(_fmt_round(angle, 2))

    # -- demographics ----------------------------------------------------------

    def _build_demographics(self) -> QGroupBox:
        box = QGroupBox("Demographics")
        grid = QGridLayout(box)
        grid.setContentsMargins(6, 2, 6, 4)
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(3)
        age_edit = numeric_edit("N/A", width=48)
        bmi_edit = numeric_edit("N/A", width=48)
        self.inputs["age_txt"] = age_edit
        self.inputs["bmi_txt"] = bmi_edit
        self.gender_combo = make_combo(["F", "M", "O", "N/A"], current_index=3)
        self.race_combo = make_combo(["White", "Other", "N/A"], current_index=2)
        # All four fields on one row; View Data spans the bottom.
        fields = (
            ("Age:", age_edit),
            ("Sex:", self.gender_combo),
            ("BMI:", bmi_edit),
            ("Race:", self.race_combo),
        )
        for c, (caption, widget) in enumerate(fields):
            grid.addWidget(set_bold(tiny(QLabel(caption))), 0, 2 * c)
            grid.addWidget(widget, 0, 2 * c + 1)
        # View Data on its own row, bold and ~1/3 of the width (stretch 1 vs 2).
        self.view_data_button = set_bold(QPushButton("View Data"))
        view_row = QHBoxLayout()
        view_row.setContentsMargins(0, 0, 0, 0)
        view_row.addWidget(self.view_data_button, 1)
        view_row.addStretch(2)
        grid.addLayout(view_row, 1, 0, 1, 8)
        return tiny_title(set_bold(box))

    # -- multiple cores --------------------------------------------------------

    def _build_multicore(self) -> QGroupBox:
        box = QGroupBox("Multiple Cores")
        grid = QGridLayout(box)
        grid.setContentsMargins(6, 2, 6, 4)
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(3)
        # Real core count via detect_num_cores() (= MATLAB's, braveheart_gui.m:189-199):
        # the combo lists 1..N and defaults to N (all cores). H5's Batch reads it as
        # num_par_workers. (MATLAB's GPU dropdown is a dead stub — not ported.)
        n_cores = detect_num_cores()
        self.cores_avail_label = tiny(QLabel(f"# Cores Available: {n_cores}"))
        self.num_cores_combo = make_combo(
            [str(i) for i in range(1, n_cores + 1)], current_index=n_cores - 1
        )
        grid.addWidget(self.cores_avail_label, 0, 0, 1, 3)
        grid.addWidget(set_bold(tiny(QLabel("# Cores to Use:"))), 1, 0)
        grid.addWidget(self.num_cores_combo, 1, 1)  # content-narrow, not full width
        grid.addWidget(tiny(QLabel("for Parallel Batch")), 2, 0, 1, 3)
        grid.setColumnStretch(2, 1)  # trailing slack absorbs the width
        return tiny_title(set_bold(box))

    # -- module flags ----------------------------------------------------------

    def _build_module_flags(self) -> QGroupBox:
        box = QGroupBox("ECG/VCG Processing Options")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(6, 2, 6, 4)
        layout.setSpacing(2)
        for attr, caption in MODULE_FLAGS:
            check = QCheckBox(caption)
            check.setChecked(True)  # all three default on (braveheart_gui.fig)
            setattr(self, attr, check)
            layout.addWidget(check)
        return tiny_title(set_bold(box))

    # -- safe mode / error logging / normal ranges -----------------------------

    def _build_safe_mode(self) -> QGroupBox:
        box = QGroupBox("Safe Mode")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(6, 2, 6, 4)
        layout.setSpacing(2)
        self.safemode_check = set_bold(QCheckBox("Safe Mode"))  # default off
        # B2: the one cross-stage reach — Safe Mode gates the load/reload path
        # (skip computation); the rest of this page is wired in H3.
        self.safemode_check.toggled.connect(self.controller.set_safe_mode)
        note = tiny(
            QLabel(
                "Safe Mode disables first pass ECG processing after filtering is "
                "complete. Can help load & visualize ECGs throwing errors."
            )
        )
        note.setWordWrap(True)
        layout.addWidget(self.safemode_check)
        layout.addWidget(note)
        return tiny_title(set_bold(box))

    def _build_error_logging(self) -> QGroupBox:
        box = QGroupBox("Error Logging")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(6, 2, 6, 4)
        layout.setSpacing(2)
        self.errorlog_check = set_bold(QCheckBox("Error Logging"))  # default off
        # H3: a failed load/Calculate writes a timestamped log when this is on.
        self.errorlog_check.toggled.connect(self.controller.set_error_logging)
        note = tiny(
            QLabel("Logs information on errors to braveheart_error_log_<date_time>.txt")
        )
        note.setWordWrap(True)
        layout.addWidget(self.errorlog_check)
        layout.addWidget(note)
        return tiny_title(set_bold(box))

    def _build_normal_ranges(self) -> QGroupBox:
        box = QGroupBox("Normal Ranges")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(6, 2, 6, 4)
        layout.setSpacing(2)
        self.highlight_check = set_bold(
            QCheckBox("Highlight select out of range values")
        )
        self.highlight_check.setChecked(True)  # default on (braveheart_gui.fig)
        layout.addWidget(self.highlight_check)
        return tiny_title(set_bold(box))

    # -- other programs / functions --------------------------------------------

    def _build_other_programs(self) -> QGroupBox:
        box = QGroupBox("Other Programs/Functions")
        grid = QGridLayout(box)
        grid.setContentsMargins(6, 2, 6, 4)
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(3)

        self.open_ecg_button = set_bold(QPushButton("Open ECG File"))
        self.convert_button = set_bold(QPushButton("Convert ECG"))
        self.splitter_button = set_bold(QPushButton("ECG Splitter"))
        self.darkmode_button = set_bold(QPushButton("Dark Mode"))  # wired below (live)
        self.darkmode_button.clicked.connect(self.controller.toggle_theme)
        self.sensitivity_button = set_bold(QPushButton("Sensitivity"))
        step_edit = numeric_edit("20", width=36)
        self.inputs["sensitivity_step_txt"] = step_edit

        # 3x2 grid, equal columns; Sensitivity shares its cell with the step edit + ms
        # unit, so it shrinks while every other button aligns to the third-columns.
        grid.addWidget(self.splitter_button, 0, 0)
        grid.addWidget(self.convert_button, 0, 1)
        grid.addWidget(self.darkmode_button, 0, 2)
        sens = QHBoxLayout()
        sens.setContentsMargins(0, 0, 0, 0)
        sens.setSpacing(3)
        sens.addWidget(self.sensitivity_button)
        sens.addWidget(step_edit)
        sens.addWidget(tiny(QLabel("ms")))
        grid.addLayout(sens, 1, 0)
        grid.addWidget(self.open_ecg_button, 1, 1)
        for c in range(3):
            grid.setColumnStretch(c, 1)
        return tiny_title(set_bold(box))

    # -- information -----------------------------------------------------------

    def _build_information(self) -> QGroupBox:
        box = QGroupBox("Information")
        grid = QGridLayout(box)
        grid.setContentsMargins(6, 2, 6, 4)
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(3)
        for i, (attr, caption, url) in enumerate(INFO_BUTTONS):
            button = set_bold(QPushButton(caption))
            setattr(self, attr, button)
            button.clicked.connect(
                lambda _=False, u=url: QDesktopServices.openUrl(QUrl(u))
            )
            grid.addWidget(button, i // 3, i % 3)  # 3x2 grid, row-major
        for c in range(3):
            grid.setColumnStretch(c, 1)
        return tiny_title(set_bold(box))

    # -- theme -----------------------------------------------------------------

    def retheme(self) -> None:
        """Recolor the angle-result labels, then sync the Dark Mode button label."""
        super().retheme()
        is_light = self.controller.state.theme is Theme.LIGHT
        self.darkmode_button.setText("Dark Mode" if is_light else "Light Mode")


__all__ = ["UtilitiesPage", "ANGLE_VECTORS", "MODULE_FLAGS", "INFO_BUTTONS"]
