"""A2: the four Section panels render and carry the right controls/defaults.

These are pure view-layer assertions — dropdown contents, default selections, and
default edit-box values (the visible ``Annoparams()`` / "Standard" preset state) —
plus an offscreen ``.grab()`` per panel to catch layout errors. The numeric
*behaviour* of these params is covered later (C1's ``Annoparams`` round-trip);
here we only pin the static presentation against the MATLAB reference.
"""

from __future__ import annotations

from PySide6.QtWidgets import QComboBox

from braveheart.gui.controller import Controller
from braveheart.gui.panels import (
    AnnotationPanel,
    BeatEditor,
    DisplaySelector,
    FigureBar,
    InfoStack,
    LoadPanel,
    MedianPanel,
    MorphologyPage,
    RemovalPanel,
    RhythmPanel,
    SpeedPage,
    UtilitiesPage,
    VcgCalcPage,
    VectorcardiogramPage,
)
from braveheart.gui.panels.display_selector import SELECTOR_BUTTONS
from braveheart.gui.panels.figure_bar import GRID_OPTIONS
from braveheart.gui.panels.morphology_page import MORPH_OPTIONS
from braveheart.gui.panels.utilities_page import MODULE_FLAGS
from braveheart.gui.panels.vcg_page import VIS_OPTIONS
from braveheart.pipeline import detect_num_cores


def _items(combo: QComboBox) -> list[str]:
    return [combo.itemText(i) for i in range(combo.count())]


# -- Section 1: LoadPanel ------------------------------------------------------


def test_load_panel_formats_and_transform(qapp: object) -> None:
    panel = LoadPanel(Controller())
    assert panel.title() == "Initialize/Load ECG"
    # Only the implemented ECG formats are offered (not the full 27-format
    # catalog); MUSE default; Kors/Dower transform.
    from braveheart.io.registry import REGISTRY

    assert panel.ecg_format_combo.count() == len(REGISTRY)
    assert panel.ecg_format_combo.currentText() == "MUSE .xml"
    assert _items(panel.transform_combo) == ["Kors", "Dower"]


def test_load_panel_wavelet_defaults(qapp: object) -> None:
    panel = LoadPanel(Controller())
    assert panel.wavelet_lp_combo.count() == 14
    assert panel.wavelet_hp_combo.count() == 14
    # Visible defaults come from Annoparams() (override the FIG's stale LP level 2).
    assert panel.wavelet_lp_combo.currentText() == "sym4"
    assert panel.wavelet_lp_level.currentText() == "1"
    assert panel.wavelet_hp_combo.currentText() == "db4"
    assert panel.wavelet_hp_level.currentText() == "10"


def test_load_panel_edit_defaults_and_checks(qapp: object) -> None:
    panel = LoadPanel(Controller())
    assert panel.maxbpm_edit.text() == "150"
    assert panel.pkthresh_edit.text() == "95"
    assert panel.pacer_scale_edit.text() == "1"
    assert panel.pacer_zcut_edit.text() == "65"
    assert panel.pacer_zpk_edit.text() == "20"
    assert panel.pacer_leads_edit.text() == "2"
    assert panel.pacing_thresh_edit.text() == "20"
    assert panel.pacing_width_edit.text() == "20"
    # Default checked / unchecked states (braveheart_gui.fig).
    for cb in (
        panel.figs_check,
        panel.annos_check,
        panel.parallel_check,
        panel.data_check,
        panel.load_dir_check,
        panel.wavelet_lp_check,
        panel.wavelet_hp_check,
        panel.baseline_check,
        panel.width_filter_check,  # spike_removal defaults to 1 (Annoparams parity)
    ):
        assert cb.isChecked()
    for cb in (
        panel.pkfilter_check,
        panel.cwt_spike_check,
        panel.interpolate_check,
    ):
        assert not cb.isChecked()


