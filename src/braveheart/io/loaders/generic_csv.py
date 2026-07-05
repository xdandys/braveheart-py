"""Generic CSV loader (``original/load_generic_csv.m`` + ``read_generic_csv_params.m``).

A configurable plain-numeric CSV: the formatting (sampling frequency, units-per-mV,
row/column orientation, header offsets, lead order) is read from the vendored
``generic_csv_params.csv`` rather than the file itself. The sampling frequency comes
from the params file, **not** the CSV.
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from braveheart import data
from braveheart.core.ecg12 import ECG12
from braveheart.io.limb_reconstruct import reconstruct_limb_leads

# -- format registry metadata (assembled into a FormatSpec by io.registry) ---
FORMAT_ID = "generic_csv"
EXTENSIONS = (".csv",)
DEFAULT_HZ = 500

_PARAMS_CSV = "generic_csv_params.csv"
_LIMB = ("I", "II", "III", "AVR", "AVL", "AVF")
_PRECORDIAL = ("V1", "V2", "V3", "V4", "V5", "V6")


class GenericCsvParams:
    """Parsed ``generic_csv_params.csv`` (``read_generic_csv_params.m``)."""

    def __init__(
        self,
        freq: float,
        unitspermv: float,
        orientation: str,
        row_start: int,
        col_start: int,
        lead_order: str,
    ) -> None:
        self.freq = freq
        self.unitspermv = unitspermv
        self.orientation = orientation
        self.row_start = row_start
        self.col_start = col_start
        self.lead_order = lead_order


def read_generic_csv_params() -> GenericCsvParams:
    """Read the vendored ``generic_csv_params.csv`` into a :class:`GenericCsvParams`.

    A key→value lookup (row order irrelevant), mirroring the MATLAB ``ismember``
    row search. Resolved through :func:`braveheart.data.preset_path` so it works
    from an installed wheel.
    """
    path = data.preset_path(_PARAMS_CSV)
    kv: dict[str, str] = {}
    with path.open("r", encoding="utf-8") as fh:
        for row in csv.reader(fh):
            if len(row) >= 2 and row[0].strip():
                kv[row[0].strip()] = row[1].strip()

    return GenericCsvParams(
        freq=float(kv["freq"]),
        unitspermv=float(kv["unitspermv"]),
        orientation=kv["orientation"].lower(),
        row_start=int(kv["row_start"]),
        col_start=int(kv["col_start"]),
        lead_order=kv["lead_order"],
    )


def load_generic_csv(filename: str | Path) -> ECG12:
    """Load a generic CSV ECG into an :class:`ECG12` (units mV)."""
    p = read_generic_csv_params()

    # MATLAB readmatrix('range',[row_start,col_start]) == skip the first row_start-1
    # rows and col_start-1 columns (defaults 1,1 == no skip).
    m = np.genfromtxt(filename, delimiter=",", skip_header=p.row_start - 1)
    m = np.atleast_2d(m)
    m = m[:, p.col_start - 1 :]

    if p.orientation == "cols":
        pass  # leads are columns
    elif p.orientation == "rows":
        m = m.T
    else:
        raise ValueError(
            f"generic CSV orientation must be 'rows' or 'cols', got {p.orientation!r}"
        )

    m = m / p.unitspermv  # to mV (load_generic_csv.m:43 divides)

    # The i-th column is the i-th named lead (uppercased, whitespace-split).
    names = p.lead_order.upper().split()
    leadmap: dict[str, np.ndarray] = {
        name: m[:, i] for i, name in enumerate(names) if i < m.shape[1]
    }

    # Reconstruct any missing limb leads (generic_csv only reconstructs on a gap).
    if any(name not in leadmap for name in _LIMB):
        recon = reconstruct_limb_leads(
            leadmap.get("I"),
            leadmap.get("II"),
            leadmap.get("III"),
            leadmap.get("AVR"),
            leadmap.get("AVL"),
            leadmap.get("AVF"),
        )
        i, ii, iii, avr, avl, avf = recon
    else:
        i, ii, iii = leadmap["I"], leadmap["II"], leadmap["III"]
        avr, avl, avf = leadmap["AVR"], leadmap["AVL"], leadmap["AVF"]

    missing_v = [v for v in _PRECORDIAL if v not in leadmap]
    if missing_v:
        raise ValueError(
            f"generic CSV missing precordial lead(s): {', '.join(missing_v)}"
        )

    return ECG12.from_all(
        p.freq,
        "mV",
        i,
        ii,
        iii,
        avr,  # avR
        avf,  # avF (ECG12 order is avR, avF, avL)
        avl,  # avL
        leadmap["V1"],
        leadmap["V2"],
        leadmap["V3"],
        leadmap["V4"],
        leadmap["V5"],
        leadmap["V6"],
    )
