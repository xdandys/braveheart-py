"""IO loaders (first pass) + format registry (Stage 7).

Public API: :func:`load` (dispatch a file to its loader by format id / extension),
the :class:`FormatSpec` registry entries in :data:`REGISTRY`, and the individual
per-format loader functions.
"""

from __future__ import annotations

from braveheart.io.loaders import load_braveheart_mat, load_musexml, load_unformatted
from braveheart.io.registry import REGISTRY, FormatSpec, load

__all__ = [
    "REGISTRY",
    "FormatSpec",
    "load",
    "load_braveheart_mat",
    "load_musexml",
    "load_unformatted",
]