def test_pacing_method_mutual_exclusion(qapp: object) -> None:
    """Width Filter and the CWT group (CWT + Interpolate) are mutually exclusive."""
    panel = LoadPanel(Controller())
    # Default: Width on, CWT/Interpolate off.
    assert panel.width_filter_check.isChecked()
    assert not panel.cwt_spike_check.isChecked()

    # Checking CWT unchecks Width; Interpolate can then join the CWT group.
    panel.cwt_spike_check.setChecked(True)
    assert not panel.width_filter_check.isChecked()
    panel.interpolate_check.setChecked(True)
    assert panel.cwt_spike_check.isChecked()
    assert panel.interpolate_check.isChecked()

    # Checking Width unchecks the whole CWT group.
    panel.width_filter_check.setChecked(True)
    assert not panel.cwt_spike_check.isChecked()
    assert not panel.interpolate_check.isChecked()

    # Checking Interpolate directly also unchecks Width (the §4 UX fix).
    panel.interpolate_check.setChecked(True)
    assert not panel.width_filter_check.isChecked()

    # Turning CWT off clears its Interpolate sub-option (MATLAB parity).
    panel.cwt_spike_check.setChecked(True)
    panel.interpolate_check.setChecked(True)
    panel.cwt_spike_check.setChecked(False)
    assert not panel.interpolate_check.isChecked()


def test_load_panel_readouts_fill_after_load(qapp: object) -> None:
    """B1: a load refreshes the signal-data readouts, path, and file counter."""
    from tests.golden import MUSE_DIR

    controller = Controller()
    panel = LoadPanel(controller)
    # Readouts start at their placeholder values.
    assert panel.freq_txt.text() == "0000 Hz"

    controller.load(str(MUSE_DIR / "example1.xml"), "muse_xml")

    assert panel.freq_txt.text() == "500 Hz"
    assert panel.num_samples_txt.text() == "5000"
    assert panel.duration_txt.text() == "10 s"
    assert panel.sample_time_txt.text() == "2 ms"
    assert panel.path_edit.text().endswith("example1.xml")
    assert panel.file_counter.text() == "# 1 / 1"


def test_load_panel_pacing_yellow_example4(qapp: object) -> None:
    """B2: a paced ECG (CWT on) lights the indicator yellow with a lead count."""
    from braveheart.gui.panels.load_panel import _PACING_GLYPH, _PACING_YELLOW
    from tests.golden import MUSE_DIR

    controller = Controller()
    panel = LoadPanel(controller)
    controller.load(str(MUSE_DIR / "example4.xml"), "muse_xml", cwt=True)

    total = sum(controller.state.lead_ispaced.values())
    assert panel.pacing_indicator.text() == _PACING_GLYPH
    assert _PACING_YELLOW in panel.pacing_indicator.styleSheet()
    assert panel.paced_count_label.text() == str(total)


def test_load_panel_pacing_blank_example1(qapp: object) -> None:
    from tests.golden import MUSE_DIR

    controller = Controller()
    panel = LoadPanel(controller)
    controller.load(str(MUSE_DIR / "example1.xml"), "muse_xml", cwt=True)
    assert panel.pacing_indicator.text() == ""
    assert panel.paced_count_label.text() == ""


def test_load_panel_pacing_blank_cwt_off(qapp: object) -> None:
    from tests.golden import MUSE_DIR

    controller = Controller()
    panel = LoadPanel(controller)
    controller.load(str(MUSE_DIR / "example4.xml"), "muse_xml", cwt=False)
    assert panel.pacing_indicator.text() == ""
    assert panel.paced_count_label.text() == ""


def test_load_panel_counter_and_arrows(qapp: object) -> None:
    """B2: the counter + arrow enable-state track directory navigation."""
    from tests.golden import MUSE_DIR

    controller = Controller()
    panel = LoadPanel(controller)
    controller.load(str(MUSE_DIR / "example1.xml"), "muse_xml", load_dir=True)

    n = len(controller.state.file_list)
    assert n >= 2  # the muse fixtures folder has several .xml
    assert panel.file_counter.text() == f"# 1 / {n}"
    assert panel.prev_button.isEnabled() is False
    assert panel.next_button.isEnabled() is True

    controller.next_file()
    assert panel.file_counter.text() == f"# 2 / {n}"
    assert panel.prev_button.isEnabled() is True


