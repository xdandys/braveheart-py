"""EDF loader (``original/load_edf.m``) via :mod:`pyedflib`.

Reads a European Data Format ECG. Signal labels are normalized to canonical lead
names, a trailing flat-line artifact (common in PhysioNet EDF exports) is trimmed,
and physical units (mV/uV) are converted to mV. The limb leads III/aVR/aVF/aVL are
read if present, else derived from I and II.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import numpy.typing as npt
import pyedflib

from braveheart.core.ecg12 import ECG12

# -- format registry metadata (assembled into a FormatSpec by io.registry) ---
FORMAT_ID = "edf"
EXTENSIONS = (".edf",)
DEFAULT_HZ = 500

# MATLAB-parity: longest-first so "ecg iii" matches 'iii' before 'ii'/'i'
# (load_edf.m:31). Order is load-bearing.
_TRUE_LABELS = (
    "iii", "ii", "i", "avr", "avl", "avf",
    "v1", "v2", "v3", "v4", "v5", "v6",
)  # fmt: skip

_ARTIFACT_MIN_MS = 50.0


def _normalize_label(label: str) -> str:
    """Clean an EDF signal label to a canonical lead name (load_edf.m:37-49)."""
    lab = label.lower()
    if len(lab) > 3:
        for true in _TRUE_LABELS:
            if true in lab:
                return true
    return lab


def _flat_tail_count(sig: npt.NDArray[np.float64]) -> int:
    """Number of trailing samples equal to the last sample (load_edf.m:93-120)."""
    end = sig[-1]
    count = 1
    for k in range(sig.size - 2, -1, -1):
        if sig[k] == end:
            count += 1
        else:
            break
    return count


def load_edf(filename: str | Path) -> ECG12:
    """Load an EDF ECG into an :class:`ECG12` (units mV)."""
    reader = pyedflib.EdfReader(str(filename))
    try:
        num_leads = reader.signals_in_file
        if num_leads < 8:
            raise ValueError("EDF: not enough leads in file (need >= 8)")

        freqs = {reader.getSampleFrequency(j) for j in range(num_leads)}
        if len(freqs) != 1:
            raise ValueError("EDF: leads do not share one sampling frequency")
        hz = float(freqs.pop())
        seg_time_ms = float(reader.datarecord_duration) * 1000.0

        leads: dict[str, npt.NDArray[np.float64]] = {}
        dims: list[str] = []
        for j in range(num_leads):
            label = _normalize_label(reader.getSignalLabels()[j])
            leads[label] = np.asarray(reader.readSignal(j), dtype=float)
            dims.append(reader.getPhysicalDimension(j).strip())
    finally:
        reader.close()

    # Trim a shared trailing flat-line artifact if it is >= 50 ms and <= one record.
    counts = [_flat_tail_count(sig) for sig in leads.values()]
    n = next(iter(leads.values())).size
    artifact_length = max(counts) - 1  # MATLAB: n - min(Eind)
    dur_ms = artifact_length * 1000.0 / hz
    if artifact_length > 0 and _ARTIFACT_MIN_MS <= dur_ms <= seg_time_ms:
        keep = n - (artifact_length + 1)
        leads = {name: sig[:keep] for name, sig in leads.items()}

    # Units/gain: assert one unit across all leads; mV -> 1, uV -> 1/1000.
    unit_set = set(dims)
    if len(unit_set) != 1:
        raise ValueError(f"EDF: inconsistent lead units {sorted(unit_set)}")
    (unit,) = unit_set
    if unit == "mV":
        gain = 1.0
    elif unit == "uV":
        gain = 1.0 / 1000.0
    else:
        raise ValueError(f"EDF: unknown units {unit!r}")

    missing = [
        name
        for name in ("i", "ii", "v1", "v2", "v3", "v4", "v5", "v6")
        if name not in leads
    ]
    if missing:
        raise ValueError(f"EDF: missing lead(s) {', '.join(missing)}")

    i = leads["i"] * gain
    ii = leads["ii"] * gain
    v = [leads[f"v{k}"] * gain for k in range(1, 7)]

    iii = leads["iii"] * gain if "iii" in leads else -i + ii
    avr = leads["avr"] * gain if "avr" in leads else -0.5 * i - 0.5 * ii
    avf = leads["avf"] * gain if "avf" in leads else ii - 0.5 * i
    avl = leads["avl"] * gain if "avl" in leads else i - 0.5 * ii

    return ECG12.from_all(hz, "mV", i, ii, iii, avr, avf, avl, *v)
