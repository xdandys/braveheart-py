"""The main application window.

A three-column assembly of the ten Sections: the left column carries the top-left
logo/Help/About/theme cluster plus Section 2 (rhythm strip) and Section 4 (median
beats); the center carries Section 1 (load bar), Section 3 (annotation controls),
and the Section 5 selector + Section 6 swappable stack; the right column carries the
figure-launch bar (Section 7), the beat editor (Section 8), and the outlier/PVC
removal controls (Section 9). Section 10 (MATLAB's global figure toolbar) is dropped
— chart pan/zoom/cursor is per-canvas (``PORTING-GUI.md`` §3).

The window owns a :class:`Controller` and reacts to its ``theme_changed`` signal
by re-applying the Qt chrome palette, swapping the logo bitmap, and relabeling the
toggle — the "dark mode" behaviour MATLAB's ``darkmode.m`` implements with a
400-line per-widget walk.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from braveheart.core import Annoparams
from braveheart.gui import params, resources
from braveheart.gui.controller import Controller
from braveheart.gui.demographics import apply_demographics, pull_demographics
from braveheart.gui.dialogs.about import AboutDialog
from braveheart.gui.dialogs.batch_progress import BatchProgressDialog
from braveheart.gui.dialogs.demographics_data import DemographicsDataDialog
from braveheart.gui.links import doc_url, open_url
from braveheart.gui.panels import (
    AnnotationPanel,
    BeatEditor,
    DisplaySelector,
    FigureBar,
    InfoStack,
    LoadPanel,
    MedianPanel,
    RemovalPanel,
    RhythmPanel,
)
from braveheart.gui.readouts import refresh_readouts
from braveheart.gui.theme import Theme, apply_compact_chrome, apply_theme
from braveheart.math import matlab_round

# Fixed, non-resizable client size — mirrors the non-resizable MATLAB GUI, sized
# to fit a FullHD screen. HARD LIMIT: this must not grow. It is also a dev-time
# layout budget — a test asserts the layout's content minimum fits inside it (kept
# in the tests, not here, because minimumSizeHint varies with font metrics and must
# not gate a real launch). If a new Section's controls don't fit, tighten the
# layout; do not raise this.
_FIXED_WINDOW_SIZE = QSize(1648, 1011)

# Floor for the left column (rhythm + median). The panels' own minimumSizeHint is
# tiny (~186 px), so without this the column shrinks with its neighbours.
_LEFT_COLUMN_MIN_WIDTH = 640

# Horizontal stretch weights of the three columns (left plots / center controls /
# right editor), tuned so each column gets its share of the fixed 1648 px width.
_COLUMN_STRETCH = (25, 46, 14)

# Placement of the floating "Version x.y.z" label over the logo — right-aligned to
# the wordmark, on the subtitle's baseline in the bottom band of the pixmap.
_VERSION_SUBTITLE_FRAC = 0.90
_VERSION_RIGHT_MARGIN = 2

# Map the Section-3 fiducial-statistics table's (row, col) labels onto BeatStats
# field names — ``<prefix>_<suffix>`` (e.g. ("QRS Duration (ms)", "Med") → qrs_median).
_STAT_ROW_PREFIX = {
    "QRS Duration (ms)": "qrs",
    "JT Interval (ms)": "jt",
    "QT Interval (ms)": "qt",
}
_STAT_COL_SUFFIX = {"Med": "median", "Min": "min", "Max": "max", "IQR": "iqr"}


def _qapp() -> QApplication | None:
    """The running ``QApplication`` (the chrome-theming target), or ``None``."""
    app = QApplication.instance()
    return app if isinstance(app, QApplication) else None


class MainWindow(QMainWindow):
    """BraveHeart's top-level window (A2: Sections 1-4 static shell)."""

    def __init__(self, controller: Controller | None = None) -> None:
        super().__init__()
        self.controller = controller if controller is not None else Controller(self)

        # MATLAB-like compact density (single revert lever — see theme.py).
        app = _qapp()
        if app is not None:
            apply_compact_chrome(app)

        version = resources.app_version()
        self.setWindowTitle(f"BRAVEHEART GUI v{version}")
        self.setWindowIcon(resources.app_icon())

        # -- the Section panels ------------------------------------------------
        self.rhythm_panel = RhythmPanel(self.controller)
        self.median_panel = MedianPanel(self.controller)
        self.load_panel = LoadPanel(self.controller)
        self.annotation_panel = AnnotationPanel(self.controller)
        # The right column (Sections 7-9).
        self.figure_bar = FigureBar(self.controller)
        self.beat_editor = BeatEditor(self.controller)
        self.removal_panel = RemovalPanel(self.controller)
        # The center selector (Section 5) + swappable stack (Section 6).
        self.display_selector = DisplaySelector(self.controller)
        self.info_stack = InfoStack(self.controller)
        self.display_selector.page_selected.connect(self.info_stack.show_page)

        # C1: every Load/Reload/Calculate now pulls its Annoparams from the live
        # Section-1/3/9 widgets (= MATLAB's pull_guiparams over `handles`).
        self.controller.set_params_provider(
            lambda: params.to_annoparams(
                self.load_panel, self.annotation_panel, self.removal_panel
            )
        )

        # C2 cross-panel wiring (presets + Reset touch both the load and annotation
        # panels, so they are wired here rather than inside a single panel).
        self.annotation_panel.preset_combo.activated.connect(self._apply_preset)
        self.annotation_panel.reset_button.clicked.connect(self._on_reset)
        # F2 Import (.anno): spans Section 3 (Import button + All-Auto) and Section 9
        # (Auto boxes, pushed via from_annoparams), so it is wired here like the other
        # cross-panel handlers rather than inside a single panel.
        self.annotation_panel.import_button.clicked.connect(self._on_import)
        # Demographics auto-fill: push the file's age/sex/race onto the Utilities page.
        # On `file_loaded`, NOT `state_changed` — these are user-editable inputs, and
        # Calculate/removal also emit state_changed, which would overwrite whatever the
        # user typed. MATLAB fills them inside the load path only (:3357-3387).
        self.controller.file_loaded.connect(self._refresh_demographics)
        # H3: Demographics "View Data" opens a metadata table (read_xml_metadata_button)
        # — needs a loaded file, so it is gated on is_loaded like the export buttons.
        self.info_stack.utilities_page.view_data_button.clicked.connect(
            self._on_view_data
        )
        self.controller.file_loaded.connect(self._update_view_data_state)
        self.controller.state_changed.connect(self._update_view_data_state)
        self._update_view_data_state()
        # D1: Calculate runs the full analysis; the annotation panel's fiducial-point
        # statistics table fills from the resulting beat_stats (= update_gui_values.m).
        self.annotation_panel.calculate_button.clicked.connect(
            self.controller.calculate
        )
        self.controller.state_changed.connect(self._refresh_statistics)
        # D3: the Section-6 measurement pages (= update_gui_values.m). The pull provider
        # closes C2's dangling loop — Calculate now reads the demographics widgets to
        # build this patient's normal ranges (= pull_gui_demographics.m).
        self.controller.set_demographics_provider(
            lambda: pull_demographics(self.info_stack.utilities_page)
        )
        # H3: Calculate reads the Utilities module checkboxes so a de-selected module
        # is filled with NaN (= module_output's flags struct) instead of computed.
        self.controller.set_module_flags_provider(
            lambda: params.pull_module_flags(self.info_stack.utilities_page)
        )
        self.controller.state_changed.connect(self._refresh_calculations)
        # Unlike MATLAB, the Highlight checkbox is live (readouts._mark_out_of_range):
        # toggling it re-renders the arrows without re-running Calculate.
        self.info_stack.utilities_page.highlight_check.toggled.connect(
            self._refresh_calculations
        )
        # D2: the Section-9 Remove buttons drop the beats Calculate flagged. Inert while
        # the matching "Auto" box is checked — Calculate already removed them by then.
        self.removal_panel.remove_pvcs_button.clicked.connect(
            self.controller.remove_pvcs
        )
        self.removal_panel.remove_outliers_button.clicked.connect(
            self.controller.remove_outliers
        )

        # H2 export. The five buttons span four panels; wired here (the cross-panel
        # site). Each opens a native Save dialog (§4 UX improvement over MATLAB's
        # fixed Dir/File fields), so the write destination is chosen per click.
        # Enable-gating + the Success! reset live in _update_export_state.
        calc_page = self.info_stack.calc_page
        calc_page.export_button.clicked.connect(self._on_export_data)
        calc_page.export_mat_button.clicked.connect(self._on_export_signals)
        self.rhythm_panel.export_button.clicked.connect(self._on_export_xyz_beats)
        self.median_panel.export_button.clicked.connect(self._on_export_xyz_medians)
        self.annotation_panel.export_button.clicked.connect(self._on_export_anno)
        self.controller.state_changed.connect(self._update_export_state)
        self.controller.file_loaded.connect(self._update_export_state)
        self._update_export_state()

        # H5: Batch (folder picker + threaded run), Convert ECG, ECG Splitter — all
        # cross-panel file tools, wired here like the export handlers.
        self.load_panel.batch_button.clicked.connect(self._on_batch)
        util_page = self.info_stack.utilities_page
        util_page.convert_button.clicked.connect(self._on_convert)
        util_page.splitter_button.clicked.connect(self._on_split)
        util_page.open_ecg_button.clicked.connect(self._on_open_ecg)
        util_page.sensitivity_button.clicked.connect(self._on_sensitivity)
        self.controller.file_loaded.connect(self._update_file_tools_state)
        self.controller.state_changed.connect(self._update_file_tools_state)
        self._update_file_tools_state()

        # -- three-column assembly ---------------------------------------------
        left = QVBoxLayout()
        left.addLayout(self._build_header())
        left.addWidget(self.rhythm_panel, stretch=1)
        left.addWidget(self.median_panel, stretch=1)

        center = QVBoxLayout()
        center.addWidget(self.load_panel)
        center.addWidget(self.annotation_panel)
        center.addWidget(self.display_selector)
        center.addWidget(self.info_stack, stretch=1)

        right = QVBoxLayout()
        right.addWidget(self.figure_bar)
        right.addWidget(self.beat_editor, stretch=1)  # tall; fills remaining height
        right.addWidget(self.removal_panel)

        for col in (left, center, right):
            col.setSpacing(4)
        # Keep the two stacked center sections close — the group-box title band
        # already separates them, and the headroom is better spent inside the groups.
        center.setSpacing(2)
        root = QHBoxLayout()
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(4)
        root.addLayout(left, stretch=_COLUMN_STRETCH[0])
        root.addLayout(center, stretch=_COLUMN_STRETCH[1])
        root.addLayout(right, stretch=_COLUMN_STRETCH[2])

        # Pin the dense control panels to their full sizeHint width. Their default
        # minimumSizeHint under-reports (the plot frames / beat list report ~0), which
        # would let the 3-column layout squeeze a column into clipping. Measured under
        # the active font, so this self-adjusts to the platform's metrics; the widest
        # right-column panel fixes that column's horizontal budget.
        for panel in (
            self.load_panel,
            self.annotation_panel,
            self.figure_bar,
            self.beat_editor,
            self.removal_panel,
        ):
            panel.setMinimumWidth(panel.sizeHint().width())

        # Keep the left column comfortably wide regardless of the header size.
        self.rhythm_panel.setMinimumWidth(_LEFT_COLUMN_MIN_WIDTH)
        self.median_panel.setMinimumWidth(_LEFT_COLUMN_MIN_WIDTH)

        central = QWidget()
        central.setLayout(root)
        self.setCentralWidget(central)

        # Signals + initial paint (also pins the logo's minimum width).
        self.controller.theme_changed.connect(self._apply_theme)
        self._apply_theme()

        # Lock the window non-resizable at the fixed budget (min == max), matching
        # the MATLAB GUI (see _FIXED_WINDOW_SIZE).
        self.setFixedSize(_FIXED_WINDOW_SIZE)

        # H5: app-wide shortcuts (needs help_button, built above) + screen centering
        # (= center_gui_figure.m — the §3 one-liner).
        self._install_shortcuts()
        self._center_on_screen()

    def _center_on_screen(self) -> None:
        """Center the fixed-size window on its screen's available geometry."""
        screen = self.screen()
        if screen is None:
            return
        frame = self.frameGeometry()
        frame.moveCenter(screen.availableGeometry().center())
        self.move(frame.topLeft())

    # -- C2 parameter-panel interactions ---------------------------------------

    def _apply_preset(self, index: int) -> None:
        """Push a fiducial-search preset onto the load + annotation edits.

        Ports ``preset_fidpts_Callback``: ``search_presets.csv`` row → the six QRS/T
        detection edits (pkthresh + maxBPM live on the load panel, the four widths on
        the annotation panel). Wired to ``activated`` (user selection only), so Reset's
        programmatic index change does not re-apply a preset.
        """
        preset = resources.search_presets()[index]
        self.load_panel.pkthresh_edit.setText(str(preset.pkthresh))
        self.load_panel.maxbpm_edit.setText(str(preset.max_bpm))
        self.annotation_panel.qr_width_edit.setText(str(preset.qr_width))
        self.annotation_panel.rs_width_edit.setText(str(preset.rs_width))
        self.annotation_panel.st_start_edit.setText(str(preset.st_start))
        self.annotation_panel.st_end_edit.setText(str(preset.st_end))

    def _on_reset(self) -> None:
        """Restore every parameter widget to the ``Annoparams()`` defaults.

        Ports ``reset_Callback``: push default params (= ``push_guiparams``), re-sync
        the enable-couplings (``push_guiparams`` duplicates that logic), and reset the
        preset dropdown to its first entry. MATLAB's extra force-``Enable``-``on`` block
        is intentionally skipped — nothing in the port disables those controls (§4).
        """
        params.from_annoparams(
            Annoparams(), self.load_panel, self.annotation_panel, self.removal_panel
        )
        self.load_panel.refresh_filter_enable()
        self.annotation_panel.refresh_autowidth_enable()
        # activated (not currentIndexChanged) → this does not re-apply a preset.
        self.annotation_panel.preset_combo.setCurrentIndex(0)

    def _on_import(self) -> None:
        """Import an ``.anno`` sidecar — MATLAB ``import_fidpts_button_Callback``.

        Parse the file (``read_anno`` forces the removal flags off), push its params
        onto the Section-1/3/9 widgets, uncheck All-Auto, then adopt any beats it
        carries. The push must precede ``set_manual_beats`` — the recompute reads the
        params back through the C1 provider, so the widgets have to hold the file's
        values first (MATLAB's ``push_guiparams`` precedes its ``batch_calc``).
        ``from_annoparams`` already unchecks the Section-9 Auto boxes (the pushed
        ``outlier_removal``/``pvc_removal`` are 0); All-Auto is a UI meta-control with
        no ``Annoparams`` field, so it is unchecked explicitly (``:2644``).
        """
        path, _ = QFileDialog.getOpenFileName(
            self, "Import Annotations", "", "Annotation files (*.anno);;All files (*)"
        )
        if not path:  # user cancelled
            return
        try:
            aps, beats = self.controller.read_anno(path)
            params.from_annoparams(
                aps, self.load_panel, self.annotation_panel, self.removal_panel
            )
            self.annotation_panel.all_auto_check.setChecked(False)
            self.controller.set_manual_beats(beats)
        except Exception as exc:  # noqa: BLE001 (parse/format/OS errors → dialog)
            QMessageBox.critical(
                self, "Import failed", f"Could not import annotations:\n{exc}"
            )

    def _refresh_demographics(self) -> None:
        """Auto-fill the Utilities-page demographics from the loaded file (C2)."""
        demo = self.controller.state.file_demographics
        if demo is not None:
            apply_demographics(self.info_stack.utilities_page, demo)

    def _on_view_data(self) -> None:
        """Open the demographics metadata table for the loaded file (H3)."""
        demo = self.controller.state.file_demographics
        if demo is None:
            return
        DemographicsDataDialog(demo, self).exec()

    def _update_view_data_state(self) -> None:
        """Enable "View Data" only once a file is loaded (it reads its metadata)."""
        self.info_stack.utilities_page.view_data_button.setEnabled(
            self.controller.state.is_loaded
        )

    def _refresh_statistics(self) -> None:
        """Sync the Section-3 QRS/JT/QT × Med/Min/Max/IQR table to beat_stats (D1).

        The ``stat_labels`` dict is keyed by ``(row_name, col_name)``; each maps onto a
        ``BeatStats`` field ``<prefix>_<suffix>`` (e.g. ``qrs_median``). When results
        clear (Load/Reload = ``clear_GEH_calculations``) the table resets to ``0``.
        """
        stats = self.controller.state.beat_stats
        for (row_name, col_name), label in self.annotation_panel.stat_labels.items():
            if stats is None:
                label.setText("0")
                continue
            field = f"{_STAT_ROW_PREFIX[row_name]}_{_STAT_COL_SUFFIX[col_name]}"
            value = getattr(stats, field)  # MATLAB round() = update_gui_values.m
            label.setText("NaN" if value != value else str(int(matlab_round(value))))

    def _refresh_calculations(self) -> None:
        """Sync the three Section-6 measurement pages to the results (D3).

        Owned by the window rather than a panel because one MATLAB function
        (``update_gui_values.m``) spans three pages and its arrow pass is gated by a
        checkbox on a fourth.
        """
        refresh_readouts(
            self.controller.state,
            self.info_stack.calc_page,
            self.info_stack.speed_page,
            self.info_stack.morphology_page,
            highlight=self.info_stack.utilities_page.highlight_check.isChecked(),
        )

    # -- export (H2) -----------------------------------------------------------

    def _save_path(self, caption: str, default_name: str, file_filter: str) -> str:
        """Run a native Save dialog, defaulting into the loaded file's folder.

        Returns the chosen path (``""`` if cancelled). The default filename
        reproduces MATLAB's naming (input stem + suffix) so accepting it gives the
        familiar result, while the user is free to save anywhere.
        """
        state = self.controller.state
        start = default_name
        if state.filename is not None:
            start = str(Path(state.filename).parent / default_name)
        path, _ = QFileDialog.getSaveFileName(self, caption, start, file_filter)
        return path

    def _input_stem(self) -> str:
        """The loaded file's basename without extension (``export`` if unloaded)."""
        state = self.controller.state
        return Path(state.filename).stem if state.filename else "export"

    def _on_export_data(self) -> None:
        """Save the results row (CSV/XLSX) via a dialog, then show "Success!".

        The results CSV **appends** (= ``export_button_Callback``): picking an existing
        file adds a row rather than replacing it. The format follows the chosen
        extension (or the selected filter when none is typed).
        """
        state = self.controller.state
        if not state.is_calculated:
            return
        calc_page = self.info_stack.calc_page
        path_str = self._save_path(
            "Export Results",
            "braveheart_output.csv",
            "CSV files (*.csv);;Excel files (*.xlsx)",
        )
        if not path_str:
            return
        path = Path(path_str)
        fmt = path.suffix.lower()
        if fmt not in (".csv", ".xlsx"):
            fmt = ".csv"
            path = path.with_suffix(fmt)
        try:
            self.controller.export_results(
                path, fmt=fmt, note=calc_page.note_edit.text()
            )
        except Exception as exc:  # noqa: BLE001 (OS/write errors → dialog)
            QMessageBox.critical(self, "Export failed", f"Could not export:\n{exc}")
            return
        calc_page.success_label.setVisible(True)

    def _on_export_signals(self) -> None:
        """Save the ``_data.mat`` bundle via a dialog — ``export_mat_data_button``."""
        if not self.controller.state.is_calculated:
            return
        path = self._save_path(
            "Export Signals", f"{self._input_stem()}_data.mat", "MATLAB data (*.mat)"
        )
        if path:
            self.controller.export_signals_mat(
                Path(path), note=self.info_stack.calc_page.note_edit.text()
            )

    def _on_export_xyz_beats(self) -> None:
        """Save the full-length VCG waveforms (.mat + .csv) via a dialog."""
        if not self.controller.state.is_loaded:
            return
        path = self._save_path(
            "Export XYZ Beats",
            f"{self._input_stem()}_xyz_beats.mat",
            "MATLAB data (*.mat);;CSV files (*.csv)",
        )
        if path:
            self.controller.export_xyz_beats(Path(path))

    def _on_export_xyz_medians(self) -> None:
        """Save the median-beat waveforms (.mat + .csv) via a dialog."""
        if not self.controller.state.is_calculated:
            return
        path = self._save_path(
            "Export Median Beats",
            f"{self._input_stem()}_medians.mat",
            "MATLAB data (*.mat);;CSV files (*.csv)",
        )
        if path:
            self.controller.export_xyz_medians(Path(path))

    def _on_export_anno(self) -> None:
        """Save an ``.anno`` (+ beats if Include-Beats) via a dialog."""
        if not self.controller.state.is_calculated:
            return
        path = self._save_path(
            "Export Annotations",
            f"{self._input_stem()}.anno",
            "Annotation files (*.anno)",
        )
        if path:
            self.controller.export_anno(
                Path(path),
                include_beats=self.annotation_panel.include_beats_check.isChecked(),
            )

    def _update_export_state(self) -> None:
        """Gate the five export buttons + reset the Success! indicator.

        Runs on ``state_changed`` and ``file_loaded``: any Calculate/edit/removal/load
        hides "Success!" so it only ever reflects the most recent export. xyz-beats
        needs only the filtered VCG (present at Load); the rest need results.
        """
        state = self.controller.state
        calc_page = self.info_stack.calc_page
        calc_page.export_button.setEnabled(state.is_calculated)
        calc_page.export_mat_button.setEnabled(state.is_calculated)
        self.median_panel.export_button.setEnabled(state.is_calculated)
        self.annotation_panel.export_button.setEnabled(state.is_calculated)
        self.rhythm_panel.export_button.setEnabled(state.is_loaded)
        calc_page.success_label.setVisible(False)

    # -- batch / convert / split (H5) ------------------------------------------

    def _batch_params(self) -> dict[str, object]:
        """Assemble the ``run_batch`` keyword args from the live widgets.

        Mirrors ``batch_load_button_Callback``: the ECG format + the four inline
        load-panel batch checkboxes + the Utilities cores combo + the params/
        module-flag providers. Output stays ``.csv`` (``run_batch`` rejects ``.xlsx``).
        """
        load = self.load_panel
        util = self.info_stack.utilities_page
        workers = (
            int(util.num_cores_combo.currentText())
            if load.parallel_check.isChecked()
            else 1
        )
        note = self.info_stack.calc_page.note_edit.text().strip() or "batchGUI"
        return {
            "format": load._current_fmt_key(),
            "output_ext": ".csv",
            "note": note,
            "workers": workers,
            "aps": params.to_annoparams(
                load, self.annotation_panel, self.removal_panel
            ),
            "flags": params.pull_module_flags(util),
            "save_annotations": load.annos_check.isChecked(),
            "save_figures": load.figs_check.isChecked(),
            "save_data": load.data_check.isChecked(),
        }

    def _on_batch(self) -> None:
        """Pick a folder and run the batch on a worker thread — MATLAB Batch button.

        The options come from the inline load-panel checkboxes + Utilities widgets
        (no options dialog); the folder picker is raised here (MATLAB raises it inside
        the runner). A modal :class:`BatchProgressDialog` drives the run.
        """
        folder = QFileDialog.getExistingDirectory(self, "Select ECG Folder for Batch")
        if not folder:
            return
        BatchProgressDialog(Path(folder), self._batch_params(), self).exec()

    def _on_convert(self) -> None:
        """Convert ECG(s) to unformatted .txt — ``convert_format_button_Callback``."""
        from braveheart.gui.dialogs.convert import run_convert

        run_convert(self)

    def _on_split(self) -> None:
        """Split the loaded ECG at a sample — ``launch_ecgsplit_button_Callback``."""
        from braveheart.gui.dialogs.ecg_split import run_split

        run_split(self)

    def _on_open_ecg(self) -> None:
        """Open the loaded ECG file in the OS default viewer (``open_ecg_file_button``).

        MATLAB calls ``open_ext_file(handles.filename)``; the Qt-native equivalent is
        ``QDesktopServices.openUrl`` — the same idiom the Utilities info buttons use.
        """
        path = self.controller.state.filename
        if path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _on_sensitivity(self) -> None:
        """Fiducial sensitivity analysis → CSV (``sensitivity_analysis_button``).

        Reads the step (ms) from the Utilities textbox, converts to samples via the
        median-VCG rate (``round(ms / (1000/hz))`` = MATLAB), sweeps Q/S/Tend through
        the controller, writes ``<stem>_sensitivity_analysis.csv`` via a Save dialog,
        then shows the "Complete" message box (= MATLAB ``msgbox``).
        """
        from braveheart.pipeline.sensitivity import write_sensitivity_csv

        state = self.controller.state
        if not state.is_calculated or state.median_vcg is None:
            return
        util = self.info_stack.utilities_page
        try:
            ms = float(util.inputs["sensitivity_step_txt"].text())
        except (KeyError, ValueError):
            return
        step = int(matlab_round(ms / (1000.0 / state.median_vcg.hz)))
        if step < 1:
            QMessageBox.warning(
                self,
                "Sensitivity",
                "Step must be at least one sample; increase the ms value.",
            )
            return
        table = self.controller.sensitivity_table(step)
        if table is None:
            return
        path = self._save_path(
            "Save Sensitivity Analysis",
            f"{self._input_stem()}_sensitivity_analysis.csv",
            "CSV (*.csv)",
        )
        if not path:
            return
        try:
            write_sensitivity_csv(path, table)
        except OSError as exc:
            QMessageBox.critical(self, "Sensitivity failed", f"Could not write:\n{exc}")
            return
        QMessageBox.information(self, "Sensitivity", "Sensitivity Analysis Complete")

    def _update_file_tools_state(self) -> None:
        """Enable Convert/Split/Open once loaded; Sensitivity once Calculate has run."""
        state = self.controller.state
        loaded = state.is_loaded
        util = self.info_stack.utilities_page
        util.convert_button.setEnabled(loaded)
        util.splitter_button.setEnabled(loaded)
        util.open_ecg_button.setEnabled(loaded)
        util.sensitivity_button.setEnabled(state.is_calculated)

    # -- keyboard shortcuts (H5) -----------------------------------------------

    def _install_shortcuts(self) -> None:
        """Bind the MATLAB ``WindowKeyPressFcn`` shortcut map to the existing handlers.

        Each fires the same handler as its button, so behaviour matches exactly; the
        controller/panel handlers already no-op when not applicable (unloaded, no
        beats, at a list end), so a shortcut pressed while its action is unavailable is
        harmless — no per-shortcut enable guard needed (= MATLAB's ``Enable`` checks).
        """
        load = self.load_panel
        editor = self.beat_editor
        bindings: list[tuple[str, object]] = [
            ("Ctrl+E", self.controller.calculate),
            ("Ctrl+S", self._on_export_data),
            ("Ctrl+L", load._on_load_clicked),
            ("Ctrl+R", load._on_reload_clicked),
            ("Ctrl+B", self._on_batch),
            ("Ctrl+Right", load._on_next_clicked),
            ("Ctrl+Left", load._on_prev_clicked),
            ("Ctrl+Down", lambda: editor._step(1)),
            ("Ctrl+Up", lambda: editor._step(-1)),
            ("Ctrl+D", self.controller.delete_beat),
            ("Ctrl+A", self._toggle_all_auto),
            ("F1", self.help_button.click),
        ]
        self._shortcuts: list[QShortcut] = []
        for keys, handler in bindings:
            sc = QShortcut(QKeySequence(keys), self)
            sc.activated.connect(handler)
            self._shortcuts.append(sc)

    def _toggle_all_auto(self) -> None:
        """Flip All-Auto + both Section-9 Auto boxes together (``gui.m:5886-5897``)."""
        new_state = not self.annotation_panel.all_auto_check.isChecked()
        self.annotation_panel.all_auto_check.setChecked(new_state)
        self.removal_panel.auto_outliers_check.setChecked(new_state)
        self.removal_panel.auto_pvc_check.setChecked(new_state)

    # -- top-left logo / Help / About / theme cluster --------------------------

    def _build_header(self) -> QHBoxLayout:
        self._logo = QLabel()
        self._logo.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)

        # The version string floats on the logo (child of the pixmap label), as in
        # MATLAB; positioned in _position_version().
        self._version_label = QLabel(f"Version {resources.app_version()}", self._logo)
        # Bold via QFont, not QSS — a QSS rule would detach the label from the
        # palette and leave its text dark-on-dark in dark mode.
        bold = self._version_label.font()
        bold.setBold(True)
        self._version_label.setFont(bold)
        self._version_label.adjustSize()

        self.help_button = QPushButton("Help")
        # Help + F1 (bound below) both open the User Manual (= MATLAB reaches it via
        # Utilities -> User Manual; there is no separate Help callback).
        self.help_button.clicked.connect(
            lambda: open_url(doc_url("braveheart_userguide.pdf"))
        )
        self.about_button = QPushButton("About")
        self.about_button.clicked.connect(self._on_about)
        self._theme_button = QPushButton()
        self._theme_button.setToolTip("Toggle light / dark mode")
        self._theme_button.clicked.connect(self.controller.toggle_theme)

        buttons = QVBoxLayout()
        buttons.addWidget(self.help_button)
        buttons.addWidget(self.about_button)
        buttons.addWidget(self._theme_button)
        buttons.addStretch(1)

        header = QHBoxLayout()
        header.addWidget(self._logo)
        header.addStretch(1)
        header.addLayout(buttons)
        return header

    def _on_about(self) -> None:
        """Show the modal About / License dialog (= ``about_popup.m``)."""
        AboutDialog(self.controller, self).exec()

    # -- theming ---------------------------------------------------------------

    def _apply_theme(self) -> None:
        """Re-apply the current theme to chrome, logo, and toggle label."""
        theme = self.controller.state.theme
        app = _qapp()
        if app is not None:
            apply_theme(app, theme)
        self.beat_editor.retheme()  # recolor theme-variant fiducial buttons
        self.info_stack.retheme()  # recolor center-page metric labels (blue readouts)
        self.rhythm_panel.retheme()  # recolor the embedded lead traces/stars/bg
        self.median_panel.retheme()  # recolor the embedded median traces/bg
        pixmap = resources.logo_pixmap(theme)
        self._logo.setPixmap(pixmap)
        # Size the label exactly to the pixmap so its child version label positions
        # against the wordmark's true bounds (else the pixmap QLabel reports ~0 min
        # width and the column crops the wordmark).
        self._logo.setFixedSize(pixmap.size())
        self._position_version(pixmap.width(), pixmap.height())
        # The button offers the *other* mode (like MATLAB's toggling label).
        self._theme_button.setText(
            "Dark Mode" if theme is Theme.LIGHT else "Light Mode"
        )

    def _position_version(self, logo_w: int, logo_h: int) -> None:
        """Float the version label bottom-right over the logo, at subtitle level."""
        vw = self._version_label.width()
        vh = self._version_label.height()
        x = logo_w - vw - _VERSION_RIGHT_MARGIN
        y = round(logo_h * _VERSION_SUBTITLE_FRAC - vh / 2)
        self._version_label.move(x, y)


__all__ = ["MainWindow"]