def test_load_panel_reload_button(qapp: object) -> None:
    from tests.golden import MUSE_DIR

    controller = Controller()
    panel = LoadPanel(controller)
    controller.load(str(MUSE_DIR / "example1.xml"), "muse_xml")

    panel._on_reload_clicked()  # path_edit is prefilled from the load
    assert controller.state.is_loaded

    panel.path_edit.setText("")
    panel._on_reload_clicked()  # empty path -> no-op, no raise
    assert controller.state.is_loaded


def test_utilities_safe_mode_wired(qapp: object) -> None:
    controller = Controller()
    page = UtilitiesPage(controller)
    page.safemode_check.setChecked(True)
    assert controller.state.safe_mode is True
    page.safemode_check.setChecked(False)
    assert controller.state.safe_mode is False


# -- Section 3: AnnotationPanel ------------------------------------------------


def test_annotation_panel_dropdowns(qapp: object) -> None:
    panel = AnnotationPanel(Controller())
    assert _items(panel.tend_method_combo) == ["Energy", "Tangent", "Baseline"]
    assert panel.tend_method_combo.currentText() == "Energy"
    assert _items(panel.align_combo) == ["CoV", "Rpeak"]
    assert panel.align_combo.currentText() == "CoV"
    # Zero-ref default is index 3, VCG origin default index 2.
    assert panel.zero_ref_combo.currentText() == "Zero Baseline"
    assert panel.vcg_origin_combo.currentText() == "(0,0,0) / Zero Baseline"
    assert _items(panel.median_anno_combo) == ["NNetV2", "Std"]
    assert panel.median_anno_combo.currentText() == "NNetV2"
    # Presets from search_presets.csv (Standard first).
    assert panel.preset_combo.currentText() == "Standard"
    assert panel.preset_combo.count() == 4


def test_annotation_panel_edit_defaults_and_stats(qapp: object) -> None:
    panel = AnnotationPanel(Controller())
    assert panel.auto_width_edit.text() == "20"
    assert panel.qr_width_edit.text() == "100"
    assert panel.rs_width_edit.text() == "100"
    assert panel.st_start_edit.text() == "100"
    assert panel.st_end_edit.text() == "45"
    assert panel.auto_width_check.isChecked()
    assert panel.all_auto_check.isChecked()
    assert not panel.debug_check.isChecked()
    assert panel.include_beats_check.isChecked()
    # 3 rows x 4 cols of zeroed statistics cells.
    assert len(panel.stat_labels) == 12
    assert all(lbl.text() == "0" for lbl in panel.stat_labels.values())


# -- Section 7: FigureBar ------------------------------------------------------


def test_figure_bar_buttons_and_gridlines(qapp: object) -> None:
    panel = FigureBar(Controller())
    # Title stores "&&" (Qt mnemonic escape) but renders a single "&".
    assert panel.title() == "View/Save ECGs && Figures"
    assert panel.view_12lead_button.text() == "12L ECG"
    assert panel.view_vcgloops_button.text() == "VCG Loops"
    assert panel.normal_range_button.text() == "Normal Vals."
    assert panel.view_xyz_button.text() == "X,Y,Z VCG"
    assert panel.view_median_button.text() == "Med. Beats"
    assert panel.polar_button.text() == "Polar SVG"
    assert panel.summary_button.text() == "Summary"
    # Gridlines dropdown: exact contents + default.
    assert _items(panel.grid_combo) == GRID_OPTIONS
    assert panel.grid_combo.currentText() == "All Grid"


# -- Section 8: BeatEditor -----------------------------------------------------


