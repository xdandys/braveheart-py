"""BIDMC / rdsamp text loader (``original/load_ecg.m``).

Whitespace-delimited numeric text. Two column layouts, selected by ``source``:

- ``'bidmc_format'`` — a leading sample-index column, then the 12 leads in order
  ``I, II, III, aVR, aVF, aVL, V1..V6``. Standard BIDMC files are 500 Hz, 200
  units/mV.
- ``'rdsamp_format'`` — WFDB ``rdsamp`` output: a leading time column, then 16
  columns ``I, II, III, aVR, aVL, aVF, V1..V6, VM, X, Y, Z`` (note the aVR,aVL,aVF
  order). The precomputed VM/X/Y/Z are **not** retained — ``ECG12`` stores only the
  12 leads and the pipeline recomputes the VCG.

The registered format is ``bidmc_txt`` (via :func:`load_bidmc`); ``rdsamp_format`` is
reachable only by calling :func:`load_ecg` directly (no catalog id — WFDB has its own
deferred loader). Leads are **divided** by ``unitspermv``.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from braveheart.core.ecg12 import ECG12

# -- format registry metadata (assembled into a FormatSpec by io.registry) ---
FORMAT_ID = "bidmc_txt"
EXTENSIONS = (".txt",)
DEFAULT_HZ = 500
_BIDMC_UNITSPERMV = 200.0


def load_ecg(
    filename: str | Path,
    source: str = "bidmc_format",
    unitspermv: float = _BIDMC_UNITSPERMV,
    hz: float = float(DEFAULT_HZ),
) -> ECG12:
    """Load a BIDMC/rdsamp text ECG into an :class:`ECG12` (units mV)."""
    data = np.loadtxt(filename, dtype=float, ndmin=2)

    if source == "bidmc_format":
        need = 13  # index column + 12 leads
        if data.shape[1] < need:
            raise ValueError(
                f"bidmc_format: expected >= {need} columns, found {data.shape[1]}"
            )
        # Skip col 0 (sample index); cols 1..12 are the leads in ECG12 order.
        cols = data[:, 1:13] / unitspermv
        i, ii, iii = cols[:, 0], cols[:, 1], cols[:, 2]
        avr, avf, avl = cols[:, 3], cols[:, 4], cols[:, 5]
        v = cols[:, 6:12]
    elif source == "rdsamp_format":
        need = 17  # time column + 16 columns
        if data.shape[1] < need:
            raise ValueError(
                f"rdsamp_format: expected >= {need} columns, found {data.shape[1]}"
            )
        # Skip col 0 (time); cols 1..12 are the leads, but limb order is aVR,aVL,aVF.
        cols = data[:, 1:13] / unitspermv
        i, ii, iii = cols[:, 0], cols[:, 1], cols[:, 2]
        avr, avl, avf = cols[:, 3], cols[:, 4], cols[:, 5]  # MATLAB-parity: L before F
        v = cols[:, 6:12]
        # cols 13..16 (VM, X, Y, Z) intentionally dropped — see module docstring.
    else:
        raise ValueError(f"load_ecg: unknown source format {source!r}")

    return ECG12.from_all(
        hz,
        "mV",
        i,
        ii,
        iii,
        avr,
        avf,
        avl,
        v[:, 0],
        v[:, 1],
        v[:, 2],
        v[:, 3],
        v[:, 4],
        v[:, 5],
    )


def load_bidmc(filename: str | Path) -> ECG12:
    """Load a standard BIDMC ``.txt`` ECG (500 Hz, 200 units/mV).

    MATLAB-parity: ``ECG12.m`` labels this format ``bidmc_txt`` but passes that
    string to ``load_ecg`` as its ``source``; ``load_ecg`` actually switches on
    ``'bidmc_format'``. This wrapper resolves that mismatch by supplying the
    correct source explicitly.
    """
    return load_ecg(filename, "bidmc_format", _BIDMC_UNITSPERMV, float(DEFAULT_HZ))
