"""D3: the Section-6 measurement readouts (= ``update_gui_values.m``).

The numeric oracle (PORTING-GUI.md §6) is the CLI: every metric column the CSV carries
is named for its dataclass field, and every GUI readout is tagged ``<field>_txt``, so
all 76 readouts can be checked mechanically against ``braveheart analyze`` for the same
file and params. No number is ever eyeballed.
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

import pytest
from PySide6.QtWidgets import QLabel

from braveheart.cli import main as cli_main
from braveheart.gui.main_window import MainWindow
from braveheart.gui.readouts import (
    ARROW_FIELDS,
    BASIC_FIELDS,
    DOWN_ARROW,
    GEH_FIELDS,
    MORPH_FIELDS,
    SPEED_FIELDS,
    SPEED_TIME_FIELDS,
    UP_ARROW,
    format_matlab,
    format_ms,
)
from braveheart.metrics import derived_intervals
from tests.golden import MUSE_DIR

_ECG = "example1.xml"
_ARROWS = (UP_ARROW, DOWN_ARROW)


def _analyze_row(ecg: Path, out: Path) -> dict[str, str]:
    """One `braveheart analyze` CSV row as {column: value} (= tests/test_cli.py)."""
    assert cli_main(["analyze", str(ecg), "--format", "muse_xml", "-o", str(out)]) == 0
    rows = list(csv.reader(out.read_text().splitlines()))
    return dict(zip(rows[0], rows[1], strict=True))


def _calculated_window() -> MainWindow:
    w = MainWindow()
    w.controller.load(str(MUSE_DIR / _ECG), "muse_xml")
    w.controller.calculate()
    return w


def _text(label: QLabel) -> str:
    """The readout text with any out-of-range arrow stripped."""
    return label.text().rstrip("".join(_ARROWS))


# -- the oracle: every readout equals the CLI ----------------------------------


def test_all_readouts_match_the_cli(qapp: object, tmp_path: Path) -> None:
    """All 76 readouts across the three Section-6 pages equal `braveheart analyze`."""
    w = _calculated_window()
    csv_row = _analyze_row(MUSE_DIR / _ECG, tmp_path / "analyze.csv")
    calc = w.info_stack.calc_page.readouts
    speed = w.info_stack.speed_page.readouts
    morph = w.info_stack.morphology_page.readouts

    checked = 0
    for field in GEH_FIELDS:  # 43 GEH values, 2 dp
        expected = format_matlab(float(csv_row[field]), 2)
        assert _text(calc[f"{field}_txt"]) == expected, field
        checked += 1
    for tag, field, dp in BASIC_FIELDS:  # qrs/qt/tpeak/tpeak_qt straight off VCGCalc
        assert _text(calc[tag]) == format_matlab(float(csv_row[field]), dp), tag
        checked += 1
    for tag, field, dp in SPEED_FIELDS:  # 6 speeds, 4 dp
        assert _text(speed[tag]) == format_matlab(float(csv_row[field]), dp), tag
        checked += 1
    for tag, field in SPEED_TIME_FIELDS:  # 3 times, "%.0f ms"
        assert _text(speed[tag]) == format_ms(float(csv_row[field])), tag
        checked += 1
    for tag, field, dp in MORPH_FIELDS:  # 16 VCG-morphology values
        assert _text(morph[tag]) == format_matlab(float(csv_row[field]), dp), tag
        checked += 1

    # HR + the derived intervals are not VCGCalc fields; rebuild them from the CSV.
    hr, qt, qrs = (float(csv_row[c]) for c in ("hr", "qt_int", "qrs_int"))
    derived = derived_intervals(qt, qrs, hr)
    assert _text(calc["hr_txt"]) == format_matlab(hr, 0)
    assert _text(calc["jt_txt"]) == format_matlab(derived.jt, 0)
    assert _text(calc["qtc_b_txt"]) == format_matlab(derived.qtc_bazett, 0)
    assert _text(calc["qtc_f_txt"]) == format_matlab(derived.qtc_fridericia, 0)
    checked += 4

    assert checked == 76  # the full update_gui_values.m footprint, minus D1's 15


def test_no_readout_is_left_at_its_placeholder(qapp: object) -> None:
    """Guard against a tag silently missing from the spec tables (it would stay "0")."""
    w = _calculated_window()
    for page in (w.info_stack.calc_page, w.info_stack.speed_page):
        assert not [t for t, lbl in page.readouts.items() if lbl.text() == "0"]
    assert not [
        t
        for t, lbl in w.info_stack.morphology_page.readouts.items()
        if _text(lbl) == "0"
    ]


# -- the state gate ------------------------------------------------------------


def test_blank_until_calculate(qapp: object) -> None:
    """Load fills only hr_txt; every other readout waits for Calculate."""
    w = MainWindow()
    w.controller.load(str(MUSE_DIR / _ECG), "muse_xml")

    assert w.info_stack.calc_page.readouts["hr_txt"].text() not in ("0", "")
    for tag, label in w.info_stack.calc_page.readouts.items():
        if tag != "hr_txt":
            assert label.text() == "0", tag
    for tag, label in w.info_stack.speed_page.readouts.items():
        assert label.text() == ("0 ms" if tag.endswith("_time_txt") else "0"), tag
    for label in w.info_stack.morphology_page.readouts.values():
        assert label.text() == "0"


def test_reload_clears_the_readouts(qapp: object) -> None:
    """A load after Calculate blanks the table again (= clear_GEH_calculations_GUI)."""
    w = _calculated_window()
    assert w.info_stack.calc_page.readouts["svg_x_txt"].text() != "0"

    w.controller.load(str(MUSE_DIR / "example2.xml"), "muse_xml")
    assert not w.controller.state.is_calculated
    assert w.info_stack.calc_page.readouts["svg_x_txt"].text() == "0"
    assert w.info_stack.morphology_page.readouts["TMD_txt"].text() == "0"
    # ...but hr_txt survives the clear, as it does in MATLAB (its line in
    # clear_GEH_calculations_GUI.m is commented out; Load re-sets it at :3595).
    assert w.info_stack.calc_page.readouts["hr_txt"].text() != "0"


# -- out-of-range arrows -------------------------------------------------------


def test_arrows_track_abnormal_vals(qapp: object) -> None:
    """Exactly the metrics AbnormalVals flags carry an arrow, in the right direction."""
    w = _calculated_window()
    abnormal = w.controller.state.abnormal_vals
    assert abnormal is not None
    calc = w.info_stack.calc_page.readouts

    flagged = 0
    for field in ARROW_FIELDS:
        flag = getattr(abnormal, field)
        text = calc[f"{field}_txt"].text()
        if flag > 0:
            assert text.endswith(UP_ARROW), field
            flagged += 1
        elif flag < 0:
            assert text.endswith(DOWN_ARROW), field
            flagged += 1
        else:
            assert not text.endswith(_ARROWS), field
    assert flagged  # example1 is abnormal enough to exercise the path at all

    # No readout outside the 10 comparable metrics may ever sprout an arrow.
    arrow_tags = {f"{f}_txt" for f in ARROW_FIELDS}
    for tag, label in calc.items():
        if tag not in arrow_tags:
            assert not label.text().endswith(_ARROWS), tag


def test_highlight_checkbox_toggles_arrows(qapp: object) -> None:
    """DEVIATION (§4): MATLAB's checkbox is dead; ours re-renders, no recalculate."""
    w = _calculated_window()
    calc = w.info_stack.calc_page.readouts
    marked = [t for t, lbl in calc.items() if lbl.text().endswith(_ARROWS)]
    assert marked
    numbers = {t: _text(lbl) for t, lbl in calc.items()}

    w.info_stack.utilities_page.highlight_check.setChecked(False)
    assert not [t for t, lbl in calc.items() if lbl.text().endswith(_ARROWS)]
    assert {t: lbl.text() for t, lbl in calc.items()} == numbers  # values unchanged

    w.info_stack.utilities_page.highlight_check.setChecked(True)
    assert [t for t, lbl in calc.items() if lbl.text().endswith(_ARROWS)] == marked


