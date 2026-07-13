"""Demographics ↔ Utilities-page widgets — the two view-layer string mappings.

Pure presentation logic (no computation; see ``PORTING-GUI.md`` §3): the *parsing* of
demographics from a file lives in :mod:`braveheart.io`, and these two functions only
move strings between that parsed result and the GUI widgets.

- :func:`apply_demographics` — file → widgets, the auto-fill after a load (port of
  ``braveheart_gui.m:3357-3387``): the raw ``EcgDemographics`` category strings are
  matched (case-insensitively) onto the Utilities-page dropdowns; BMI is always shown
  ``"N/A"`` (MUSE metadata never carries it).
- :func:`pull_demographics` — widgets → the numeric :class:`Demographics` flags the
  library's normal-range functions expect (port of ``pull_gui_demographics.m``):
  ``male``/``white`` become 0/1, unknown/other → ``None`` (downstream falls back to
  the population mean). Ready for D3's ``NormalVals``; its ``state`` wiring lands there.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from braveheart.gui.state import Demographics
from braveheart.io import MISSING, EcgDemographics

if TYPE_CHECKING:
    from braveheart.gui.panels.utilities_page import UtilitiesPage


def _to_float(text: str) -> float | None:
    """Parse a demographics line-edit; ``None`` when blank/``N/A``/non-numeric."""
    try:
        return float(text)
    except ValueError:
        return None


def apply_demographics(util_page: UtilitiesPage, demo: EcgDemographics) -> None:
    """Fill the Utilities-page demographics widgets from a parsed file (auto-fill).

    Ports ``braveheart_gui.m:3357-3387``. Sex/race are matched by string (the port's
    combo item order differs from MATLAB's dropdown ``Value`` order, so index mapping
    would be wrong); BMI is never abstracted from the file.
    """
    util_page.inputs["age_txt"].setText(demo.age)

    sex = demo.sex.strip().lower()
    if sex in ("f", "female"):
        gender = "F"
    elif sex in ("m", "male"):
        gender = "M"
    elif sex == MISSING.lower():
        gender = "N/A"
    else:  # present but not binary male/female
        gender = "O"
    util_page.gender_combo.setCurrentText(gender)

    race = demo.race.strip().lower()
    if race in ("white", "caucasian"):
        race_display = "White"
    elif race in (MISSING.lower(), "unknown", "unk", "u", "undefined", "und"):
        race_display = "N/A"
    else:  # present but not white
        race_display = "Other"
    util_page.race_combo.setCurrentText(race_display)

    # BMI is not carried in ECG metadata; always shown missing (must be typed manually).
    util_page.inputs["bmi_txt"].setText(MISSING)


def pull_demographics(util_page: UtilitiesPage) -> Demographics:
    """Read the Utilities-page demographics widgets into numeric flags.

    Ports ``pull_gui_demographics.m``: ``male``/``white`` are 0/1, and any
    unknown/other/missing selection (``"O"``/``"N/A"``/``"Other"``) yields ``None`` so
    the normal-range regression treats it as missing (population mean). ``age``/``bmi``
    parse to a float or ``None``.
    """
    gender = util_page.gender_combo.currentText()
    male: float | None
    if gender == "M":
        male = 1.0
    elif gender == "F":
        male = 0.0
    else:
        male = None

    race = util_page.race_combo.currentText()
    white: float | None
    if race == "White":
        white = 1.0
    elif race == "Other":
        white = 0.0
    else:
        white = None

    return Demographics(
        age=_to_float(util_page.inputs["age_txt"].text()),
        male=male,
        white=white,
        bmi=_to_float(util_page.inputs["bmi_txt"].text()),
    )


__all__ = ["apply_demographics", "pull_demographics"]
