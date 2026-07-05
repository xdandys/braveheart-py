"""PhysioNet CSV loader (``original/load_physionet_csv.m``).

PhysioNet's CSV export: row 1 = quoted column names (a time column + lead columns),
row 2 = units, data from row 3. Lead names/units carry stray quotes and whitespace
that are stripped and lowercased. The sampling frequency is *inferred* from the last
timestamp; the limb leads III/aVR/aVF/aVL are read if present, else derived.

Parsed with the stdlib :mod:`csv` module (no pandas).
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np
import numpy.typing as npt

from braveheart.core.ecg12 import ECG12
from braveheart.math.rounding import matlab_round


def _norm_name(s: str) -> str:
    """Column-name cleanup (load_physionet_csv.m:39-41): drop quotes/space, lower."""
    return s.replace("'", "").replace(" ", "").replace("\t", "").lower()


def _strip_quotes(s: str) -> str:
    """Units cleanup (load_physionet_csv.m:34): drop single quotes."""
    return s.replace("'", "").strip()


def _seconds_of_minute(timestamp: str) -> float:
    """MATLAB ``second(datetime)`` — the seconds-of-minute field (ignores minutes).

    Both PhysioNet time formats (``m:ss.SSSS`` and ``HH:mm:ss.SSSS dd/MM/y``) put
    the seconds after the last colon of the time-of-day part.
    """
    cleaned = timestamp.replace("'", "").replace("[", "").replace("]", "")
    time_of_day = cleaned.split()[0]  # drop any trailing date
    return float(time_of_day.split(":")[-1])


# -- format registry metadata (assembled into a FormatSpec by io.registry) ---
FORMAT_ID = "physionet_csv"
EXTENSIONS = (".csv",)
DEFAULT_HZ = 500


def load_physionet_csv(filename: str | Path) -> ECG12:
    """Load a PhysioNet CSV ECG into an :class:`ECG12` (units mV)."""
    with Path(filename).open("r", newline="") as fh:
        rows = list(csv.reader(fh))
    if len(rows) < 3:
        raise ValueError("physionet CSV: expected header, units, and data rows")

    names = [_norm_name(n) for n in rows[0]]
    units = [_strip_quotes(u) for u in rows[1]]
    data_rows = rows[2:]

    index = {name: j for j, name in enumerate(names)}

    def column(name: str) -> npt.NDArray[np.float64]:
        j = index[name]
        return np.array([float(r[j]) for r in data_rows], dtype=float)

    # Frequency: (n_samples - 1) / seconds-of-minute of the last timestamp
    # (load_physionet_csv.m:46-59). MATLAB-parity: this uses only the seconds
    # field, so it is wrong for records that cross a minute boundary.
    time_strings = [r[0] for r in data_rows]
    n = len(time_strings)
    hz = float(matlab_round((n - 1) / _seconds_of_minute(time_strings[-1])))

    # Units/gain: assert one unit across i, ii, v1..v6; mV -> 1, uV -> 1/1000.
    gain_leads = ("i", "ii", "v1", "v2", "v3", "v4", "v5", "v6")
    gain_units = {units[index[name]] for name in gain_leads}
    if len(gain_units) != 1:
        raise ValueError(f"physionet CSV: inconsistent lead units {sorted(gain_units)}")
    (unit,) = gain_units
    if unit == "mV":
        gain = 1.0
    elif unit == "uV":
        gain = 1.0 / 1000.0
    else:
        raise ValueError(f"physionet CSV: unknown units {unit!r}")

    i = column("i") * gain
    ii = column("ii") * gain
    v1, v2, v3 = column("v1") * gain, column("v2") * gain, column("v3") * gain
    v4, v5, v6 = column("v4") * gain, column("v5") * gain, column("v6") * gain

    # Limb leads from file if present, else standard reconstruction.
    iii = column("iii") * gain if "iii" in index else -i + ii
    avr = column("avr") * gain if "avr" in index else -0.5 * i - 0.5 * ii
    avf = column("avf") * gain if "avf" in index else ii - 0.5 * i
    avl = column("avl") * gain if "avl" in index else i - 0.5 * ii

    return ECG12.from_all(hz, "mV", i, ii, iii, avr, avf, avl, v1, v2, v3, v4, v5, v6)
