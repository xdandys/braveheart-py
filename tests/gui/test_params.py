"""C1: the ``Annoparams`` <-> widgets round-trip (``gui/params.py``).

The primary (automatable) oracle for C1: pushing an ``Annoparams`` onto the widgets
and pulling it back yields the same object, and an edited widget actually reaches
``state.aps`` after a load. Per-encoding ``# MATLAB-parity`` unit tests pin the
load-bearing quirks.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

from braveheart.core import Annoparams
from braveheart.gui.controller import Controller
from braveheart.gui.panels import AnnotationPanel, LoadPanel, RemovalPanel
from braveheart.gui.params import from_annoparams, to_annoparams
from tests.golden import MUSE_DIR


def _panels() -> tuple[LoadPanel, AnnotationPanel, RemovalPanel]:
    """The three parameter panels sharing one controller (test_panels convention)."""
    c = Controller()
    return LoadPanel(c), AnnotationPanel(c), RemovalPanel(c)


# -- round-trips ----------------------------------------------------------------


def test_defaults_roundtrip(qapp: object) -> None:
    """Launch defaults equal Annoparams() — the 'widgets show defaults' invariant."""
    load, annot, removal = _panels()
    assert to_annoparams(load, annot, removal) == Annoparams()


def test_push_then_pull_defaults(qapp: object) -> None:
    load, annot, removal = _panels()
    x = Annoparams()
    from_annoparams(x, load, annot, removal)
    assert to_annoparams(load, annot, removal) == x


def test_roundtrip_loaded_anno(qapp: object, tmp_path: Path) -> None:
    """Every widget-backed field, disk-round-tripped through a .anno, survives."""
    # A distinct non-default value in each widget-backed field (exercises every
    # encoding); non-widget fields stay at their defaults so base=None holds.
    x = dataclasses.replace(
        Annoparams(),
        transform_matrix_str="Dower",
        lowpass=0,
        wavelet_name_lowpass="sym6",
        wavelet_level_lowpass=3,
        highpass=0,
        wavelet_name_highpass="db6",
        wavelet_level_highpass=8,
        baseline_correct_flag=0,
        maxBPM=120,
        pkthresh=90,
        pkfilter=1,
        cwt_spike_removal=1,
        interpolate=1,
        pacer_maxscale=2,
        pacer_zcut=70,
        pacer_zpk=25,
        pacer_spike_num=3,
        spike_removal=0,
        pacer_thresh=15,
        pacer_spike_width=30,
        autoMF=0,
        autoMF_thresh=25,
        QRwidth=90,
        RSwidth=110,
        STstart=120,
        STend=50,
        Tendstr="Tangent",
        align_flag="Rpeak",
        baseline_flag="Qon",
        origin_flag="Tend",
        median_reanno_method="Std",
        debug=1,
        outlier_removal=0,
        modz_cutoff=5,
        pvc_removal=0,
        pvcthresh=0.8,
        rmse_pvcthresh=0.2,
        keep_pvc=1,
    )
    path = tmp_path / "params.anno"
    x.to_file(path)
    x2, _beats = Annoparams.from_file(path)

    load, annot, removal = _panels()
    from_annoparams(x2, load, annot, removal)
    assert to_annoparams(load, annot, removal) == x2


# -- per-encoding MATLAB-parity quirks ------------------------------------------


def test_pvcthresh_percent_encoding(qapp: object) -> None:
    """# MATLAB-parity: widget shows percent, field stores fraction (pvcthresh/100)."""
    load, annot, removal = _panels()
    removal.xcorr_thresh_edit.setText("95")
    assert to_annoparams(load, annot, removal).pvcthresh == 0.95

    from_annoparams(
        dataclasses.replace(Annoparams(), pvcthresh=0.5), load, annot, removal
    )
    assert removal.xcorr_thresh_edit.text() == "50"
    # Float dust: 0.95 * 100 == 94.9999… must still display "95".
    from_annoparams(
        dataclasses.replace(Annoparams(), pvcthresh=0.95), load, annot, removal
    )
    assert removal.xcorr_thresh_edit.text() == "95"


