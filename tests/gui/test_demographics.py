"""C2: demographics view mapping + auto-fill (``gui/demographics.py``).

Two pure string mappings and the load-time auto-fill they drive:

- :func:`apply_demographics` — file → Utilities widgets (``braveheart_gui.m:3357``).
- :func:`pull_demographics` — widgets → numeric flags (``pull_gui_demographics.m``).
- the MainWindow wiring that fills the widgets whenever a file loads.
"""

from __future__ import annotations

import pytest

from braveheart.gui.controller import Controller
from braveheart.gui.demographics import apply_demographics, pull_demographics
from braveheart.gui.main_window import MainWindow
from braveheart.gui.panels.utilities_page import UtilitiesPage
from braveheart.io import EcgDemographics
from tests.golden import DEMO_DIR, MUSE_DIR

_SYNTH = DEMO_DIR / "example_demographics.xml"


def _util() -> UtilitiesPage:
    return UtilitiesPage(Controller())


# -- apply_demographics (file -> widgets) --------------------------------------


@pytest.mark.parametrize(
    ("sex", "expected"),
    [
        ("f", "F"),
        ("female", "F"),
        ("Female", "F"),
        ("m", "M"),
        ("MALE", "M"),
        ("N/A", "N/A"),
        ("nonbinary", "O"),  # present but not binary male/female
        ("X", "O"),
    ],
)
def test_apply_sex_mapping(qapp: object, sex: str, expected: str) -> None:
    up = _util()
    apply_demographics(up, EcgDemographics(sex=sex))
    assert up.gender_combo.currentText() == expected


@pytest.mark.parametrize(
    ("race", "expected"),
    [
        ("white", "White"),
        ("Caucasian", "White"),
        ("N/A", "N/A"),
        ("unknown", "N/A"),
        ("unk", "N/A"),
        ("u", "N/A"),
        ("undefined", "N/A"),
        ("und", "N/A"),
        ("Black/African American", "Other"),
        ("Asian", "Other"),
    ],
)
def test_apply_race_mapping(qapp: object, race: str, expected: str) -> None:
    up = _util()
    apply_demographics(up, EcgDemographics(race=race))
    assert up.race_combo.currentText() == expected


def test_apply_age_passthrough_and_bmi_always_na(qapp: object) -> None:
    up = _util()
    apply_demographics(up, EcgDemographics(age="72", sex="MALE", race="Caucasian"))
    assert up.inputs["age_txt"].text() == "72"
    assert up.inputs["bmi_txt"].text() == "N/A"  # never abstracted from the file


# -- pull_demographics (widgets -> numeric flags) ------------------------------


@pytest.mark.parametrize(
    ("gender", "male"),
    [("M", 1.0), ("F", 0.0), ("O", None), ("N/A", None)],
)
def test_pull_sex_flag(qapp: object, gender: str, male: float | None) -> None:
    up = _util()
    up.gender_combo.setCurrentText(gender)
    assert pull_demographics(up).male == male


@pytest.mark.parametrize(
    ("race", "white"),
    [("White", 1.0), ("Other", 0.0), ("N/A", None)],
)
def test_pull_race_flag(qapp: object, race: str, white: float | None) -> None:
    up = _util()
    up.race_combo.setCurrentText(race)
    assert pull_demographics(up).white == white


@pytest.mark.parametrize(
    ("text", "expected"),
    [("72", 72.0), ("25.3", 25.3), ("N/A", None), ("", None)],
)
def test_pull_numeric_parse(qapp: object, text: str, expected: float | None) -> None:
    up = _util()
    up.inputs["age_txt"].setText(text)
    up.inputs["bmi_txt"].setText(text)
    demo = pull_demographics(up)
    assert demo.age == expected
    assert demo.bmi == expected


# -- load-time auto-fill (the MainWindow wiring) -------------------------------


def test_load_fills_demographics(qapp: object) -> None:
    """Loading a MUSE file with demographics fills the Utilities widgets."""
    win = MainWindow()
    win.controller.load(str(_SYNTH), "muse_xml")
    up = win.info_stack.utilities_page
    assert up.inputs["age_txt"].text() == "72"
    assert up.gender_combo.currentText() == "M"
    assert up.race_combo.currentText() == "White"
    assert up.inputs["bmi_txt"].text() == "N/A"


def test_load_deidentified_shows_na(qapp: object) -> None:
    """A de-identified example loads with all demographics N/A."""
    win = MainWindow()
    win.controller.load(str(MUSE_DIR / "example1.xml"), "muse_xml")
    up = win.info_stack.utilities_page
    assert up.gender_combo.currentText() == "N/A"
    assert up.race_combo.currentText() == "N/A"
    assert up.inputs["age_txt"].text() == "N/A"


def _type_demographics(win: MainWindow) -> None:
    up = win.info_stack.utilities_page
    up.inputs["age_txt"].setText("25")
    up.inputs["bmi_txt"].setText("20")
    up.gender_combo.setCurrentText("F")
    up.race_combo.setCurrentText("White")


def _widget_demographics(win: MainWindow) -> tuple[str, str, str, str]:
    up = win.info_stack.utilities_page
    return (
        up.inputs["age_txt"].text(),
        up.gender_combo.currentText(),
        up.race_combo.currentText(),
        up.inputs["bmi_txt"].text(),
    )


def test_calculate_does_not_clobber_typed_demographics(qapp: object) -> None:
    """Regression: Calculate used to wipe hand-entered demographics back to N/A.

    The auto-fill was wired to ``state_changed``, which Calculate/removal also emit —
    so every Calculate re-applied the *file's* demographics (all N/A on the
    de-identified examples) over whatever the user had typed. It now listens to
    ``file_loaded``, as MATLAB does (the fill lives inside ``reload_Callback``).
    """
    win = MainWindow()
    win.controller.load(str(MUSE_DIR / "example2.xml"), "muse_xml")
    _type_demographics(win)

    win.controller.calculate()
    assert _widget_demographics(win) == ("25", "F", "White", "20")
    assert win.controller.state.demographics.age == 25.0

    # ...and a second Calculate must reuse them, not silently fall back to the
    # population means (the sharper edge of the same bug: the arrows would change).
    win.controller.calculate()
    assert _widget_demographics(win) == ("25", "F", "White", "20")
    demo = win.controller.state.demographics
    assert (demo.age, demo.male, demo.white, demo.bmi) == (25.0, 0.0, 1.0, 20.0)


def test_load_still_overwrites_typed_demographics(qapp: object) -> None:
    """A *new file* must reset them — the fix must not turn the fill off entirely."""
    win = MainWindow()
    win.controller.load(str(MUSE_DIR / "example2.xml"), "muse_xml")
    _type_demographics(win)
    win.controller.load(str(_SYNTH), "muse_xml")
    assert _widget_demographics(win) == ("72", "M", "White", "N/A")


def test_file_loaded_fires_only_for_files(qapp: object) -> None:
    """`file_loaded` tracks Load/Reload only; Calculate must not raise it."""
    c = Controller()
    fired: list[int] = []
    c.file_loaded.connect(lambda: fired.append(1))

    c.load(str(MUSE_DIR / "example2.xml"), "muse_xml")
    assert fired == [1]
    c.reload()
    assert fired == [1, 1]
    c.calculate()
    assert fired == [1, 1]  # unchanged — Calculate is not a file event
    c.remove_outliers()
    assert fired == [1, 1]
