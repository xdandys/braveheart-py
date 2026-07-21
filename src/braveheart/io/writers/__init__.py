"""Per-format ECG file writers (Stage H5 — Convert / Split).

The inverse of :mod:`braveheart.io.loaders`. Only the ``unformatted`` text format
is implemented, matching MATLAB ``ECG12.write(file, 'unformatted')`` — the sole
output format the MATLAB GUI's Convert-ECG and ECG-Splitter tools support.
"""

from __future__ import annotations

from braveheart.io.writers.unformatted import write_unformatted

__all__ = ["write_unformatted"]