def test_beat_editor_list_and_viewer(qapp: object) -> None:
    panel = BeatEditor(Controller())
    assert panel.title() == "Annotated Beats"
    assert "Qon" in panel.beat_list_header.text()
    assert "Flag" in panel.beat_list_header.text()
    assert panel.beat_list.count() == 0  # empty until D2
    # Beat Selection: empty textbox + the three action buttons.
    assert panel.beat_selection_edit.text() == ""
    assert panel.update_beat_button.text() == "Update Beat"
    assert panel.prev_button.text() == "Prev"
    assert panel.next_button.text() == "Next"
    assert panel.remove_beat_button.text() == "Remove Beat"
    assert panel.add_beat_button.text() == "Add Beat"


def test_beat_editor_shift_fiducial_block(qapp: object) -> None:
    panel = BeatEditor(Controller())
    assert panel.shift_edit.text() == ""
    assert panel.shift_median_check.isChecked()  # Median defaults on
    # Four named shift buttons + a -1/+1 pair under each.
    assert panel.qon_shift_button.text() == "Qon"
    assert panel.rpk_shift_button.text() == "Rpk"
    assert panel.qoff_shift_button.text() == "Qoff"
    assert panel.toff_shift_button.text() == "Toff"
    for minus, plus in (
        (panel.qon_minus_button, panel.qon_plus_button),
        (panel.rpk_minus_button, panel.rpk_plus_button),
        (panel.qoff_minus_button, panel.qoff_plus_button),
        (panel.toff_minus_button, panel.toff_plus_button),
    ):
        assert minus.text() == "-1"
        assert plus.text() == "+1"


# -- Section 9: RemovalPanel ---------------------------------------------------


def test_removal_panel_defaults(qapp: object) -> None:
    panel = RemovalPanel(Controller())
    # Threshold defaults (zscore=4, X-Corr=95, RMSE=0.1).
    assert panel.cutoff_edit.text() == "4"
    assert panel.xcorr_thresh_edit.text() == "95"
    assert panel.rmse_thresh_edit.text() == "0.1"
    # Both Auto checkboxes default checked.
    assert panel.auto_outliers_check.isChecked()
    assert panel.auto_pvc_check.isChecked()
    # Radio pair is exclusive; "Remove PVCs" is the default selection.
    assert panel.remove_pvcs_radio.isChecked()
    assert not panel.remove_native_radio.isChecked()
    assert panel.remove_pvcs_radio.text() == "Remove PVCs"
    assert panel.remove_native_radio.text() == "Remove Native"


# -- Sections 2 & 4: plot panels -----------------------------------------------


def test_rhythm_panel_structure(qapp: object) -> None:
    panel = RhythmPanel(Controller())
    assert panel.title() == "X-, Y-, Z-, Vector Magnitude Leads"
    # One LeadPanel canvas with four stacked axes replaces the four placeholders.
    assert len(panel.lead_panel._axes) == 4
    assert panel.export_button.text() == "Export"


def test_median_panel_structure(qapp: object) -> None:
    panel = MedianPanel(Controller())
    assert panel.title() == "Median Beats"
    # The four lead rows are drawn by one spanning canvas (D1) with four axes.
    assert len(panel.median_canvas._figure.axes) == 4
    # X/Y/Z carry X-Corr readouts; VM does not.
    assert set(panel.xcorr_values) == {"X", "Y", "Z"}
    assert all(lbl.text() == "0.000" for lbl in panel.xcorr_values.values())
    # Quality panels start at NaN.
    assert panel.prob_value.text() == "NaN"
    assert panel.counts_value.text() == "NaN"
    for btn in (
        panel.x_stats_button,
        panel.y_stats_button,
        panel.z_stats_button,
        panel.quality_button,
    ):
        assert btn.text().endswith(("Stats", "Quality"))


# -- Section 5: DisplaySelector ------------------------------------------------


def test_display_selector_buttons(qapp: object) -> None:
    sel = DisplaySelector(Controller())
    # Six buttons, verbatim captions in visual left-to-right order.
    captions = [c for c, _ in SELECTOR_BUTTONS]
    assert captions == [
        "Vectorcardiogram",
        "VCG Calculations",
        "Lead Morphology",
        "VCG Morphology",
        "VCG Speed",
        "Utilities",
    ]
    assert set(sel.buttons) == set(captions)
    # Vectorcardiogram (tab1) is the default active page.
    assert sel.page_buttons["tab1"].isChecked()
    # The five page buttons are checkable; Lead Morphology (a G4 pop-out) is not.
    assert all(b.isCheckable() for b in sel.page_buttons.values())
    assert not sel.lead_morph_button.isCheckable()
    assert sel.lead_morph_button.text() == "Lead Morphology"


