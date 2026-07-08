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
    FigureBar,
    LoadPanel,
    MedianPanel,
    RemovalPanel,
    RhythmPanel,
)
from braveheart.gui.panels.figure_bar import GRID_OPTIONS


def _items(combo: QComboBox) -> list[str]:
    return [combo.itemText(i) for i in range(combo.count())]


# -- Section 1: LoadPanel ------------------------------------------------------


def test_load_panel_formats_and_transform(qapp: object) -> None:
    panel = LoadPanel(Controller())
    assert panel.title() == "Initialize/Load ECG"
    # 27 ECG formats, MUSE default; Kors/Dower transform.
    assert panel.ecg_format_combo.count() == 27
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
    ):
        assert cb.isChecked()
    for cb in (
        panel.pkfilter_check,
        panel.cwt_spike_check,
        panel.interpolate_check,
        panel.width_filter_check,
    ):
        assert not cb.isChecked()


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
    assert _items(panel.median_anno_combo) == ["NNetV2", "NNet", "Std"]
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
        (panel.rpeak_minus_button, panel.rpeak_plus_button),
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
    assert len(panel.plot_areas) == 4
    assert panel.export_button.text() == "Export"


def test_median_panel_structure(qapp: object) -> None:
    panel = MedianPanel(Controller())
    assert panel.title() == "Median Beats"
    assert len(panel.plot_areas) == 4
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
    ):
        panel.resize(400, 300)
        assert not panel.grab().isNull()
