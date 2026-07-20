"""``Annoparams`` ↔ widgets marshalling — the port of MATLAB's
``pull_guiparams.m`` / ``push_guiparams.m``.

Two pure view-layer functions (no computation; see ``PORTING-GUI.md`` §3):

- :func:`to_annoparams` reads the Section-1/3/9 parameter widgets into an
  :class:`~braveheart.core.Annoparams` (= ``pull_guiparams``).
- :func:`from_annoparams` pushes an ``Annoparams`` back onto those widgets
  (= ``push_guiparams``).

Every field that has a widget is marshalled here; fields with **no** widget
(``MF_width``, ``pacer_mf``, ``cov_mf``, ``cov_thresh``, ``shiftq``, ``shiftt``,
``gpu_setting`` [GPU box dropped in the ONNX-CPU port], ``blanking_window_q/t``
[Speed page, wired in E3]) are carried through from ``base`` unchanged — exactly as
``pull_guiparams`` rebuilds them from a fresh ``Annoparams``.

The load-bearing MATLAB encodings preserved here:

- ``pvcthresh`` — widget shows a **percent**, the field stores a **fraction**
  (``/100`` on read, ``*100`` on write).
- ``wavelet_level_highpass`` — the port's combo shows the **actual** level value
  (6–14), not MATLAB's ``index+5`` encoding; the library sees identical semantics
  (a deliberate view-layer simplification, §4).
- ``median_reanno_method`` — NNetV2/Std only ("NNet"/V1 is not ported).
- ``baseline_flag`` / ``origin_flag`` — the dropdown *display* strings are not the
  stored enum values; the maps below translate both ways.
- ``pacer_zpk`` — dual type: a number when parseable, else the raw string.
"""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING

from braveheart.core import Annoparams
from braveheart.gui.panels.annotation_panel import VCG_ORIGIN, ZERO_REF
from braveheart.metrics.module_output import ModuleFlags

if TYPE_CHECKING:
    from braveheart.gui.panels.annotation_panel import AnnotationPanel
    from braveheart.gui.panels.load_panel import LoadPanel
    from braveheart.gui.panels.removal_panel import RemovalPanel
    from braveheart.gui.panels.utilities_page import UtilitiesPage

# -- dropdown display <-> Annoparams enum value (MATLAB zero_ref_list / vcg_origin_list)
_ZERO_REF_TO_FLAG = dict(
    zip(ZERO_REF, ["Tend", "Qon", "Avg", "zero_baseline"], strict=True)
)
_VCG_ORIGIN_TO_FLAG = dict(zip(VCG_ORIGIN, ["Avg", "Tend", "zero_origin"], strict=True))
_FLAG_TO_ZERO_REF = {v: k for k, v in _ZERO_REF_TO_FLAG.items()}
_FLAG_TO_VCG_ORIGIN = {v: k for k, v in _VCG_ORIGIN_TO_FLAG.items()}
# Cheap guard: every display string mapped to a distinct enum value.
assert len(_ZERO_REF_TO_FLAG) == len(ZERO_REF) == len(_FLAG_TO_ZERO_REF)
assert len(_VCG_ORIGIN_TO_FLAG) == len(VCG_ORIGIN) == len(_FLAG_TO_VCG_ORIGIN)


def _as_int(text: str) -> int:
    """Parse an integer-typed line-edit tolerantly (``"95"`` / ``"95.0"`` → 95)."""
    return int(round(float(text)))


def _parse_num_or_str(text: str) -> float | int | str:
    """``pacer_zpk`` dual type — a number if parseable (int when integral), else raw."""
    try:
        f = float(text)
    except ValueError:
        return text
    return int(f) if f.is_integer() else f


def _fmt(value: float | int | str) -> str:
    """Display a numeric field, trimming a trailing ``.0`` (150.0→"150", 0.1→"0.1")."""
    if isinstance(value, str):
        return value
    f = float(value)
    return str(int(f)) if f.is_integer() else str(f)