def test_display_selector_emits_page_key(qapp: object) -> None:
    sel = DisplaySelector(Controller())
    emitted: list[str] = []
    sel.page_selected.connect(emitted.append)
    sel.buttons["VCG Speed"].click()  # tab3
    assert emitted == ["tab3"]


# -- Section 6: InfoStack ------------------------------------------------------


def test_info_stack_pages_and_switching(qapp: object) -> None:
    stack = InfoStack(Controller())
    assert stack.count() == 5
    assert set(stack.pages) == {"tab1", "tab2", "tab3", "tab4", "tab5"}
    # Defaults to tab1 (Vectorcardiogram).
    assert stack.currentWidget() is stack.vcg_page
    # tab2/tab4 are now real pages (A3b-2 / A3b-3), not placeholders.
    assert stack.pages["tab2"] is stack.calc_page
    assert stack.pages["tab4"] is stack.utilities_page
    # show_page is pure view navigation.
    stack.show_page("tab2")
    assert stack.currentWidget() is stack.calc_page
    stack.show_page("tab5")
    assert stack.currentWidget() is stack.morphology_page
    stack.show_page("tab3")
    assert stack.currentWidget() is stack.speed_page
    stack.show_page("tab4")
    assert stack.currentWidget() is stack.utilities_page


# -- Section 6.1: VectorcardiogramPage -----------------------------------------


def test_vcg_page_controls(qapp: object) -> None:
    page = VectorcardiogramPage(Controller())
    # Six visualization-overlay checkboxes.
    assert set(page.vis_checks) == set(VIS_OPTIONS)
    # fig defaults: Vectors/Axes at Origin/Square Axes/Legend on, rest off.
    for on in ("Vectors", "Axes at Origin", "Square Axes", "Legend"):
        assert page.vis_checks[on].isChecked()
    for off in ("Propagation", "Speed"):
        assert not page.vis_checks[off].isChecked()
    assert page.full_vcg_button.text() == "Full VCG"
    # View buttons (verbatim "L Sagital").
    assert page.frontal_button.text() == "Frontal"
    assert page.transverse_button.text() == "Transverse"
    assert page.sagital_button.text() == "L Sagital"
    # Dropped: Orbit Camera Show/Hide (only toggled MATLAB's toolbar; §3 native mouse).
    assert not hasattr(page, "orbit_camera_button")
    # The 6-button Move-Camera rotate pad.
    assert set(page.rotate_buttons) == {"←", "→", "↑", "↓", "↶", "↷"}
    assert page.animate_button.text() == "Animate"
    assert page.step_edit.text() == "1"
    # Display box: Show-body toggle over a bold Refresh, next to Views.
    assert page.refresh_button.text() == "Refresh"
    assert page.refresh_button.font().bold()
    assert page.show_body_button.text() == "Show body"
    # Show body is a toggle, off by default (original face_flag = 0).
    assert page.show_body_button.isCheckable()
    assert not page.show_body_button.isChecked()
    # Dropped: the .fig's hidden/disabled custom_dcm_checkbox ("Detailed Data Cursor").
    assert not hasattr(page, "detailed_cursor_check")
    # §3 chart-contract drops: no per-canvas Save / Pop-Out button on the page.
    assert not hasattr(page, "save_button")
    assert not hasattr(page, "pop_out_button")


# -- Section 6.5: SpeedPage ----------------------------------------------------


