"""C2: the format-agnostic demographics entry point (``io.load_demographics``).

Port of ``xml_demographics.m`` wired into the loader/registry: a caller asks the
registry for a file's demographics without knowing the format. MUSE is the only
implemented branch; every other format falls back to the all-``N/A`` default
(``xml_demographics.m``'s ``otherwise``).

The bundled MUSE examples are de-identified (no ``<PatientDemographics>``), so a
synthetic fixture (``DEMO_DIR``) supplies the populated case.
"""

from __future__ import annotations

import pytest

from braveheart.io import EcgDemographics, load_demographics
from braveheart.io.registry import REGISTRY
from tests.golden import DEMO_DIR, EDF_DIR, MUSE_DIR

_SYNTH = DEMO_DIR / "example_demographics.xml"


def test_muse_examples_are_deidentified() -> None:
    """The vendored MUSE examples carry no demographics -> all N/A but the filename."""
    for i in (1, 2, 3, 4):
        demo = load_demographics(MUSE_DIR / f"example{i}.xml", "muse_xml")
        # Filename is always set (MATLAB unconditionally); everything else stays N/A.
        assert demo == EcgDemographics(filename=f"example{i}.xml")


def test_muse_populated_fixture() -> None:
    """The synthetic MUSE XML's <PatientDemographics> is read verbatim."""
    demo = load_demographics(_SYNTH, "muse_xml")
    assert demo == EcgDemographics(
        filename="example_demographics.xml",
        patient_id="SYNTH-0001",
        age="72",
        sex="MALE",
        race="Caucasian",
    )


def test_format_autodetect_by_extension() -> None:
    """No explicit format: .xml autodetects to muse_xml, same result."""
    assert load_demographics(_SYNTH) == load_demographics(_SYNTH, "muse_xml")


def test_format_without_demographics_capability_returns_default() -> None:
    """A loader that defines no load_demographics -> all-N/A (the getattr-None path)."""
    assert REGISTRY["edf"].demographics is None
    edf = next(EDF_DIR.glob("*.edf"))
    assert load_demographics(edf, "edf") == EcgDemographics()


def test_unknown_format_raises() -> None:
    with pytest.raises(ValueError, match="unknown or unimplemented format"):
        load_demographics(_SYNTH, "not_a_format")