def to_annoparams(
    load: LoadPanel,
    annot: AnnotationPanel,
    removal: RemovalPanel,
    *,
    base: Annoparams | None = None,
) -> Annoparams:
    """Read the parameter widgets into an ``Annoparams`` (= ``pull_guiparams``).

    Starts from a **copy** of ``base`` (default: a fresh ``Annoparams()``) so the
    non-widget fields are carried through unchanged, then overrides every
    widget-backed field. Never mutates ``base``.
    """
    aps = dataclasses.replace(base) if base is not None else Annoparams()

    # -- Section 1: transform + filtering + pacing -----------------------------
    aps.transform_matrix_str = load.transform_combo.currentText()
    aps.lowpass = int(load.wavelet_lp_check.isChecked())
    aps.wavelet_name_lowpass = load.wavelet_lp_combo.currentText()
    aps.wavelet_level_lowpass = int(load.wavelet_lp_level.currentText())
    aps.highpass = int(load.wavelet_hp_check.isChecked())
    aps.wavelet_name_highpass = load.wavelet_hp_combo.currentText()
    aps.wavelet_level_highpass = int(load.wavelet_hp_level.currentText())
    aps.baseline_correct_flag = int(load.baseline_check.isChecked())
    aps.maxBPM = float(load.maxbpm_edit.text())
    aps.pkthresh = _as_int(load.pkthresh_edit.text())
    aps.pkfilter = int(load.pkfilter_check.isChecked())
    aps.cwt_spike_removal = int(load.cwt_spike_check.isChecked())
    aps.interpolate = int(load.interpolate_check.isChecked())
    aps.pacer_maxscale = _as_int(load.pacer_scale_edit.text())
    aps.pacer_zcut = float(load.pacer_zcut_edit.text())
    # MATLAB-parity: pacer_zpk is a number when parseable, else the raw string —
    # the field is typed float, so the str branch needs the ignore.
    aps.pacer_zpk = _parse_num_or_str(load.pacer_zpk_edit.text())  # type: ignore[assignment]
    aps.pacer_spike_num = _as_int(load.pacer_leads_edit.text())
    aps.spike_removal = int(load.width_filter_check.isChecked())
    aps.pacer_thresh = float(load.pacing_thresh_edit.text())
    aps.pacer_spike_width = float(load.pacing_width_edit.text())

    # -- Section 3: fiducial search + annotation -------------------------------
    aps.autoMF = int(annot.auto_width_check.isChecked())
    aps.autoMF_thresh = float(annot.auto_width_edit.text())
    aps.QRwidth = float(annot.qr_width_edit.text())
    aps.RSwidth = float(annot.rs_width_edit.text())
    aps.STstart = float(annot.st_start_edit.text())
    aps.STend = float(annot.st_end_edit.text())
    aps.Tendstr = annot.tend_method_combo.currentText()
    aps.align_flag = annot.align_combo.currentText()
    aps.baseline_flag = _ZERO_REF_TO_FLAG[annot.zero_ref_combo.currentText()]
    aps.origin_flag = _VCG_ORIGIN_TO_FLAG[annot.vcg_origin_combo.currentText()]
    aps.median_reanno_method = annot.median_anno_combo.currentText()
    aps.debug = int(annot.debug_check.isChecked())

    # -- Section 9: outlier / PVC removal --------------------------------------
    aps.outlier_removal = int(removal.auto_outliers_check.isChecked())
    aps.modz_cutoff = float(removal.cutoff_edit.text())
    aps.pvc_removal = int(removal.auto_pvc_check.isChecked())
    aps.pvcthresh = float(removal.xcorr_thresh_edit.text()) / 100
    aps.rmse_pvcthresh = float(removal.rmse_thresh_edit.text())
    aps.keep_pvc = int(removal.remove_native_radio.isChecked())

    return aps