def test_speed_page_controls(qapp: object) -> None:
    page = SpeedPage(Controller())
    # Blanking defaults mirror Annoparams.blanking_window_{q,t} (0 / 20 ms), so the
    # graph's initial bands agree with the D3 readouts (E3).
    assert page.qon_blank_edit.text() == "0"
    assert page.ton_blank_edit.text() == "20"
    assert page.refresh_speed_button.text() == "Refresh"
    assert page.graph_button.text() == "Graph"
    assert page.accel_check.text() == "dV/dt"
    assert page.legend_check.text() == "Legend"
    # Three loop-speed boxes x (max + @time + median) = 9 readouts, all zeroed. The
    # times carry their unit (MATLAB blanks them to sprintf("%.0f ms", 0)); D3 fills in.
    assert len(page.readouts) == 9
    assert all(
        lbl.text() == ("0 ms" if tag.endswith("_time_txt") else "0")
        for tag, lbl in page.readouts.items()
    )
    for tag in ("max_qrs_speed_txt", "med_t_speed_txt", "max_qrst_speed_time_txt"):
        assert tag in page.readouts
    # Dropped: Pop-Out button + Save checkbox (§3) and the dead Septal box.
    assert not hasattr(page, "pop_out_button")
    assert not hasattr(page, "septal_button")


# -- Section 6.4: MorphologyPage -----------------------------------------------


def test_morphology_page_controls(qapp: object) -> None:
    page = MorphologyPage(Controller())
    # 16 metric readouts across the four boxes, all zeroed until D3 computes them.
    assert len(page.readouts) == 16
    assert all(lbl.text() == "0" for lbl in page.readouts.values())
    for tag in ("qrsloop_rmse_txt", "TMD_txt", "TCRT_angle_txt", "tloop_perimeter_txt"):
        assert tag in page.readouts
    assert set(page.option_checks) == set(MORPH_OPTIONS)
    # braveheart_gui.fig defaults: Legend + Show Basis on, Square Axes off.
    assert page.option_checks["Legend"].isChecked()
    assert page.option_checks["Show Basis"].isChecked()
    assert not page.option_checks["Square Axes"].isChecked()
    assert page.view_qrs_loop_button.text() == "View QRS Loop"
    assert page.view_t_loop_button.text() == "View T Loop"
    # Dropped: Pop-Out button (§3 chart-contract).
    assert not hasattr(page, "pop_out_button")


# -- Section 6.2: VcgCalcPage --------------------------------------------------


def test_vcg_calc_page_controls(qapp: object) -> None:
    page = VcgCalcPage(Controller())
    # 51 measurement readouts across the 11 sub-panels, all "0" until computed.
    assert len(page.readouts) == 51
    assert all(lbl.text() == "0" for lbl in page.readouts.values())
    for tag in (
        "hr_txt",
        "q_peak_mag_txt",
        "t_area_el_txt",
        "svg_x_txt",
        "sai_qrst_txt",
        "qrst_angle_peak_txt",
        "svg_svg_angle_txt",
        "peak_qrst_ratio_txt",
        "qrst_distance_area_txt",
        "vcg_length_t_txt",
    ):
        assert tag in page.readouts
    # Data Export block — Note + two dialog-launching buttons (H2 §4: destination is
    # chosen via a native Save dialog, so no Dir/File/format widgets on the panel).
    assert page.export_button.text() == "Export Data…"
    assert page.export_mat_button.text() == "Export Signals…"
    assert page.note_edit.text() == ""
    # "Success!" indicator hidden until an export happens (H2).
    assert not page.success_label.isVisible()


def test_vcg_calc_readout_colors(qapp: object) -> None:
    page = VcgCalcPage(Controller())  # launches LIGHT
    sheet = lambda tag: page.readouts[tag].styleSheet()  # noqa: E731
    assert sheet("q_peak_mag_txt") == "color: rgb(0,0,255);"  # QRS blue
    assert sheet("t_peak_mag_txt") == "color: rgb(255,0,0);"  # T red
    assert sheet("svg_peak_mag_txt") == "color: rgb(0,140,0);"  # SVG dark green
    assert sheet("sai_qrst_txt") == "color: rgb(255,0,255);"  # SAI magenta
    assert sheet("sai_vm_txt") == "color: rgb(255,0,255);"
    assert sheet("qrst_angle_peak_txt") == "color: rgb(255,105,41);"  # 3D angle orange
    # SAI x/y/z, frontal angles, Basic Params, etc. are black in the .fig.
    assert sheet("sai_x_txt") == ""
    assert sheet("qrst_angle_peak_frontal_txt") == ""
    assert sheet("hr_txt") == ""