def test_wavelet_hp_level_is_direct_value(qapp: object) -> None:
    """# MATLAB-parity deviation: the combo holds the level itself (no index+5)."""
    load, annot, removal = _panels()
    load.wavelet_hp_level.setCurrentText("10")
    assert to_annoparams(load, annot, removal).wavelet_level_highpass == 10  # not 15

    from_annoparams(
        dataclasses.replace(Annoparams(), wavelet_level_highpass=12),
        load,
        annot,
        removal,
    )
    assert load.wavelet_hp_level.currentText() == "12"


def test_median_reanno_nnet_dropped(qapp: object) -> None:
    """# MATLAB-parity: only NNetV2/Std are offered ('NNet'/V1 not ported)."""
    load, annot, removal = _panels()
    assert [
        annot.median_anno_combo.itemText(i)
        for i in range(annot.median_anno_combo.count())
    ] == ["NNetV2", "Std"]
    annot.median_anno_combo.setCurrentText("Std")
    assert to_annoparams(load, annot, removal).median_reanno_method == "Std"


def test_baseline_and_origin_flag_maps(qapp: object) -> None:
    """# MATLAB-parity: dropdown display strings translate to the stored enums."""
    load, annot, removal = _panels()
    annot.zero_ref_combo.setCurrentText("QRS Onset")
    annot.vcg_origin_combo.setCurrentText("T End")
    aps = to_annoparams(load, annot, removal)
    assert aps.baseline_flag == "Qon"
    assert aps.origin_flag == "Tend"

    from_annoparams(
        dataclasses.replace(Annoparams(), baseline_flag="Avg", origin_flag="Avg"),
        load,
        annot,
        removal,
    )
    assert annot.zero_ref_combo.currentText() == "Avg T End & QRS Onset"
    assert annot.vcg_origin_combo.currentText() == "Avg T End & QRS Onset"


def test_keep_pvc_radio(qapp: object) -> None:
    """# MATLAB-parity: keep_pvc == 1 is the 'Remove Native' radio (keeppvc_button)."""
    load, annot, removal = _panels()
    # Default = Remove PVCs selected -> keep_pvc 0.
    assert to_annoparams(load, annot, removal).keep_pvc == 0
    removal.remove_native_radio.setChecked(True)
    assert to_annoparams(load, annot, removal).keep_pvc == 1

    from_annoparams(dataclasses.replace(Annoparams(), keep_pvc=1), load, annot, removal)
    assert removal.remove_native_radio.isChecked()
    assert not removal.remove_pvcs_radio.isChecked()


def test_pacer_zpk_dual_type(qapp: object) -> None:
    """# MATLAB-parity: pacer_zpk is a number when parseable, else the raw string."""
    load, annot, removal = _panels()
    load.pacer_zpk_edit.setText("auto")
    assert to_annoparams(load, annot, removal).pacer_zpk == "auto"
    load.pacer_zpk_edit.setText("20")
    assert to_annoparams(load, annot, removal).pacer_zpk == 20


# -- controller integration (numeric oracle) ------------------------------------


def test_controller_uses_widget_params(qapp: object) -> None:
    """An edited widget reaches state.aps after a load (the C1 end-to-end check)."""
    c = Controller()
    load, annot, removal = LoadPanel(c), AnnotationPanel(c), RemovalPanel(c)
    c.set_params_provider(lambda: to_annoparams(load, annot, removal))

    load.maxbpm_edit.setText("200")
    c.load(str(MUSE_DIR / "example1.xml"), "muse_xml")
    assert c.state.aps is not None
    assert c.state.aps.maxBPM == 200


def test_safe_mode_overrides_widget_params(qapp: object) -> None:
    """Safe Mode still wins over the widget-derived params."""
    c = Controller()
    load, annot, removal = LoadPanel(c), AnnotationPanel(c), RemovalPanel(c)
    c.set_params_provider(lambda: to_annoparams(load, annot, removal))
    c.set_safe_mode(True)

    load.pkthresh_edit.setText("50")
    c.load(str(MUSE_DIR / "example1.xml"), "muse_xml")
    assert c.state.aps is not None
    assert c.state.aps.pkthresh == 10
    assert c.state.aps.spike_removal == 0