def from_annoparams(
    aps: Annoparams,
    load: LoadPanel,
    annot: AnnotationPanel,
    removal: RemovalPanel,
) -> None:
    """Push an ``Annoparams`` onto the parameter widgets (= ``push_guiparams``)."""
    # -- Section 1 -------------------------------------------------------------
    load.transform_combo.setCurrentText(aps.transform_matrix_str)
    load.wavelet_lp_check.setChecked(bool(aps.lowpass))
    load.wavelet_lp_combo.setCurrentText(aps.wavelet_name_lowpass)
    load.wavelet_lp_level.setCurrentText(str(int(aps.wavelet_level_lowpass)))
    load.wavelet_hp_check.setChecked(bool(aps.highpass))
    load.wavelet_hp_combo.setCurrentText(aps.wavelet_name_highpass)
    load.wavelet_hp_level.setCurrentText(str(int(aps.wavelet_level_highpass)))
    load.baseline_check.setChecked(bool(aps.baseline_correct_flag))
    load.maxbpm_edit.setText(_fmt(aps.maxBPM))
    load.pkthresh_edit.setText(_fmt(aps.pkthresh))
    load.pkfilter_check.setChecked(bool(aps.pkfilter))
    load.cwt_spike_check.setChecked(bool(aps.cwt_spike_removal))
    load.interpolate_check.setChecked(bool(aps.interpolate))
    load.pacer_scale_edit.setText(_fmt(aps.pacer_maxscale))
    load.pacer_zcut_edit.setText(_fmt(aps.pacer_zcut))
    load.pacer_zpk_edit.setText(_fmt(aps.pacer_zpk))
    load.pacer_leads_edit.setText(_fmt(aps.pacer_spike_num))
    load.width_filter_check.setChecked(bool(aps.spike_removal))
    load.pacing_thresh_edit.setText(_fmt(aps.pacer_thresh))
    load.pacing_width_edit.setText(_fmt(aps.pacer_spike_width))

    # -- Section 3 -------------------------------------------------------------
    annot.auto_width_check.setChecked(bool(aps.autoMF))
    annot.auto_width_edit.setText(_fmt(aps.autoMF_thresh))
    annot.qr_width_edit.setText(_fmt(aps.QRwidth))
    annot.rs_width_edit.setText(_fmt(aps.RSwidth))
    annot.st_start_edit.setText(_fmt(aps.STstart))
    annot.st_end_edit.setText(_fmt(aps.STend))
    annot.tend_method_combo.setCurrentText(aps.Tendstr)
    annot.align_combo.setCurrentText(aps.align_flag)
    annot.zero_ref_combo.setCurrentText(_FLAG_TO_ZERO_REF[aps.baseline_flag])
    annot.vcg_origin_combo.setCurrentText(_FLAG_TO_VCG_ORIGIN[aps.origin_flag])
    annot.median_anno_combo.setCurrentText(aps.median_reanno_method)
    annot.debug_check.setChecked(bool(aps.debug))

    # -- Section 9 -------------------------------------------------------------
    removal.auto_outliers_check.setChecked(bool(aps.outlier_removal))
    removal.cutoff_edit.setText(_fmt(aps.modz_cutoff))
    removal.auto_pvc_check.setChecked(bool(aps.pvc_removal))
    # Fraction -> percent; round(...,6) kills float dust (0.95*100 == 94.9999…).
    removal.xcorr_thresh_edit.setText(_fmt(round(aps.pvcthresh * 100, 6)))
    removal.rmse_thresh_edit.setText(_fmt(aps.rmse_pvcthresh))
    removal.remove_native_radio.setChecked(bool(aps.keep_pvc))
    removal.remove_pvcs_radio.setChecked(not aps.keep_pvc)


def pull_module_flags(util_page: UtilitiesPage) -> ModuleFlags:
    """Read the Utilities-page module checkboxes into a :class:`ModuleFlags`.

    Ports the ``flags`` struct the MATLAB GUI builds on every Calculate
    (``braveheart_gui.m:866-877``): the three "ECG/VCG Processing Options"
    checkboxes decide which of ``geh`` / ``lead_morph`` / ``vcg_morph`` are actually
    computed vs. filled with NaN by ``module_output``. Unlike the parameter widgets
    above these are **not** part of ``Annoparams`` — they are a separate config
    object, so this lives beside (not inside) :func:`to_annoparams`.
    """
    return ModuleFlags(
        vcg_calc_flag=util_page.geh_option_check.isChecked(),
        lead_morph_flag=util_page.lead_morph_option_check.isChecked(),
        vcg_morph_flag=util_page.vcg_morph_option_check.isChecked(),
    )


__all__ = ["from_annoparams", "pull_module_flags", "to_annoparams"]
