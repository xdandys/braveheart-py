"""GE MUSE XML loader (``original/load_musexml.m``).

Decodes a GE MUSE ``RestingECG`` XML into an :class:`~braveheart.core.ecg12.ECG12`.
Only the eight directly-recorded leads (I, II, V1–V6) are stored in the file; the
limb leads (III, aVR, aVF, aVL) are reconstructed by :meth:`ECG12.from_leads`.

The waveform decode is integer-exact and load-bearing (``load_musexml.m:66-70``):
base64 → **little-endian ``int16``** → add ``FirstSampleBaseline`` → multiply by
``LeadAmplitudeUnitsPerBit`` (µV/bit) → divide by 1000 (µV → mV).
"""

from __future__ import annotations

import base64
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import numpy.typing as npt

from braveheart.core.ecg12 import ECG12
from braveheart.io.demographics import MISSING, EcgDemographics

# -- format registry metadata (assembled into a FormatSpec by io.registry) ---
FORMAT_ID = "muse_xml"
EXTENSIONS = (".xml",)
DEFAULT_HZ = 500

# LeadIDs kept from the file; the remaining four limb leads are reconstructed.
_MEASURED_LEADS = ("I", "II", "V1", "V2", "V3", "V4", "V5", "V6")


def _text(elem: ET.Element, tag: str) -> str:
    """Text of the first ``tag`` child of ``elem`` (MATLAB ``elget``)."""
    child = elem.find(tag)
    if child is None or child.text is None:
        raise ValueError(f"MUSE XML: missing <{tag}> element")
    return child.text.strip()


def _num(elem: ET.Element, tag: str) -> float:
    """Numeric text of the first ``tag`` child (MATLAB ``elgetn``)."""
    return float(_text(elem, tag))


def load_musexml(filename: str | Path, waveform: str = "rhythm") -> ECG12:
    """Load a GE MUSE XML ECG into an :class:`ECG12` (units mV).

    ``waveform`` selects the ``<WaveformType>`` to decode: ``'rhythm'`` (default,
    the continuous strip the pipeline uses) or ``'median'`` (the median beat).
    """
    key = waveform.lower()
    if key == "rhythm":
        want = "Rhythm"
    elif key == "median":
        want = "Median"
    else:
        raise ValueError(
            f"load_musexml: expected 'rhythm' or 'median', got {waveform!r}"
        )

    root = ET.parse(filename).getroot()

    # Pick the first <Waveform> whose <WaveformType> matches (load_musexml.m:45-48).
    wave: ET.Element | None = None
    for w in root.iter("Waveform"):
        wt = w.find("WaveformType")
        if wt is not None and wt.text is not None and wt.text.strip() == want:
            wave = w
            break
    if wave is None:
        raise ValueError(f"MUSE XML: no <Waveform> of type {want}")

    hz = _num(wave, "SampleBase")
    exp = _num(wave, "SampleExponent")
    if exp != 0:
        raise ValueError(f"MUSE XML: nonzero sample exponent {exp}")

    leads: dict[str, npt.NDArray[np.float64]] = {}
    for ld in wave.findall("LeadData"):
        gain = _num(ld, "LeadAmplitudeUnitsPerBit")
        unit = _text(ld, "LeadAmplitudeUnits")
        if unit != "MICROVOLTS":
            raise ValueError(f"MUSE XML: expected MICROVOLTS but found {unit}")
        offset = _num(ld, "LeadOffsetFirstSample")
        if offset != 0:
            raise ValueError(f"MUSE XML: nonzero LeadOffsetFirstSample {offset}")
        baseline = _num(ld, "FirstSampleBaseline")
        bytes_per_samp = _num(ld, "LeadSampleSize")
        if bytes_per_samp != 2:
            raise ValueError(
                f"MUSE XML: expected 2 bytes/sample but found {bytes_per_samp}"
            )

        lead_id = _text(ld, "LeadID")
        if lead_id not in _MEASURED_LEADS:
            continue  # III/aVR/… if ever present are reconstructed, not read

        # MATLAB-parity: base64 -> little-endian int16, +baseline, *gain/1000 (mV).
        # base64.b64decode discards the newlines/whitespace in <WaveFormData>.
        raw = base64.b64decode(_text(ld, "WaveFormData"))
        intsignal = np.frombuffer(raw, dtype="<i2").astype(np.float64)
        leads[lead_id] = (intsignal + baseline) * gain / 1000.0

    missing = [name for name in _MEASURED_LEADS if name not in leads]
    if missing:
        raise ValueError(f"MUSE XML: missing lead data for {', '.join(missing)}")

    return ECG12.from_leads(
        hz,
        "mV",
        leads["I"],
        leads["II"],
        leads["V1"],
        leads["V2"],
        leads["V3"],
        leads["V4"],
        leads["V5"],
        leads["V6"],
    )


def _opt_text(elem: ET.Element, tag: str) -> str:
    """Text of the first ``tag`` child, or ``MISSING`` if absent/empty.

    The demographics analogue of :func:`_text` — MATLAB wraps each field read in a
    ``try/catch`` that leaves the ``'N/A'`` default in place, so a missing element is
    normal, not an error.
    """
    child = elem.find(tag)
    if child is None or child.text is None or not child.text.strip():
        return MISSING
    return child.text.strip()


def _opt_from(elem: ET.Element | None, tag: str) -> str:
    """:func:`_opt_text` guarded on a possibly-absent parent block (→ ``MISSING``)."""
    return _opt_text(elem, tag) if elem is not None else MISSING


def load_demographics(filename: str | Path) -> EcgDemographics:
    """Read the patient metadata from a GE MUSE XML (``xml_demographics.m`` MUSE case).

    Pulls the ``<PatientDemographics>`` children (``PatientID`` / ``PatientFirstName`` /
    ``PatientLastName`` / ``DateofBirth`` / ``PatientAge`` / ``Gender`` / ``Race``) and
    the ``<TestDemographics>`` acquisition ``Date`` / ``Time``; ``Filename`` is always
    the file's basename (MATLAB sets it unconditionally). Any missing field — or a file
    with no ``<PatientDemographics>`` block, e.g. the de-identified examples — stays
    ``MISSING``. The registry (:func:`braveheart.io.registry.load_demographics`) finds
    this function by name, so MUSE demographics flow through the same format-agnostic
    entry point as every other loader capability.
    """
    root = ET.parse(filename).getroot()
    # Descendant search (= MATLAB getElementsByTagName), not just direct children.
    demo = root.find(".//PatientDemographics")
    test = root.find(".//TestDemographics")
    return EcgDemographics(
        filename=Path(filename).name,
        patient_id=_opt_from(demo, "PatientID"),
        firstname=_opt_from(demo, "PatientFirstName"),
        lastname=_opt_from(demo, "PatientLastName"),
        dob=_opt_from(demo, "DateofBirth"),
        age=_opt_from(demo, "PatientAge"),
        sex=_opt_from(demo, "Gender"),
        race=_opt_from(demo, "Race"),
        date=_opt_from(test, "AcquisitionDate"),
        time=_opt_from(test, "AcquisitionTime"),
    )
