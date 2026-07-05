"""Shared cell formatters for CSV export (MATLAB ``cells()`` string rendering).

The MATLAB metric/core classes each expose a ``cells()`` method that serializes a
row for ``writecell``. Scalar-only classes (``VCG_Calc``, ``Annoparams``) emit the
raw numbers, but the classes with *vector-valued* fields render each field into a
single cell as a space-joined string:

- ``Beats``/``Beat_Stats``/``VCG_Morphology`` (numeric fields) use
  ``mat2str(x')`` with the surrounding ``[]`` stripped.
- ``Lead_Morphology`` renders its 7 ``*_individual`` per-beat vectors with
  ``num2str``.

# MATLAB-parity: we reproduce the *structure* exactly (which fields are joined,
# column order, empty-cell semantics) but render numbers with ``%.15g`` single-space
# rather than emulating ``num2str``'s multi-space / 5-significant-figure column
# alignment. This is a deliberate, documented cosmetic deviation (confirmed with the
# user): the CSV carries the same numbers in the same columns; only the whitespace /
# precision of the handful of vector columns differs, and consumers tokenize on
# whitespace. Golden tests compare these cells by parsing the numbers back.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt


def _fmt_num(v: float) -> str:
    """One number, MATLAB ``mat2str`` style (``%.15g``; ``NaN``/``Inf`` spelled out)."""
    if np.isnan(v):
        return "NaN"
    if np.isinf(v):
        return "Inf" if v > 0 else "-Inf"
    return f"{v:.15g}"


def format_cell_numeric(x: object) -> str:
    """Render a scalar or vector field as MATLAB ``mat2str(x')``-stripped / ``num2str``.

    Scalars → a bare number (``"94"``); vectors → single-space-joined
    (``"936 936 938"``); ``None``/empty → ``""`` (the MATLAB empty cell).
    """
    if x is None:
        return ""
    arr: npt.NDArray[np.float64] = np.atleast_1d(np.asarray(x, dtype=float)).ravel()
    if arr.size == 0:
        return ""
    return " ".join(_fmt_num(v) for v in arr)
