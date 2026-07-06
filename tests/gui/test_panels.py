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
from braveheart.gui.panels import AnnotationPanel, LoadPanel, MedianPanel, RhythmPanel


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
    ):
        panel.resize(400, 300)
        assert not panel.grab().isNull()
