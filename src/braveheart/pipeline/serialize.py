"""CSV writers for the batch output files (``braveheart_batch.m`` output half).

Three files, all stdlib ``csv`` (the Stage-7 "no pandas" decision; ``.xlsx`` is
deferred -- :func:`~braveheart.pipeline.batch.run_batch` rejects it):

- ``processed_ecgs_<ts>.csv`` -- the header row + one data row per ECG.
- ``check_ecg_list_<ts>.csv`` -- flagged ECGs (``quality.counter() >= 1``): a
  17-column quality-flag table.
- ``errors_<ts>.csv`` -- ``[filename, message]`` rows, **no header**
  (``writematrix``), for files that failed to load/process or a module NaN.

Numbers are rendered ``%.15g`` (``NaN``/``Inf`` spelled out); empty cells write as
blank -- matching MATLAB ``writecell`` semantics for the numeric-parity CSV.
"""

from __future__ import annotations

import csv
import math
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

import numpy.typing as npt

# check_ecg_list header (``braveheart_batch.m:500-503``): filename + 16 flag columns
# in Quality.vector() order.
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


def write_processed(
    path: str | Path, header: Sequence[str], rows: Sequence[Sequence[Any]]
) -> None:
    """Write ``processed_ecgs`` -- header stacked above the data rows."""
    _write_rows(path, [list(header), *[list(r) for r in rows]])


def append_processed(
    path: str | Path, header: Sequence[str], rows: Sequence[Sequence[Any]]
) -> None:
    """Append data ``rows`` to an existing processed CSV (or create it with header).

    The GUI's "Export Data" button (= ``export_button_Callback``): a new file gets
    ``header`` then the rows; an existing file gets the rows appended **without** a
    second header row. MATLAB does a read-rewrite (``writecell`` can't append); the
    stdlib ``csv`` writer appends directly for an identical result.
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
    _write_rows(path, rows)


def write_errors(path: str | Path, errors: Sequence[tuple[str, str]]) -> None:
    """Write ``errors`` -- ``[filename, message]`` rows, no header (``writematrix``)."""
    _write_rows(path, [[name, msg] for name, msg in errors])