def test_vcg_calc_blue_lightens_in_dark(qapp: object) -> None:
    from braveheart.gui.theme import Theme

    controller = Controller()
    controller.state.theme = Theme.DARK
    page = VcgCalcPage(controller)
    page.retheme()
    # QRS blue lightens (darkmode.m); T red and SVG green are theme-invariant.
    assert page.readouts["q_peak_mag_txt"].styleSheet() == "color: rgb(46,143,255);"
    assert page.readouts["t_peak_mag_txt"].styleSheet() == "color: rgb(255,0,0);"
    assert page.readouts["svg_peak_mag_txt"].styleSheet() == "color: rgb(0,140,0);"


# -- readout label colors (braveheart_gui.fig QRS=blue / T=red convention) ------


def test_morphology_readout_colors(qapp: object) -> None:
    page = MorphologyPage(Controller())  # launches LIGHT

    def sheet(tag: str) -> str:
        return page.readouts[tag].styleSheet()

    assert sheet("qrsloop_residual_txt") == "color: rgb(0,0,255);"  # QRS blue
    assert sheet("qrsloop_perimeter_txt") == "color: rgb(0,0,255);"
    assert sheet("tloop_residual_txt") == "color: rgb(255,0,0);"  # T red
    assert sheet("TMD_txt") == "color: rgb(0,153,0);"  # SVD green
    assert sheet("qrst_dihedral_ang_txt") == "color: rgb(255,105,41);"  # orange
    # TCRT / TCRT Angle are uncolored in the .fig — stay default black.
    assert sheet("TCRT_txt") == ""
    assert sheet("TCRT_angle_txt") == ""


def test_speed_readout_colors(qapp: object) -> None:
    page = SpeedPage(Controller())
    sheet = lambda tag: page.readouts[tag].styleSheet()  # noqa: E731
    # QRS box blue, T box red (both the value and its @Time reading), QRST box black.
    assert sheet("max_qrs_speed_txt") == "color: rgb(0,0,255);"
    assert sheet("max_qrs_speed_time_txt") == "color: rgb(0,0,255);"
    assert sheet("med_t_speed_txt") == "color: rgb(255,0,0);"
    assert sheet("max_qrst_speed_txt") == ""


def test_readout_blue_lightens_in_dark(qapp: object) -> None:
    from braveheart.gui.theme import Theme

    controller = Controller()
    controller.state.theme = Theme.DARK
    page = MorphologyPage(controller)
    page.retheme()
    # darkmode.m lightens blue text; red is unchanged.
    assert (
        page.readouts["qrsloop_residual_txt"].styleSheet() == "color: rgb(46,143,255);"
    )
    assert page.readouts["tloop_residual_txt"].styleSheet() == "color: rgb(255,0,0);"


# -- Section 6.6: UtilitiesPage ------------------------------------------------


def test_utilities_angle_converter(qapp: object) -> None:
    page = UtilitiesPage(Controller())
    # 7 readouts (V1/V2 X/Y/Z + the spatial angle), all zeroed until H3.
    assert len(page.readouts) == 7
    assert all(lbl.text() == "0" for lbl in page.readouts.values())
    for tag in ("v1_x_txt", "v2_z_txt", "v1_v2_angle_txt"):
        assert tag in page.readouts
    # Vector inputs default to magnitude 1, azimuth/elevation 0.
    assert page.inputs["v1_mag_txt"].text() == "1"
    assert page.inputs["v1_az_txt"].text() == "0"
    assert page.inputs["v2_el_txt"].text() == "0"
    assert page.calc_angle_button.text() == "Calculate Angle"
    # The angle result reads in red (metric_t), like Peak T Mag on the VCG-calc page.
    assert page.readouts["v1_v2_angle_txt"].styleSheet() == "color: rgb(255,0,0);"


