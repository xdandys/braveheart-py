"""Writers for the batch output files (``.csv`` or ``.xlsx``).

Three files. The extension selects the format -- ``.xlsx`` goes through ``openpyxl``
(the ``gui`` extra), everything else through the stdlib ``csv`` writer, mirroring
MATLAB ``writecell``/``writematrix`` dispatching on the file extension:

- ``processed_ecgs_<ts>`` -- the header row + one data row per ECG.
- ``check_ecg_list_<ts>`` -- flagged ECGs (``quality.counter() >= 1``): a
  17-column quality-flag table.
- ``errors_<ts>`` -- ``[filename, message]`` rows, **no header**
  (``writematrix``), for files that failed to load/process or a module NaN.

In CSV, numbers are rendered ``%.15g`` (``NaN``/``Inf`` spelled out) and empty cells
write blank -- matching MATLAB ``writecell`` semantics for the numeric-parity CSV. In
XLSX, numbers stay native cell values (``NaN``/``Inf`` spelled out as text).
"""

from __future__ import annotations

import csv
import math
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

import numpy.typing as npt

# check_ecg_list header: filename + 16 flag columns in Quality.vector() order.
CHECK_ECG_HEADER = [
    "filename", "qt_error", "qrs_error", "tpeakqt_error", "tmag_error",
    "HR_error", "num_beats_error", "num_removed_beats_error",
    "median_sig_corr_error", "baseline", "missing_lead", "hf_noise", "lf_noise",
    "probability", "nnet_se", "nnet_prob_flag", "nnet_nan",
]  # fmt: skip


def _fmt_cell(v: Any) -> Any:
    """Render one cell: floats -> ``%.15g`` (``NaN``/``Inf`` spelled out); else kept."""
    if isinstance(v, float):
        if math.isnan(v):
            return "NaN"
        if math.isinf(v):
            return "Inf" if v > 0 else "-Inf"
        return f"{v:.15g}"
    return v


def _write_rows(path: str | Path, rows: Iterable[Sequence[Any]]) -> None:
    with Path(path).open("w", newline="") as fh:
        writer = csv.writer(fh)
        for row in rows:
            writer.writerow([_fmt_cell(c) for c in row])


def _write_matrix(path: str | Path, rows: Iterable[Sequence[Any]]) -> None:
    """Write a full sheet, picking the format from the path suffix (``.xlsx`` ->
    openpyxl, else stdlib csv) -- MATLAB ``writecell`` dispatches the same way."""
    if Path(path).suffix.lower() == ".xlsx":
        _write_rows_xlsx(path, rows)
    else:
        _write_rows(path, rows)


def write_processed(
    path: str | Path, header: Sequence[str], rows: Sequence[Sequence[Any]]
) -> None:
    """Write ``processed_ecgs`` -- header stacked above the data rows."""
    _write_matrix(path, [list(header), *[list(r) for r in rows]])


def append_processed(
    path: str | Path, header: Sequence[str], rows: Sequence[Sequence[Any]]
) -> None:
    """Append data ``rows`` to an existing processed CSV (or create it with header).

    The GUI's "Export Data" button: a new file gets ``header`` then the rows; an
    existing file gets the rows appended **without** a second header row. MATLAB does
    a read-rewrite (``writecell`` can't append); the stdlib ``csv`` writer appends
    directly for an identical result.
    """
    if not Path(path).exists():
        write_processed(path, header, rows)
        return
    with Path(path).open("a", newline="") as fh:
        writer = csv.writer(fh)
        for row in rows:
            writer.writerow([_fmt_cell(c) for c in row])


def _load_openpyxl() -> Any:
    """Import ``openpyxl`` lazily; it ships only in the ``gui`` optional extra."""
    try:
        import openpyxl
    except ModuleNotFoundError as exc:  # pragma: no cover - env-dependent
        raise RuntimeError(
            "xlsx export needs 'openpyxl' (install the 'gui' extra: "
            "pip install braveheart[gui])"
        ) from exc
    return openpyxl


def _xlsx_cell(v: Any) -> Any:
    """Render one cell for xlsx: keep numbers native; NaN/Inf spelled out as text."""
    if isinstance(v, float):
        if math.isnan(v):
            return "NaN"
        if math.isinf(v):
            return "Inf" if v > 0 else "-Inf"
    return v


def _write_rows_xlsx(path: str | Path, rows: Iterable[Sequence[Any]]) -> None:
    """xlsx twin of :func:`_write_rows`: a fresh workbook, one row per sequence."""
    openpyxl = _load_openpyxl()
    wb = openpyxl.Workbook()
    ws = wb.active
    for row in rows:
        ws.append([_xlsx_cell(c) for c in row])
    wb.save(Path(path))


def append_processed_xlsx(
    path: str | Path, header: Sequence[str], rows: Sequence[Sequence[Any]]
) -> None:
    """Append data ``rows`` to an existing processed ``.xlsx`` (or create with header).

    The xlsx twin of :func:`append_processed` (GUI Export Data, ``.xlsx`` format).
    Numbers are written as native cell values (natural spreadsheet form); there is no
    CLI byte-oracle for xlsx, so column *content* is what the structural test checks.
    """
    openpyxl = _load_openpyxl()
    p = Path(path)
    if p.exists():
        wb = openpyxl.load_workbook(p)
        ws = wb.active
    else:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append([str(h) for h in header])
    for row in rows:
        ws.append([_xlsx_cell(c) for c in row])
    wb.save(p)


def write_check_ecg_list(
    path: str | Path, flagged: Sequence[tuple[str, npt.NDArray[Any]]]
) -> None:
    """Write ``check_ecg_list`` -- one row per flagged ECG (filename + 16 flags)."""
    rows: list[list[Any]] = [list(CHECK_ECG_HEADER)]
    for name, vector in flagged:
        rows.append([name, *[float(x) for x in vector]])
    _write_matrix(path, rows)


def write_errors(path: str | Path, errors: Sequence[tuple[str, str]]) -> None:
    """Write ``errors`` -- ``[filename, message]`` rows, no header (``writematrix``)."""
    _write_matrix(path, [[name, msg] for name, msg in errors])
