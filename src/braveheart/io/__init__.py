"""IO loaders (first pass) + format registry (Stage 7).

Public API: :func:`load` (dispatch a file to its loader by format id / extension),
the :class:`FormatSpec` registry entries in :data:`REGISTRY`, and the individual
per-format loader functions.
"""

from __future__ import annotations

from braveheart.io.demographics import MISSING, EcgDemographics
from braveheart.io.loaders import (
    load_bidmc,
    load_braveheart_mat,
    load_ecg,
    load_edf,
    load_generic_csv,
    load_musexml,
    load_physionet_csv,
    load_unformatted,
)
from braveheart.io.registry import REGISTRY, FormatSpec, load, load_demographics
from braveheart.io.writers import write_unformatted

__all__ = [
    "MISSING",
    "REGISTRY",
    "EcgDemographics",
    "FormatSpec",
    "load",
    "load_bidmc",
    "load_braveheart_mat",
    "load_demographics",
    "load_ecg",
    "load_edf",
    "load_generic_csv",
    "load_musexml",
    "load_physionet_csv",
    "load_unformatted",
    "write_unformatted",
]