def test_utilities_demographics_and_cores(qapp: object) -> None:
    page = UtilitiesPage(Controller())
    assert page.inputs["age_txt"].text() == "N/A"
    assert page.inputs["bmi_txt"].text() == "N/A"
    assert _items(page.gender_combo) == ["F", "M", "O", "N/A"]
    assert page.gender_combo.currentText() == "N/A"
    assert _items(page.race_combo) == ["White", "Other", "N/A"]
    assert page.race_combo.currentText() == "N/A"
    assert page.view_data_button.text() == "View Data"
    # Multiple Cores (parallel batch) kept; GPU Settings dropped. H3 fills the combo
    # with the real core count (1..N, default N) via detect_num_cores().
    n_cores = detect_num_cores()
    assert _items(page.num_cores_combo) == [str(i) for i in range(1, n_cores + 1)]
    assert page.num_cores_combo.currentText() == str(n_cores)


def test_utilities_flags_and_toggles(qapp: object) -> None:
    page = UtilitiesPage(Controller())
    # Three analysis-module flags, all default checked.
    for attr, _ in MODULE_FLAGS:
        assert getattr(page, attr).isChecked()
    assert page.geh_option_check.text() == "Calculate Standard Vectors"
    # Safe Mode / Error Logging default off; Highlight default on.
    assert not page.safemode_check.isChecked()
    assert not page.errorlog_check.isChecked()
    assert page.highlight_check.isChecked()
    assert page.highlight_check.text() == "Highlight select out of range values"


def test_utilities_action_and_info_buttons(qapp: object) -> None:
    page = UtilitiesPage(Controller())
    assert page.open_ecg_button.text() == "Open ECG File"
    assert page.convert_button.text() == "Convert ECG"
    assert page.splitter_button.text() == "ECG Splitter"
    assert page.sensitivity_button.text() == "Sensitivity"
    assert page.inputs["sensitivity_step_txt"].text() == "20"
    for attr, caption in (
        ("equations_button", "Equations"),
        ("angle_info_button", "Angle Info"),
        ("check_updates_button", "Check Updates"),
        ("user_manual_button", "User Manual"),
        ("variables_button", "Variables"),
    ):
        assert getattr(page, attr).text() == caption


def test_utilities_dropped_controls(qapp: object) -> None:
    page = UtilitiesPage(Controller())
    # GPU Settings box dropped (no GPU path in the ONNX-CPU port).
    assert not hasattr(page, "gpu_combo")
    # The two dead "?" help buttons and the dead tab4 "Normal Values" button dropped.
    assert not hasattr(page, "normal_values_button")


def test_utilities_dark_mode_button(qapp: object) -> None:
    from braveheart.gui.theme import Theme

    controller = Controller()
    page = UtilitiesPage(controller)
    # Launches light → the button offers to switch to Dark Mode.
    assert page.darkmode_button.text() == "Dark Mode"
    # Clicking toggles the controller's theme (theme-toggling is view-layer logic).
    page.darkmode_button.click()
    assert controller.state.theme is Theme.DARK
    # retheme() (driven by main_window on theme_changed) flips the label.
    page.retheme()
    assert page.darkmode_button.text() == "Light Mode"


# -- every panel renders offscreen ---------------------------------------------


def test_panels_render_offscreen(qapp: object) -> None:
    controller = Controller()
    for panel in (
        LoadPanel(controller),
        AnnotationPanel(controller),
        RhythmPanel(controller),
        MedianPanel(controller),
        FigureBar(controller),
        BeatEditor(controller),
        RemovalPanel(controller),
        DisplaySelector(controller),
        InfoStack(controller),
        VectorcardiogramPage(controller),
        VcgCalcPage(controller),
        SpeedPage(controller),
        MorphologyPage(controller),
        UtilitiesPage(controller),
    ):
        panel.resize(400, 300)
        assert not panel.grab().isNull()
