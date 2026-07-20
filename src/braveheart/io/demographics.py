"""Patient demographics carried by an ECG file (``original/xml_demographics.m``).

A loader-agnostic value type for the demographic fields an ECG file carries. It
deliberately imports **nothing** from the rest of :mod:`braveheart.io` so that
individual loader modules can return it without creating an import cycle with
:mod:`braveheart.io.registry`.

The full MATLAB ``M`` struct is modelled (``Filename`` / ``PatientID`` / name /
``DOB`` / ``Age`` / ``Sex`` / ``Race`` / ``Date`` / ``Time``): the normal-range
covariate pull (:func:`braveheart.gui.demographics.pull_demographics`) uses only
``age`` / ``sex`` / ``race``, but the Utilities "View Data" table shows every field
(= MATLAB's ``read_xml_metadata_button``). Field **declaration order matches
MATLAB's display order** so a plain ``dataclasses.fields`` walk renders the table in
the same order. All values are raw strings and default to ``"N/A"`` — the sentinel
MATLAB uses for "not present in the file" — so a loader that omits a field, or a
format with no demographics support at all, yields the same missing-data marker the
downstream mapping already understands.
"""

from __future__ import annotations

from dataclasses import dataclass

#: Sentinel for a demographic field absent from the file (MATLAB ``'N/A'``).
MISSING = "N/A"


@dataclass(frozen=True)
class EcgDemographics:
    """The ``xml_demographics`` ``M`` struct as raw strings (``MISSING`` if absent).

    ``age`` is kept as text (it is only ever placed in a line-edit or a table cell);
    ``sex`` / ``race`` are the file's raw category strings, mapped to the GUI dropdowns
    downstream. The remaining fields (filename, ID, name, DOB, acquisition date/time)
    are display-only metadata for the View-Data table. Declaration order = MATLAB's
    display order.
    """

    filename: str = MISSING
    patient_id: str = MISSING
    firstname: str = MISSING
    lastname: str = MISSING
    dob: str = MISSING
    age: str = MISSING
    sex: str = MISSING
    race: str = MISSING
    date: str = MISSING
    time: str = MISSING


__all__ = ["MISSING", "EcgDemographics"]
