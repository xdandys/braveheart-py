"""Per-format ECG file loaders (Stage 7).

Each loader module reads one file format into an :class:`~braveheart.core.ecg12.ECG12`
and exposes its own registry metadata (``FORMAT_ID``/``EXTENSIONS``/``DEFAULT_HZ``);
:mod:`braveheart.io.registry` assembles those into the dispatch table.
"""

from __future__ import annotations

from braveheart.io.loaders.bidmc import load_bidmc, load_ecg
from braveheart.io.loaders.braveheart_mat import load_braveheart_mat
from braveheart.io.loaders.edf import load_edf
from braveheart.io.loaders.generic_csv import load_generic_csv
from braveheart.io.loaders.musexml import load_musexml
from braveheart.io.loaders.physionet_csv import load_physionet_csv
from braveheart.io.loaders.unformatted import load_unformatted

__all__ = [
    "load_bidmc",
    "load_braveheart_mat",
    "load_ecg",
    "load_edf",
    "load_generic_csv",
    "load_musexml",
    "load_physionet_csv",
    "load_unformatted",
]
