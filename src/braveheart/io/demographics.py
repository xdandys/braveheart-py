"""Patient demographics carried by an ECG file (``original/xml_demographics.m``).

A minimal, loader-agnostic value type for the demographic fields the GUI fills in
after a load (age / sex / race). It deliberately imports **nothing** from the rest
of :mod:`braveheart.io` so that individual loader modules can return it without
creating an import cycle with :mod:`braveheart.io.registry`.

Only the three fields the GUI consumes are modelled (MATLAB's ``M`` struct also
carries name / ID / DOB / date / time, none of which the port needs). All default
to ``"N/A"`` — the sentinel MATLAB uses for "not present in the file" — so a loader
that omits a field, or a format with no demographics support at all, yields the same
missing-data marker the downstream mapping already understands.
"""

from __future__ import annotations

from dataclasses import dataclass

#: Sentinel for a demographic field absent from the file (MATLAB ``'N/A'``).
MISSING = "N/A"


@dataclass(frozen=True)
class EcgDemographics:
    """Age / sex / race read from an ECG file, as raw strings (``MISSING`` if absent).

    Ports the subset of MATLAB's ``xml_demographics`` ``M`` struct the GUI shows.
    ``age`` is kept as text (it is only ever placed in a line-edit); ``sex`` / ``race``
    are the file's raw category strings, mapped to the GUI dropdowns downstream.
    """

    age: str = MISSING
    sex: str = MISSING
    race: str = MISSING


__all__ = ["MISSING", "EcgDemographics"]
