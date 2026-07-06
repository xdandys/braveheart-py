"""Section 1 — "Initialize/Load ECG" (the top load bar + filtering controls).

Stage A2 is the static shell: every control present with its correct label,
dropdown contents, and default value/checked-state, but **inert** — no loading,
no filtering. Wiring lands in Phase B (Load/Reload/format → signal) and Phase C
(the ``Annoparams`` round-trip; see :mod:`braveheart.gui.params`).

The dropdown option lists below are transcribed from the MATLAB ``braveheart_gui.fig``
and the ``push_guiparams.m`` enum tables. **C1 hand-off:** ``params.py`` will own
the widget↔``Annoparams`` marshalling and the index→enum tables; it should reuse
these constants rather than redefining them.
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
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from braveheart.gui import resources
from braveheart.gui.panels._widgets import make_combo, numeric_edit, titled_combo

if TYPE_CHECKING:
    from braveheart.gui.controller import Controller

# -- dropdown option lists (MATLAB parity; see module docstring) ----------------
#: sym4-sym10 then db4-db10 (push_guiparams.m case order).
WAVELETS = [
    "sym4", "sym5", "sym6", "sym7", "sym8", "sym9", "sym10",
    "db4", "db5", "db6", "db7", "db8", "db9", "db10",
]  # fmt: skip
#: Low-pass decomposition levels (wavelet_level_selection).
LP_LEVELS = ["1", "2", "3", "4", "5"]
#: High-pass levels — MATLAB stores these as widget-index+5, shown 6..14.
HP_LEVELS = ["6", "7", "8", "9", "10", "11", "12", "13", "14"]


class LoadPanel(QGroupBox):
    """Section 1: the load bar + filtering/pacing controls (A2 shell)."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__("Initialize/Load ECG", parent)
        self.controller = controller

        root = QVBoxLayout(self)
        root.setContentsMargins(6, 4, 6, 4)
        root.setSpacing(4)

        top = QHBoxLayout()
        top.addLayout(self._build_load_controls(), stretch=1)
        top.addWidget(self._build_signal_data())
        root.addLayout(top)

        filters = QHBoxLayout()
        filters.addWidget(self._build_filtering(), stretch=1)
        filters.addWidget(self._build_pacing())
        root.addLayout(filters)

    # -- top: path + format/transform + batch + load buttons -------------------

    def _build_load_controls(self) -> QVBoxLayout:
        col = QVBoxLayout()
        col.setSpacing(4)

        path_row = QHBoxLayout()
        path_row.addWidget(QLabel("Path:"))
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText("(no file loaded)")
        path_row.addWidget(self.path_edit, stretch=1)
        self.file_counter = QLabel("# 0 / 0")
        path_row.addWidget(self.file_counter)
        col.addLayout(path_row)

        controls = QHBoxLayout()
        controls.setSpacing(6)
        fmt_box, self.ecg_format_combo = titled_combo(
            "ECG Format", [f.display_name for f in resources.ecg_formats()]
        )
        xform_box, self.transform_combo = titled_combo(
            "Transform. Matrix", resources.transform_mats()
        )
        self.ecg_format_combo.setMaximumWidth(108)
        self.transform_combo.setMaximumWidth(80)
        controls.addWidget(fmt_box)
        controls.addWidget(xform_box)

        self.batch_button = QPushButton("Batch")
        self.batch_button.setMaximumWidth(52)
        controls.addWidget(self.batch_button)

        # Batch-output checkboxes, 2x2 as in the reference.
        checks = QGridLayout()
        checks.setHorizontalSpacing(4)
        checks.setVerticalSpacing(2)
        self.figs_check = QCheckBox("Figs")
        self.annos_check = QCheckBox("Annos")
        self.parallel_check = QCheckBox("Parallel")
        self.data_check = QCheckBox("Data")
        for cb in (
            self.figs_check,
            self.annos_check,
            self.parallel_check,
            self.data_check,
        ):
            cb.setChecked(True)
        checks.addWidget(self.figs_check, 0, 0)
        checks.addWidget(self.annos_check, 0, 1)
        checks.addWidget(self.parallel_check, 1, 0)
        checks.addWidget(self.data_check, 1, 1)
        controls.addLayout(checks)

        # Load/Reload + directory browsing.
        loadcol = QVBoxLayout()
        load_row = QHBoxLayout()
        self.reload_button = QPushButton("Reload")
        self.load_button = QPushButton("Load")
        load_row.addWidget(self.reload_button)
        load_row.addWidget(self.load_button)
        loadcol.addLayout(load_row)

        dir_row = QHBoxLayout()
        dir_row.setSpacing(3)
        self.load_dir_check = QCheckBox("Load Dir")
        self.load_dir_check.setChecked(True)
        self.prev_button = QPushButton("←")
        self.next_button = QPushButton("→")
        for b in (self.prev_button, self.next_button):
            b.setFixedWidth(28)
        dir_row.addWidget(self.load_dir_check)
        dir_row.addStretch(1)
        dir_row.addWidget(self.prev_button)
        dir_row.addWidget(self.next_button)
        loadcol.addLayout(dir_row)
        controls.addLayout(loadcol)

        controls.addStretch(1)
        col.addLayout(controls)
        return col

    def _build_signal_data(self) -> QGroupBox:
        box = QGroupBox("Signal Data")
        grid = QGridLayout(box)
        grid.setContentsMargins(6, 2, 6, 6)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(2)
        rows = (
            ("Sampling Frequency:", "0000 Hz", "freq_txt"),
            ("# Samples:", "0000000", "num_samples_txt"),
            ("Dur:", "000 s", "duration_txt"),
            ("1 Samp:", "0.000 ms", "sample_time_txt"),
        )
        for r, (label, value, attr) in enumerate(rows):
            grid.addWidget(QLabel(label), r, 0)
            value_label = QLabel(value)
            setattr(self, attr, value_label)
            grid.addWidget(value_label, r, 1)
        return box

    # -- Filtering and Peak Detection sub-box ----------------------------------

    def _build_filtering(self) -> QGroupBox:
        box = QGroupBox("Filtering and Peak Detection")
        grid = QGridLayout(box)
        grid.setContentsMargins(6, 2, 6, 6)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(4)

        # Row 0: low-pass wavelet
        self.wavelet_lp_check = QCheckBox("Wavelet Low Pass:")
        self.wavelet_lp_check.setChecked(True)
        self.wavelet_lp_combo = make_combo(WAVELETS, 0)
        self.wavelet_lp_level = make_combo(LP_LEVELS, 0)  # default "1"
        grid.addWidget(self.wavelet_lp_check, 0, 0)
        grid.addWidget(self.wavelet_lp_combo, 0, 1)
        grid.addWidget(QLabel("Level:"), 0, 2)
        grid.addWidget(self.wavelet_lp_level, 0, 3)
        self.hf_freq_label = QLabel("High Freq Threshold:  freq")
        grid.addWidget(self.hf_freq_label, 0, 4)

        # Row 1: high-pass wavelet
        self.wavelet_hp_check = QCheckBox("Wavelet High Pass:")
        self.wavelet_hp_check.setChecked(True)
        self.wavelet_hp_combo = make_combo(WAVELETS, 7)  # default "db4"
        self.wavelet_hp_level = make_combo(HP_LEVELS, 4)  # default "10"
        grid.addWidget(self.wavelet_hp_check, 1, 0)
        grid.addWidget(self.wavelet_hp_combo, 1, 1)
        grid.addWidget(QLabel("Level:"), 1, 2)
        grid.addWidget(self.wavelet_hp_level, 1, 3)
        self.hpf_freq_label = QLabel("HPF:  freq")
        grid.addWidget(self.hpf_freq_label, 1, 4)

        # Row 2: baseline + peak detection params
        self.baseline_check = QCheckBox("Baseline Correct")
        self.baseline_check.setChecked(True)
        grid.addWidget(self.baseline_check, 2, 0)
        params_row = QHBoxLayout()
        params_row.addWidget(QLabel("Max bpm"))
        self.maxbpm_edit = numeric_edit("150")
        params_row.addWidget(self.maxbpm_edit)
        params_row.addWidget(QLabel("Peak Thresh"))
        self.pkthresh_edit = numeric_edit("95")
        params_row.addWidget(self.pkthresh_edit)
        params_row.addWidget(QLabel("Peak Filter"))
        self.pkfilter_check = QCheckBox()
        params_row.addWidget(self.pkfilter_check)
        params_row.addStretch(1)
        grid.addLayout(params_row, 2, 1, 1, 4)

        # Row 3: diagnostic figure buttons
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.offsets_button = QPushButton("Offsets")
        self.filtering_button = QPushButton("Filtering")
        self.threshold_button = QPushButton("Threshold")
        for b in (self.offsets_button, self.filtering_button, self.threshold_button):
            buttons.addWidget(b)
        grid.addLayout(buttons, 3, 0, 1, 5)
        return box

    # -- Pacing Spike Removal sub-box ------------------------------------------

    def _build_pacing(self) -> QGroupBox:
        box = QGroupBox("Pacing Spike Removal")
        grid = QGridLayout(box)
        grid.setContentsMargins(6, 2, 6, 6)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(4)

        self.cwt_spike_check = QCheckBox("CWT Spike Filter")
        self.paced_count_label = QLabel("0")
        grid.addWidget(self.cwt_spike_check, 0, 0, 1, 3)
        grid.addWidget(self.paced_count_label, 0, 3)

        self.interpolate_check = QCheckBox("Interpolate")
        self.show_spikes_button = QPushButton("Show")
        grid.addWidget(self.interpolate_check, 1, 0, 1, 2)
        grid.addWidget(self.show_spikes_button, 1, 2, 1, 2)

        grid.addWidget(QLabel("Scale:"), 2, 0)
        self.pacer_scale_edit = numeric_edit("1")
        grid.addWidget(self.pacer_scale_edit, 2, 1)
        grid.addWidget(QLabel("Z Cut:"), 2, 2)
        self.pacer_zcut_edit = numeric_edit("65")
        grid.addWidget(self.pacer_zcut_edit, 2, 3)

        grid.addWidget(QLabel("Z Pk %:"), 3, 0)
        self.pacer_zpk_edit = numeric_edit("20")
        grid.addWidget(self.pacer_zpk_edit, 3, 1)
        grid.addWidget(QLabel("# Leads:"), 3, 2)
        self.pacer_leads_edit = numeric_edit("2")
        grid.addWidget(self.pacer_leads_edit, 3, 3)

        # The yellow lightning "is-paced" indicator (blank/inert until B2).
        self.pacing_indicator = QLabel("")
        self.pacing_indicator.setAlignment(Qt.AlignmentFlag.AlignCenter)
        grid.addWidget(self.pacing_indicator, 4, 0, 1, 4)

        # Nested (untitled) width-filter box.
        inner = QGroupBox()
        inner_grid = QGridLayout(inner)
        inner_grid.setContentsMargins(6, 4, 6, 4)
        inner_grid.addWidget(QLabel("Pk %:"), 0, 0)
        self.pacing_thresh_edit = numeric_edit("20")
        inner_grid.addWidget(self.pacing_thresh_edit, 0, 1)
        inner_grid.addWidget(QLabel("Width:"), 0, 2)
        self.pacing_width_edit = numeric_edit("20")
        inner_grid.addWidget(self.pacing_width_edit, 0, 3)
        self.width_filter_check = QCheckBox("Width Filter")
        inner_grid.addWidget(self.width_filter_check, 1, 0, 1, 4)
        grid.addWidget(inner, 5, 0, 1, 4)
        return box


__all__ = ["LoadPanel", "WAVELETS", "LP_LEVELS", "HP_LEVELS"]
