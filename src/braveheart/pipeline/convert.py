"""Directory ECG-format conversion (``original/batch_convert.m``).

Ports the compute/IO half of ``batch_convert.m``: load every ECG of one format in a
folder and write it back out as unformatted ``.txt`` (the only output format the
MATLAB Convert-ECG tool supports). The MATLAB GUI ``uigetdir``/waitbar machinery is
replaced by a clean function; the GUI raises the folder picker and drives progress.

Per-file resilience mirrors MATLAB's try/catch (``batch_convert.m:73-83``): a file
that fails to load or write is counted as an error and skipped, never aborting the
run.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from braveheart.core import ECG12
from braveheart.io import write_unformatted
from braveheart.pipeline.batch import _scan_folder

if TYPE_CHECKING:
    from collections.abc import Callable

_OUTPUT_EXT = ".txt"


def convert_folder(
    folder: str | Path,
    *,
    format: str,
    progress: Callable[[int, int, str], None] | None = None,
) -> tuple[int, int]:
    """Convert every ``format`` ECG in ``folder`` to unformatted ``.txt``.

    Returns ``(num_converted, num_errors)`` (= MATLAB ``[num_files-err, err]`` split).
    Each output is written next to its source as ``<stem>.txt``. ``progress`` (if
    given) is called ``(done, total, name)`` after each file, for a GUI progress
    readout. A file whose load or write raises is counted in ``num_errors`` and
    skipped (MATLAB parity).
    """
    folder = Path(folder)
    files = _scan_folder(folder, format)
    total = len(files)
    converted = 0
    errors = 0
    for i, path in enumerate(files):
        try:
            ecg = ECG12.from_file(path, format)
            write_unformatted(ecg, path.with_suffix(_OUTPUT_EXT))
            converted += 1
        except Exception:  # noqa: BLE001 - MATLAB try/catch: any error -> error count
            errors += 1
        if progress is not None:
            progress(i + 1, total, path.name)
    return converted, errors


__all__ = ["convert_folder"]
