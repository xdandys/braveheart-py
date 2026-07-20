"""Error-log writer for the Utilities "Error Logging" toggle.

Port of the ``diary``-based logging MATLAB sets up when the Error Logging checkbox
is on (``braveheart_gui.m:3282-3315``). MATLAB tees the whole console to a
timestamped file after writing a header (ECG filename, date/time, OS, and a full
``Annoparams`` dump). The port keeps the *artifact* — the same header + parameter
dump plus the Python traceback — but writes it only when a load or Calculate
actually raises (there is no console to tee in a GUI), which is the case that log
was ever useful for.

Pure view/IO helper (no computation; see ``PORTING-GUI.md`` §3).
"""

from __future__ import annotations

import dataclasses
import platform
import traceback
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from braveheart.core import Annoparams


def write_error_log(
    directory: Path, ecg_filename: str, aps: Annoparams, exc: BaseException
) -> Path:
    """Write ``braveheart_error_log_<MM-DD-YYYY>_<HHMMSS>.txt`` into ``directory``.

    Returns the path written. Mirrors the MATLAB header order (FILE / DATE-TIME /
    OPERATING SYSTEM / AnnoParams) and appends the formatted traceback of ``exc``.
    """
    now = datetime.now()
    stamp = now.strftime("%m-%d-%Y_%H%M%S")
    path = directory / f"braveheart_error_log_{stamp}.txt"

    lines = [
        f"FILE: {ecg_filename} ",
        f"DATE/TIME: {now.strftime('%m-%d-%Y')}_{now.strftime('%H:%M:%S')} ",
        f"OPERATING SYSTEM: {platform.platform()} ",
        "",
        "AnnoParams: ",
    ]
    for f in dataclasses.fields(aps):
        lines.append(f"{f.name}  {getattr(aps, f.name)} ")
    lines.append("")
    lines.append("")
    lines.append("".join(traceback.format_exception(exc)))

    path.write_text("\n".join(lines), encoding="utf-8")
    return path


__all__ = ["write_error_log"]
