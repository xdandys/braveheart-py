"""Per-format ECG file writers (Convert / Split).

The inverse of :mod:`braveheart.io.loaders`. Only the ``unformatted`` text format
is implemented, matching MATLAB ``ECG12.write(file, 'unformatted')`` — the sole
output format the GUI's Convert-ECG and ECG-Splitter tools support.
"""

from __future__ import annotations

from braveheart.io.writers.unformatted import write_unformatted

__all__ = ["write_unformatted"]
