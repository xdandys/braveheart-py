"""The Section-6 measurement readouts — port of ``update_gui_values.m``.

One MATLAB function fills 89 values; in this port they live on three center pages
(VCG Calculations, VCG Speed, VCG Morphology), so the spec tables and the single fill
pass live here rather than in any one panel. Beat stats (Section 3) and the X-Corr
readouts (Section 4) come from the same MATLAB function but were already wired in D1.

Pure presentation (``PORTING-GUI.md`` §3): a ``getattr`` off the already-computed result
objects, MATLAB-compatible rounding, and string formatting. The two pieces that are
*not* presentation escape to the library — :func:`~braveheart.metrics.derived_intervals`
(JT/QTc) and ``NormalVals``/``AbnormalVals`` (the arrows' source, classified in
``Controller._classify_normal``).
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from braveheart.math import matlab_round
from braveheart.metrics import NormalVals, derived_intervals

if TYPE_CHECKING:
    from braveheart.gui.panels._readout_page import ReadoutPage
    from braveheart.gui.panels.morphology_page import MorphologyPage
    from braveheart.gui.panels.speed_page import SpeedPage
    from braveheart.gui.panels.vcg_calc_page import VcgCalcPage
    from braveheart.gui.state import AppState

#: ``clear_GEH_calculations_GUI.m`` blanks every readout to a literal ``0`` (and the
#: three speed *times* to ``"0 ms"``), which is also the pages' inert start state.
BLANK = "0"
BLANK_TIME = "0 ms"

#: U+2191 / U+2193 — MATLAB's ``char(8593)`` / ``char(8595)`` (``update_gui_values.m``).
UP_ARROW = "↑"
DOWN_ARROW = "↓"

#: The 43 GEH readouts whose tag is just ``<VCGCalc field>_txt``, all rounded to 2 dp
#: (``update_gui_values.m:26-82``). Order follows the MATLAB source.
GEH_FIELDS: tuple[str, ...] = (
    "svg_x", "svg_y", "svg_z",
    "sai_x", "sai_y", "sai_z", "sai_vm", "sai_qrst",
    "qrst_angle_area", "qrst_angle_peak",
    "qrst_angle_area_frontal", "qrst_angle_peak_frontal",
    "q_peak_el", "q_peak_az", "q_area_el", "q_area_az",
    "t_peak_el", "t_peak_az", "t_area_el", "t_area_az",
    "svg_qrs_angle_area", "svg_qrs_angle_peak",
    "svg_t_angle_area", "svg_t_angle_peak",
    "svg_area_el", "svg_area_az", "svg_peak_el", "svg_peak_az",
    "svg_area_mag", "svg_peak_mag",
    "q_peak_mag", "t_peak_mag", "q_area_mag", "t_area_mag",
    "svg_svg_angle", "svg_area_qrs_peak_angle",
    "qrst_distance_peak", "qrst_distance_area",
    "vcg_length_qrst", "vcg_length_qrs", "vcg_length_t",
    "peak_qrst_ratio", "area_qrst_ratio",
)  # fmt: skip

#: The Basic-Parameters readouts sourced straight off ``VCGCalc``: ``(tag, field, dp)``
#: (``update_gui_values.m:123-139``). ``hr_txt`` is filled at Load, not here, and JT/QTc
#: are derived — see :func:`_fill_basic_params`.
BASIC_FIELDS: tuple[tuple[str, str, int], ...] = (
    ("qrs_txt", "qrs_int", 0),
    ("qt_txt", "qt_int", 0),
    ("tpeak_txt", "vm_tpeak_time", 0),
    ("tpeak_qt_txt", "vm_tpeak_tend_ratio", 3),
)

#: The speed readouts (``update_gui_values.m:86-102``): ``(tag, VCGCalc field, dp)``.
#: The tag and field names are deliberately *not* parallel (``max_qrst_speed_txt`` ←
#: ``speed_max``). The six commented-out ``min_*`` tags upstream are not ported.
SPEED_FIELDS: tuple[tuple[str, str, int], ...] = (
    ("max_qrst_speed_txt", "speed_max", 4),
    ("med_qrst_speed_txt", "speed_med", 4),
    ("max_qrs_speed_txt", "speed_qrs_max", 4),
    ("med_qrs_speed_txt", "speed_qrs_med", 4),
    ("max_t_speed_txt", "speed_t_max", 4),
    ("med_t_speed_txt", "speed_t_med", 4),
)

#: The three speed *times*, which MATLAB renders with the unit baked in
#: (``sprintf("%.0f ms", …)``): ``(tag, VCGCalc field)``.
SPEED_TIME_FIELDS: tuple[tuple[str, str], ...] = (
    ("max_qrst_speed_time_txt", "time_speed_max"),
    ("max_qrs_speed_time_txt", "time_speed_qrs_max"),
    ("max_t_speed_time_txt", "time_speed_t_max"),
)

#: The VCG-morphology readouts (``update_gui_values.m:162-181``), sourced off
#: ``VCGMorphology`` (*not* ``geh``): ``(tag, field, dp)``. Loop metrics round to 3 dp,
#: the angles/TCRT/TMD to 2.
MORPH_FIELDS: tuple[tuple[str, str, int], ...] = (
    ("qrsloop_residual_txt", "qrsloop_residual", 3),
    ("qrsloop_rmse_txt", "qrsloop_rmse", 3),
    ("qrsloop_roundness_txt", "qrsloop_roundness", 3),
    ("qrsloop_area_txt", "qrsloop_area", 3),
    ("qrsloop_perimeter_txt", "qrsloop_perimeter", 3),
    ("tloop_residual_txt", "tloop_residual", 3),
    ("tloop_rmse_txt", "tloop_rmse", 3),
    ("tloop_roundness_txt", "tloop_roundness", 3),
    ("tloop_area_txt", "tloop_area", 3),
    ("tloop_perimeter_txt", "tloop_perimeter", 3),
    ("TCRT_txt", "TCRT", 2),
    ("TCRT_angle_txt", "TCRT_angle", 2),
    ("qrst_dihedral_ang_txt", "qrst_dihedral_ang", 2),
    ("TMD_txt", "TMD", 2),
    ("TWR_abs_txt", "TWR_abs", 3),
    ("TWR_rel_txt", "TWR_rel", 3),
)

#: The 10 metrics with published normal ranges, hence the only ones that can carry an
#: arrow. MATLAB loops ``i = 6:nml.length()`` — i.e. skips the five leading demographic
#: properties (``update_gui_values.m:197``) — so slicing the labels reproduces it.
ARROW_FIELDS: tuple[str, ...] = tuple(NormalVals.labels()[5:])


def format_matlab(value: float, decimals: int = 0) -> str:
    """Format a number the way ``set(handle, 'String', round(v, n))`` does.

    MATLAB is handed a *numeric*, not a string, so it converts with ``num2str``: the
    value is rounded to ``decimals`` places but **trailing zeros are dropped** —
    ``round(1.50, 2)`` displays as ``"1.5"``, not ``"1.50"``. ``NaN``/``Inf`` render as
    themselves, and negative zero collapses to ``"0"``.
    """
    if math.isnan(value):
        return "NaN"
    if math.isinf(value):
        return "Inf" if value > 0 else "-Inf"
    rounded = float(matlab_round(value, decimals))
    if rounded == 0:  # kill the sign on -0.0, which MATLAB prints as plain "0"
        rounded = 0.0
    text = f"{rounded:.{max(decimals, 0)}f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def format_ms(value: float) -> str:
    """Format a speed time the way ``sprintf("%.0f ms", v)`` does.

    Distinct from :func:`format_matlab`: ``sprintf`` is C-style, so a tie rounds to even
    rather than away from zero, and the unit is part of the string. Non-finite values
    are upper-cased to match MATLAB (Python renders them lower-case).
    """
    if math.isnan(value):
        return "NaN ms"
    if math.isinf(value):
        return f"{'Inf' if value > 0 else '-Inf'} ms"
    return f"{value:.0f} ms"


def _set(page: ReadoutPage, tag: str, text: str) -> None:
    """Write one readout label, tolerating a page that lacks the tag."""
    if tag in page.readouts:
        page.readouts[tag].setText(text)


def _blank(page: ReadoutPage, *, keep: str = "") -> None:
    """Reset every readout on a page (``clear_GEH_calculations_GUI.m``)."""
    for tag, label in page.readouts.items():
        if tag == keep:
            continue
        label.setText(BLANK_TIME if tag.endswith("_time_txt") else BLANK)


def _fill_basic_params(page: VcgCalcPage, state: AppState) -> None:
    """The Basic Parameters box: the two raw intervals plus JT and both QTc's."""
    geh = state.geh
    assert geh is not None  # noqa: S101 - caller guards
    for tag, field, dp in BASIC_FIELDS:
        _set(page, tag, format_matlab(getattr(geh, field), dp))

    # MATLAB reads handles.hr, which Load set and Calculate never refreshes. Safe Mode
    # leaves it unset; NaN then propagates into both QTc's, exactly as MATLAB would.
    hr = state.hr if state.hr is not None else math.nan
    derived = derived_intervals(geh.qt_int, geh.qrs_int, hr)
    _set(page, "jt_txt", format_matlab(derived.jt, 0))
    _set(page, "qtc_b_txt", format_matlab(derived.qtc_bazett, 0))
    _set(page, "qtc_f_txt", format_matlab(derived.qtc_fridericia, 0))


