"""BRAVEHEART native ``.mat`` loader (``original/load_braveheart_mat.m``).

Reads the 12 raw leads (already in mV) plus ``hz`` from the nested struct
``data.ecg_raw`` of a BRAVEHEART-formatted MATLAB file.
"""

from __future__ import annotations

from pathlib import Path

from scipy.io import loadmat

from braveheart.core.ecg12 import ECG12

# -- format registry metadata (assembled into a FormatSpec by io.registry) ---
FORMAT_ID = "braveheart_mat"
EXTENSIONS = (".mat",)
DEFAULT_HZ = 500


def load_braveheart_mat(filename: str | Path) -> ECG12:
    """Load a BRAVEHEART ``.mat`` file into an :class:`ECG12` (units mV)."""
    mat = loadmat(filename, squeeze_me=True, struct_as_record=False)
    if "data" not in mat:
        raise ValueError("braveheart_mat: missing top-level 'data' variable")
    raw = mat["data"].ecg_raw
    return ECG12.from_all(
        float(raw.hz),
        "mV",
        raw.I,
        raw.II,
        raw.III,
        raw.avR,
        raw.avF,
        raw.avL,
        raw.V1,
        raw.V2,
        raw.V3,
        raw.V4,
        raw.V5,
        raw.V6,
    )
