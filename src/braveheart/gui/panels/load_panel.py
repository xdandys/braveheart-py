"""Section 1 — "Initialize/Load ECG" (the top load bar + filtering controls).

Every control with its correct label, dropdown contents, and default
value/checked-state. Wiring lands in Phase B (Load/Reload/format → signal) and
Phase C (the ``Annoparams`` round-trip; see :mod:`braveheart.gui.params`).

The dropdown option lists below are transcribed from the MATLAB ``braveheart_gui.fig``
and the ``push_guiparams.m`` enum tables; ``params.py`` (C1) reuses these constants
for the widget↔``Annoparams`` marshalling rather than redefining them.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from braveheart.gui import resources
from braveheart.gui.panels._widgets import (
    BATCH_BUTTON_HEIGHT,
    LOAD_BUTTON_HEIGHT,
    make_combo,
    numeric_edit,
    set_bold,
    tiny,
    tiny_title,
    tiny_tree,
    titled_combo,
)
from braveheart.gui.plots.mpl_canvas import open_figure_window
from braveheart.gui.plots.noise_reduction import NoiseBarsCanvas, NoiseReductionCanvas
from braveheart.gui.plots.offset_correction import (
    OffsetCorrectionCanvas,
    OffsetVmCanvas,
)
from braveheart.gui.plots.pacing_interp import (
    PacingDetectionCanvas,
    PacingInterpCanvas,
)
from braveheart.gui.plots.threshold_detection import ThresholdCanvas

if TYPE_CHECKING:
    from collections.abc import Callable

    from braveheart.gui.controller import Controller
    from braveheart.gui.state import AppState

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

# -- pacing indicator (view-layer chrome; NOT a theme Palette entry, which holds
# RGB floats for matplotlib/pyqtgraph content only). The MATLAB yellow/grey are
# fixed, theme-invariant signifiers. Glyph = U+2301 "electric arc" lightning.
_PACING_GLYPH = "⌁"
_PACING_YELLOW = "#FFFF00"
_PACING_GREY = "#aaaaaa"


class LoadPanel(QGroupBox):
    """Section 1: the load bar + filtering/pacing controls."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__("Initialize/Load ECG", parent)
        set_bold(self)
        self.controller = controller

        # Signal-data readouts, assigned via setattr in _build_signal_data below;
        # declared here so the refresh handler type-checks.
        self.freq_txt: QLabel
        self.num_samples_txt: QLabel
        self.duration_txt: QLabel
        self.sample_time_txt: QLabel

        # Two columns (not stacked rows) so the panel is only as tall as the taller
        # column. Left = path + load controls + Filtering; right = Signal Data + Pacing.
        root = QHBoxLayout(self)
        root.setContentsMargins(6, 2, 6, 2)
        root.setSpacing(6)

        left = QVBoxLayout()
        left.setSpacing(4)
        left.addLayout(self._build_load_controls())
        left.addWidget(self._build_filtering())
        left.addStretch(1)

        right = QVBoxLayout()
        right.setSpacing(4)
        right.addWidget(self._build_signal_data())
        right.addWidget(self._build_pacing())
        right.addStretch(1)

        root.addLayout(left, stretch=1)
        root.addLayout(right)

        # -- wiring (B1) -------------------------------------------------------
        # Format display name -> loader key + extension, for the picker + load call.
        self._formats = {f.display_name: f for f in resources.ecg_formats()}
        self.load_button.clicked.connect(self._on_load_clicked)
        self.reload_button.clicked.connect(self._on_reload_clicked)
        self.prev_button.clicked.connect(self._on_prev_clicked)
        self.next_button.clicked.connect(self._on_next_clicked)
        self.path_edit.returnPressed.connect(self._on_reload_clicked)
        self.controller.state_changed.connect(self._refresh_signal_info)
        # Section-1 filtering/transform widgets are read by params.to_annoparams via
        # the controller's provider (C1); no per-widget wiring is needed here.

        # Pacing-method mutual exclusion (= MATLAB spike_removal_old / cwt_pacing /
        # interpolate callbacks): the legacy Width Filter and the CWT method group
        # (CWT Spike Filter + Interpolate) are mutually exclusive.
        self.width_filter_check.toggled.connect(self._on_width_filter_toggled)
        self.cwt_spike_check.toggled.connect(self._on_cwt_toggled)
        self.interpolate_check.toggled.connect(self._on_interpolate_toggled)

        # Wavelet enable-coupling (C2, = MATLAB wavelet_filter_box_Callback /
        # wavelet_filter_box_lf_Callback): each checkbox gates its own type+level
        # dropdowns. Connect then sync the initial state.
        self.wavelet_lp_check.toggled.connect(self.refresh_filter_enable)
        self.wavelet_hp_check.toggled.connect(self.refresh_filter_enable)
        self.refresh_filter_enable()

        # Diagnostic popups (H1): Filtering opens the Noise Reduction overlay + noise
        # bars, Threshold opens the R-peak threshold tuner. Each launched window is
        # retained so Qt does not garbage-collect it; both gate on a loaded signal.
        # (Offsets maps to a different, non-H1 figure and stays inert.)
        self._figure_windows: list[QWidget] = []
        self.offsets_button.clicked.connect(self._open_offsets)
        self.filtering_button.clicked.connect(self._open_noise_reduction)
        self.threshold_button.clicked.connect(self._open_threshold)
        self.show_spikes_button.clicked.connect(self._open_pacing_interp)
        self.controller.state_changed.connect(self._update_diag_enabled)
        self.controller.file_loaded.connect(self._update_diag_enabled)
        self._update_diag_enabled()

    # -- Load (B1) -------------------------------------------------------------

    def _current_fmt_key(self) -> str:
        """Loader key for the currently-selected ECG format dropdown entry."""
        return self._formats[self.ecg_format_combo.currentText()].key

    def _cwt(self) -> bool:
        return self.cwt_spike_check.isChecked()

    # -- pacing-method mutual exclusion ----------------------------------------
    # Every handler only ever *unchecks* a sibling (sets it False), and the False
    # transitions are no-ops here, so the cascade always terminates — no re-entrancy
    # guard needed.

    def _on_width_filter_toggled(self, checked: bool) -> None:  # noqa: FBT001
        """Legacy Width Filter excludes the CWT group (= spike_removal_old callback)."""
        if checked:
            self.cwt_spike_check.setChecked(False)
            self.interpolate_check.setChecked(False)

    def _on_cwt_toggled(self, checked: bool) -> None:  # noqa: FBT001
        """CWT excludes Width; turning CWT off clears its Interpolate sub-option."""
        if checked:
            self.width_filter_check.setChecked(False)
        else:
            self.interpolate_check.setChecked(False)

    def _on_interpolate_toggled(self, checked: bool) -> None:  # noqa: FBT001
        """Interpolate is in the CWT group, so it also excludes Width.

        MATLAB leaves this callback empty; unchecking Width here is the requested UX
        fix (§4) so Interpolate is mutually exclusive with Width too.
        """
        if checked:
            self.width_filter_check.setChecked(False)

    # -- wavelet enable-coupling (C2) ------------------------------------------

    def refresh_filter_enable(self) -> None:
        """Grey each wavelet type+level dropdown when its checkbox is unchecked.

        Ports ``wavelet_filter_box_Callback`` (low-pass) /
        ``wavelet_filter_box_lf_Callback`` (high-pass). Public so Reset can re-sync
        after ``params.from_annoparams`` (= ``push_guiparams`` duplicating the enable
        logic). Takes no arguments — Qt drops the ``toggled(bool)`` payload.
        """
        lp = self.wavelet_lp_check.isChecked()
        self.wavelet_lp_combo.setEnabled(lp)
        self.wavelet_lp_level.setEnabled(lp)
        hp = self.wavelet_hp_check.isChecked()
        self.wavelet_hp_combo.setEnabled(hp)
        self.wavelet_hp_level.setEnabled(hp)

    def _on_load_clicked(self) -> None:
        """Browse for an ECG file in the selected format and load it."""
        fmt = self._formats[self.ecg_format_combo.currentText()]
        caption = f"Open {fmt.display_name}"
        pattern = f"{fmt.display_name} (*{fmt.extension});;All files (*)"
        path, _ = QFileDialog.getOpenFileName(self, caption, "", pattern)
        if not path:  # user cancelled
            return
        self._guarded(
            lambda: self.controller.load(
                path,
                fmt.key,
                load_dir=self.load_dir_check.isChecked(),
                cwt=self._cwt(),
            )
        )

    def _on_reload_clicked(self) -> None:
        """Reprocess the path in the (editable) path box — MATLAB Reload."""
        path = self.path_edit.text().strip()
        if not path:
            return
        self._guarded(
            lambda: self.controller.reload(
                path, self._current_fmt_key(), cwt=self._cwt()
            )
        )

    def _on_prev_clicked(self) -> None:
        self._guarded(
            lambda: self.controller.prev_file(
                fmt=self._current_fmt_key(), cwt=self._cwt()
            )
        )

    def _on_next_clicked(self) -> None:
        self._guarded(
            lambda: self.controller.next_file(
                fmt=self._current_fmt_key(), cwt=self._cwt()
            )
        )

    def _guarded(self, action: Callable[[], None]) -> None:
        """Run a load action, surfacing loader/parse errors in a dialog."""
        try:
            action()
        except Exception as exc:  # noqa: BLE001  (parse/format/OS errors)
            QMessageBox.critical(
                self, "Load failed", f"Could not load the file:\n{exc}"
            )

    # -- diagnostic popups (H1) ------------------------------------------------

    def _open_offsets(self) -> None:
        """Open the Offsets (raw-vs-corrected) 12-lead grid + the VM detail figure."""
        self._retain(open_figure_window(OffsetCorrectionCanvas(self.controller)))
        self._retain(open_figure_window(OffsetVmCanvas(self.controller)))

    def _open_noise_reduction(self) -> None:
        """Open the Noise Reduction overlay + the HF/LF noise-estimate bars."""
        self._retain(open_figure_window(NoiseReductionCanvas(self.controller)))
        self._retain(open_figure_window(NoiseBarsCanvas(self.controller)))

    def _open_threshold(self) -> None:
        """Open the R-peak threshold tuner (reads the live pkthresh/maxBPM)."""
        self._retain(open_figure_window(ThresholdCanvas(self.controller)))

    def _open_pacing_interp(self) -> None:
        """Open the pacing-spike figures (``pacer_interpolation_button_Callback``).

        MATLAB shows two figures: the **Z-cutoff detection** figure whenever CWT spike
        removal is on (its outer gate), and the **interpolation overlay** only when
        interpolation is on and pacing was found. Mirror both: gate the detection figure
        on CWT removal (a hint if it is off), then open the overlay too when its gate is
        also met.
        """
        if self.controller.pacing_detection_diagnostics() is None:
            QMessageBox.information(
                self,
                "No pacing detection to show",
                "Enable the CWT Spike Filter, then load an ECG to see the pacing-spike "
                "detection (and Interpolate to also see the interpolation figure).",
            )
            return
        self._retain(open_figure_window(PacingDetectionCanvas(self.controller)))
        if self.controller.pacing_interp_diagnostics() is not None:
            self._retain(open_figure_window(PacingInterpCanvas(self.controller)))

    def _retain(self, window: QWidget) -> None:
        """Keep a launched window alive; drop it once the user closes it."""
        self._figure_windows.append(window)
        window.destroyed.connect(lambda: self._forget(window))

    def _forget(self, window: QWidget) -> None:
        if window in self._figure_windows:
            self._figure_windows.remove(window)

    def _update_diag_enabled(self) -> None:
        """Offsets/Filtering/Threshold/Show need a loaded signal (raw+filtered)."""
        loaded = self.controller.state.is_loaded
        self.offsets_button.setEnabled(loaded)
        self.filtering_button.setEnabled(loaded)
        self.threshold_button.setEnabled(loaded)
        self.show_spikes_button.setEnabled(loaded)

    def _refresh_signal_info(self) -> None:
        """Fill the signal-data readouts + path/counter/pacing from the state."""
        state = self.controller.state
        ecg = state.ecg
        if ecg is None:
            return
        self.freq_txt.setText(f"{ecg.hz:g} Hz")
        self.num_samples_txt.setText(f"{ecg.length()}")
        self.duration_txt.setText(f"{ecg.length() / ecg.hz:g} s")
        self.sample_time_txt.setText(f"{ecg.sample_time():g} ms")
        if state.filename is not None:
            self.path_edit.setText(state.filename)

        total = len(state.file_list) or 1
        self.file_counter.setText(f"# {state.file_index + 1} / {total}")
        self.prev_button.setEnabled(state.file_index > 0)
        self.next_button.setEnabled(state.file_index < total - 1)
        self._refresh_pacing(state)

    def _refresh_pacing(self, state: AppState) -> None:
        """Render the 3-state yellow-lightning pacing indicator + lead count.

        Ports MATLAB's ``reload_Callback`` indicator: yellow bold bolt when at least
        ``pacer_spike_num`` leads are paced, a faint grey bolt when some (but below
        threshold), otherwise blank. Trivial view logic — the ``sum`` and threshold
        both come straight off already-computed ``AppState`` fields.
        """
        ispaced = state.lead_ispaced
        total = sum(ispaced.values()) if ispaced else 0
        threshold = state.aps.pacer_spike_num if state.aps is not None else 2
        if total >= threshold and total > 0:
            self.pacing_indicator.setText(_PACING_GLYPH)
            self.pacing_indicator.setStyleSheet(
                f"background-color: {_PACING_YELLOW}; color: black; font-weight: bold;"
            )
            self.paced_count_label.setText(str(total))
        elif total > 0:
            self.pacing_indicator.setText(_PACING_GLYPH)
            self.pacing_indicator.setStyleSheet(f"color: {_PACING_GREY};")
            self.paced_count_label.setText(str(total))
        else:
            self.pacing_indicator.setText("")
            self.pacing_indicator.setStyleSheet("")
            self.paced_count_label.setText("")

    # -- top: path + format/transform + batch + load buttons -------------------

    def _build_load_controls(self) -> QVBoxLayout:
        col = QVBoxLayout()
        col.setSpacing(4)

        path_row = QHBoxLayout()
        path_row.addWidget(set_bold(QLabel("Path:")))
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

        self.batch_button = set_bold(QPushButton("Batch"))
        self.batch_button.setMaximumWidth(52)
        self.batch_button.setMinimumHeight(BATCH_BUTTON_HEIGHT)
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
        self.reload_button = set_bold(QPushButton("Reload"))
        self.load_button = set_bold(QPushButton("Load"))
        for b in (self.reload_button, self.load_button):
            b.setMinimumHeight(LOAD_BUTTON_HEIGHT)
            load_row.addWidget(b)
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

    def _build_signal_data(self) -> QFrame:
        # A bordered, caption-less frame (reclaims the title band); readouts are
        # tiny, and Dur / 1 Samp share one row.
        box = QFrame()
        box.setFrameShape(QFrame.Shape.StyledPanel)
        grid = QGridLayout(box)
        grid.setContentsMargins(6, 1, 6, 1)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(2)

        def _value(text: str, attr: str) -> QLabel:
            value_label = QLabel(text)
            setattr(self, attr, value_label)
            return value_label

        labels = [
            QLabel("Sampling Frequency:"),
            QLabel("# Samples:"),
            QLabel("Dur:"),
            QLabel("1 Samp:"),
        ]
        grid.addWidget(labels[0], 0, 0)
        grid.addWidget(_value("0000 Hz", "freq_txt"), 0, 1)
        grid.addWidget(labels[1], 1, 0)
        grid.addWidget(_value("0000000", "num_samples_txt"), 1, 1)
        # Dur / 1 Samp share a row, packed together (not spread across the grid).
        dur_row = QHBoxLayout()
        dur_row.setSpacing(4)
        dur_row.addWidget(labels[2])
        dur_row.addWidget(_value("000 s", "duration_txt"))
        dur_row.addSpacing(10)
        dur_row.addWidget(labels[3])
        dur_row.addWidget(_value("0.000 ms", "sample_time_txt"))
        dur_row.addStretch(1)
        grid.addLayout(dur_row, 2, 0, 1, 2)
        # Trailing spacer row so the readouts top-pack against the taller neighbour.
        grid.setRowStretch(grid.rowCount(), 1)

        # Shrink the whole subtree, then bold the labels (values stay tiny non-bold).
        tiny_tree(box)
        for lbl in labels:
            set_bold(lbl)
        return box

    # -- Filtering and Peak Detection sub-box ----------------------------------

    def _build_filtering(self) -> QGroupBox:
        box = QGroupBox("Filtering and Peak Detection")
        grid = QGridLayout(box)
        grid.setContentsMargins(6, 2, 6, 4)
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(6)

        # Row 0: low-pass wavelet
        self.wavelet_lp_check = set_bold(QCheckBox("Wavelet Low Pass:"))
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
        self.wavelet_hp_check = set_bold(QCheckBox("Wavelet High Pass:"))
        self.wavelet_hp_check.setChecked(True)
        self.wavelet_hp_combo = make_combo(WAVELETS, 7)  # default "db4"
        self.wavelet_hp_level = make_combo(HP_LEVELS, 4)  # default "10"
        grid.addWidget(self.wavelet_hp_check, 1, 0)
        grid.addWidget(self.wavelet_hp_combo, 1, 1)
        grid.addWidget(QLabel("Level:"), 1, 2)
        grid.addWidget(self.wavelet_hp_level, 1, 3)
        self.hpf_freq_label = QLabel("HPF:  freq")
        grid.addWidget(self.hpf_freq_label, 1, 4)
        grid.setColumnStretch(4, 1)

        # Row 2: baseline + peak-detection params + diagnostic buttons on one line.
        # Two-line captions ("Max\nbpm" etc.) halve their width to fit the buttons.
        self.baseline_check = set_bold(QCheckBox("Baseline Correct"))
        self.baseline_check.setChecked(True)

        # Small + bold captions, collected so their tiny size can be re-applied after
        # tiny_title (which pins direct children back to base size; bold survives).
        stacked_labels: list[QLabel] = []

        def _stacked(text: str) -> QLabel:
            label = set_bold(QLabel(text))
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            stacked_labels.append(label)
            return label

        self.maxbpm_edit = numeric_edit("150", width=34)
        self.pkthresh_edit = numeric_edit("95", width=34)
        self.pkfilter_check = QCheckBox()
        self.offsets_button = QPushButton("Offsets")
        self.filtering_button = QPushButton("Filtering")
        self.threshold_button = QPushButton("Threshold")

        row = QHBoxLayout()
        row.setSpacing(3)
        row.addWidget(self.baseline_check)
        row.addWidget(_stacked("Max\nbpm"))
        row.addWidget(self.maxbpm_edit)
        row.addWidget(_stacked("Peak\nThresh"))
        row.addWidget(self.pkthresh_edit)
        row.addWidget(_stacked("Peak\nFilter"))
        row.addWidget(self.pkfilter_check)
        row.addSpacing(6)
        for b in (self.offsets_button, self.filtering_button, self.threshold_button):
            row.addWidget(b)
        row.addStretch(1)
        grid.addLayout(row, 2, 0, 1, 5)
        # Trailing spacer row so the rows top-pack against the taller neighbour.
        grid.setRowStretch(grid.rowCount(), 1)
        tiny_title(box)  # caption tiny; contents stay readable
        # Re-apply tiny to the secondary labels *after* tiny_title reset them to base.
        tiny(self.hf_freq_label)
        tiny(self.hpf_freq_label)
        for lb in stacked_labels:
            tiny(lb)  # small + bold Max-bpm / Peak-Thresh / Peak-Filter captions
        return box

    # -- Pacing Spike Removal sub-box ------------------------------------------

    def _build_pacing(self) -> QGroupBox:
        box = QGroupBox("Pacing Spike Removal")
        grid = QGridLayout(box)
        grid.setContentsMargins(6, 1, 6, 2)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(2)

        # Row 0: CWT checkbox + (right) the paced-count and the yellow lightning
        # "is-paced" indicator (both inert until B2) — no dedicated blank row.
        self.cwt_spike_check = QCheckBox("CWT Spike Filter")
        self.paced_count_label = QLabel("0")
        self.pacing_indicator = QLabel("")
        cwt_row = QHBoxLayout()
        cwt_row.setSpacing(4)
        cwt_row.addWidget(self.cwt_spike_check)
        cwt_row.addStretch(1)
        cwt_row.addWidget(self.pacing_indicator)
        cwt_row.addWidget(self.paced_count_label)
        grid.addLayout(cwt_row, 0, 0)

        # Row 1: Interpolate + a modest Show button (not stretched full width).
        self.interpolate_check = set_bold(QCheckBox("Interpolate"))
        self.show_spikes_button = QPushButton("Show")
        self.show_spikes_button.setMaximumWidth(60)
        interp_row = QHBoxLayout()
        interp_row.setSpacing(4)
        interp_row.addWidget(self.interpolate_check)
        interp_row.addStretch(1)
        interp_row.addWidget(self.show_spikes_button)
        grid.addLayout(interp_row, 1, 0)

        # Row 2: the Scale/Z-Cut/Z-Pk/#Leads value grid and the Width-Filter box sit
        # side by side (reference) so the block is only four rows tall — stacking them
        # would make Pacing the tallest element and force Section 1 taller.
        twocol = QHBoxLayout()
        twocol.setSpacing(8)

        left = QGridLayout()
        left.setHorizontalSpacing(4)
        left.setVerticalSpacing(2)
        self.pacer_scale_edit = numeric_edit("1", width=34)
        self.pacer_zcut_edit = numeric_edit("65", width=34)
        self.pacer_zpk_edit = numeric_edit("20", width=34)
        self.pacer_leads_edit = numeric_edit("2", width=34)
        for r, (label, edit) in enumerate(
            (
                ("Scale:", self.pacer_scale_edit),
                ("Z Cut:", self.pacer_zcut_edit),
                ("Z Pk %:", self.pacer_zpk_edit),
                ("# Leads:", self.pacer_leads_edit),
            )
        ):
            left.addWidget(QLabel(label), r, 0)
            left.addWidget(edit, r, 1)
        twocol.addLayout(left)

        # Nested (untitled) width-filter box, to the right of the value grid.
        inner = QGroupBox()
        inner_grid = QGridLayout(inner)
        inner_grid.setContentsMargins(6, 2, 6, 2)
        inner_grid.setHorizontalSpacing(4)
        inner_grid.setVerticalSpacing(2)
        self.width_filter_check = QCheckBox("Width Filter")
        # Checked by default → Annoparams.spike_removal == 1 (the legacy width-based
        # pacer removal batch_calc runs by default); keeps widgets == Annoparams().
        self.width_filter_check.setChecked(True)
        inner_grid.addWidget(self.width_filter_check, 0, 0, 1, 2)
        self.pacing_thresh_edit = numeric_edit("20", width=34)
        self.pacing_width_edit = numeric_edit("20", width=34)
        inner_grid.addWidget(QLabel("Pk %:"), 1, 0)
        inner_grid.addWidget(self.pacing_thresh_edit, 1, 1)
        inner_grid.addWidget(QLabel("Width:"), 2, 0)
        inner_grid.addWidget(self.pacing_width_edit, 2, 1)
        twocol.addWidget(inner)
        twocol.addStretch(1)

        grid.addLayout(twocol, 2, 0)
        grid.setRowStretch(3, 1)
        # Dense secondary pane: whole box (caption + labels + edits) tiny.
        return tiny_tree(box)


__all__ = ["LoadPanel", "WAVELETS", "LP_LEVELS", "HP_LEVELS"]