def _mark_out_of_range(page: VcgCalcPage, state: AppState) -> None:
    """Append ↑/↓ to the metrics outside this patient's normal range.

    Ports ``update_gui_values.m:194-216``: ``+1`` (above the ULN) gets an up arrow,
    ``-1`` (below the LLN) a down arrow, ``0`` nothing. MATLAB has to ``erase`` any
    arrow it previously appended; the port re-renders every value from scratch each
    pass, so there is nothing to erase.

    **Deviation (§4):** MATLAB always draws these. Its "Highlight select out of range
    values" checkbox is a dead control — an empty callback stub, and the ``if`` that
    once guarded this block was deleted upstream, leaving only the two orphaned comments
    at ``update_gui_values.m:187`` and ``:218``. The port makes the checkbox do what its
    label says; the caller passes its state as ``highlight``.
    """
    abnormal = state.abnormal_vals
    if abnormal is None:
        return
    for field in ARROW_FIELDS:
        flag = getattr(abnormal, field)
        if flag == 0:
            continue
        label = page.readouts[f"{field}_txt"]
        label.setText(label.text() + (UP_ARROW if flag > 0 else DOWN_ARROW))


def refresh_readouts(
    state: AppState,
    calc_page: VcgCalcPage,
    speed_page: SpeedPage,
    morph_page: MorphologyPage,
    *,
    highlight: bool,
) -> None:
    """Repaint every Section-6 readout from ``state`` (= ``update_gui_values.m``).

    Blanks a page whose source object is ``None`` — before Calculate, after a Load
    clears the previous results, or (from H3) when that module's flag is off. ``geh``
    and ``vcg_morph`` are checked independently because the module flags can null one
    without the other.

    ``hr_txt`` is the exception: MATLAB fills it in the *Load* path
    (``braveheart_gui.m:3595``) and pointedly leaves it out of the clear (its line in
    ``clear_GEH_calculations_GUI.m:95`` is commented out), so it survives here too.
    """
    _set(
        calc_page,
        "hr_txt",
        BLANK if state.hr is None else format_matlab(state.hr, 0),
    )

    if state.geh is None:
        _blank(calc_page, keep="hr_txt")
        _blank(speed_page)
    else:
        geh = state.geh
        for field in GEH_FIELDS:
            _set(calc_page, f"{field}_txt", format_matlab(getattr(geh, field), 2))
        _fill_basic_params(calc_page, state)
        for tag, field, dp in SPEED_FIELDS:
            _set(speed_page, tag, format_matlab(getattr(geh, field), dp))
        for tag, field in SPEED_TIME_FIELDS:
            _set(speed_page, tag, format_ms(getattr(geh, field)))
        if highlight:
            _mark_out_of_range(calc_page, state)

    if state.vcg_morph is None:
        _blank(morph_page)
    else:
        for tag, field, dp in MORPH_FIELDS:
            _set(morph_page, tag, format_matlab(getattr(state.vcg_morph, field), dp))


__all__ = [
    "ARROW_FIELDS",
    "BASIC_FIELDS",
    "BLANK",
    "BLANK_TIME",
    "DOWN_ARROW",
    "GEH_FIELDS",
    "MORPH_FIELDS",
    "SPEED_FIELDS",
    "SPEED_TIME_FIELDS",
    "UP_ARROW",
    "format_matlab",
    "format_ms",
    "refresh_readouts",
]
