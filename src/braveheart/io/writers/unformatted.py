"""Unformatted text writer (``original/ECG12.m:273-279``).

The exact inverse of :func:`braveheart.io.loaders.unformatted.load_unformatted`:
twelve whitespace-delimited columns in canonical lead order (I, II, III, aVR, aVF,
aVL, V1-V6), the **first row being the sampling frequency repeated in all twelve
columns**, then the leads at gain 1, each value formatted ``%.15g``.

MATLAB's ``ECG12.write`` does not account for gain differences between input and
output formats (``ECG12.m:262``); ``unitspermv = 1``, so the values are written
verbatim — matching the loader, which reads them back as-is (units mV).
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from braveheart.core.ecg12 import LEAD_ORDER

if TYPE_CHECKING:
    from braveheart.core.ecg12 import ECG12

# %.15g matches MATLAB's fprintf format string (ECG12.m:275). It keeps 15 significant
# digits, so a float64 round-trips to within ~1 ULB (~2e-16) — MATLAB behaves
# identically. Not %.17g: matching the MATLAB byte format is the parity goal.
# MATLAB-parity
_FMT = "%.15g"


def write_unformatted(ecg: ECG12, path: str | Path) -> Path:
    """Write ``ecg`` to ``path`` as an unformatted text ECG; return the path.

    Reproduces the ``'unformatted'`` branch of MATLAB ``ECG12.write``: a header row
    of the sample rate (``ecg.hz`` in every column) followed by the twelve leads in
    :data:`~braveheart.core.ecg12.LEAD_ORDER`, gain 1, ``%.15g`` per value.
    """
    path = Path(path)
    leads = [np.asarray(getattr(ecg, name), dtype=float).ravel() for name in LEAD_ORDER]
    freq_row = np.full(len(LEAD_ORDER), float(ecg.hz))
    # Prepend the frequency row (load_unformatted strips it back off on read).
    matrix = np.vstack([freq_row, np.column_stack(leads)])
    np.savetxt(path, matrix, fmt=_FMT, delimiter=" ")
    return path


__all__ = ["write_unformatted"]