# -- demographics --------------------------------------------------------------


def test_calculate_pulls_demographics_from_the_widgets(qapp: object) -> None:
    """C2's dangling pull_demographics is now wired (= pull_gui_demographics.m)."""
    w = _calculated_window()
    util = w.info_stack.utilities_page
    util.inputs["age_txt"].setText("64")
    util.inputs["bmi_txt"].setText("31.5")
    util.gender_combo.setCurrentText("M")
    util.race_combo.setCurrentText("White")
    w.controller.calculate()

    demo = w.controller.state.demographics
    assert (demo.age, demo.bmi, demo.male, demo.white) == (64.0, 31.5, 1.0, 1.0)
    # ...and they reach the normal ranges, which are what the arrows read.
    nml = w.controller.state.normal_vals
    assert nml is not None
    assert (nml.age, nml.bmi, nml.male, nml.white) == (64.0, 31.5, 1.0, 1.0)
    assert (
        nml.hr == w.controller.state.hr
    )  # MATLAB passes handles.hr, not a re-derived HR


def test_demographics_change_moves_the_normal_range(qapp: object) -> None:
    """A different patient gets different bands — proving the pull is not decorative."""
    w = _calculated_window()
    util = w.info_stack.utilities_page

    util.inputs["age_txt"].setText("25")
    util.gender_combo.setCurrentText("F")
    w.controller.calculate()
    young = w.controller.state.normal_vals.svg_area_mag.copy()

    util.inputs["age_txt"].setText("80")
    util.gender_combo.setCurrentText("M")
    w.controller.calculate()
    old = w.controller.state.normal_vals.svg_area_mag

    assert not (young == old).all()


# -- the formatters ------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "decimals", "expected"),
    [
        (1.5, 2, "1.5"),  # num2str drops trailing zeros — NOT "1.50"
        (1.0, 2, "1"),
        (0.1, 2, "0.1"),
        (123.456, 2, "123.46"),
        (8.5, 0, "9"),  # MATLAB round: half away from zero, not banker's 8
        (-2.5, 0, "-3"),
        (-0.001, 2, "0"),  # -0.0 prints as a plain "0"
        (0.12345, 4, "0.1235"),
        (math.nan, 2, "NaN"),
        (math.inf, 2, "Inf"),
        (-math.inf, 2, "-Inf"),
    ],
)
def test_format_matlab(value: float, decimals: int, expected: str) -> None:
    assert format_matlab(value, decimals) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [(123.4, "123 ms"), (0.0, "0 ms"), (math.nan, "NaN ms"), (math.inf, "Inf ms")],
)
def test_format_ms(value: float, expected: str) -> None:
    assert format_ms(value) == expected
