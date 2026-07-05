"""Unformatted text loader (``original/load_unformatted.m``).

Whitespace-delimited columns, one column per lead in canonical order
(I, II, III, aVR, aVF, aVL, V1–V6). The **first sample of every column is the
sampling frequency** (not signal); all twelve must agree, and that row is
stripped before returning. Values are taken as-is (units mV, ``unitspermv = 1``).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from braveheart.core.ecg12 import ECG12

# -- format registry metadata (assembled into a FormatSpec by io.registry) ---
FORMAT_ID = "unformatted"
EXTENSIONS = (".txt",)
DEFAULT_HZ = 500

# Column order in the file == ECG12 canonical order (load_unformatted.m:35-38).
_N_LEADS = 12


def load_unformatted(filename: str | Path) -> ECG12:
    """Load an unformatted text ECG into an :class:`ECG12` (units mV)."""
    data = np.loadtxt(filename, dtype=float, ndmin=2)
    if data.shape[1] < _N_LEADS:
        raise ValueError(
            f"unformatted: expected at least {_N_LEADS} columns, found {data.shape[1]}"
        )
    data = data[:, :_N_LEADS]

    # First sample of each lead is the sampling frequency (load_unformatted.m:42-48).
    freq_row = data[0, :]
    if freq_row.min() != freq_row.max():
        raise ValueError("load_unformatted: frequency error")
    freq = float(freq_row[0])

    leads = data[1:, :]  # strip the frequency row (load_unformatted.m:51-64)
    return ECG12.from_all(
        freq,
        "mV",
        leads[:, 0],
        leads[:, 1],
        leads[:, 2],
        leads[:, 3],
        leads[:, 4],
        leads[:, 5],
        leads[:, 6],
        leads[:, 7],
        leads[:, 8],
        leads[:, 9],
        leads[:, 10],
        leads[:, 11],
    )
