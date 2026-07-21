"""Core value classes: ``Annoparams``, ``ECG12``, ``VCG``, ``Beats``.

The OOP spine that wires the pure functions into the object graph the batch
pipeline and GUI drive. All classes use value semantics: transforming methods
return new instances. Fiducial indices are stored 0-based (matching the
``annotate`` layer); the MATLAB goldens are 1-based.
"""

from __future__ import annotations

from braveheart.core.annoparams import Annoparams
from braveheart.core.beats import Beats
from braveheart.core.ecg12 import ECG12
from braveheart.core.vcg import VCG

__all__ = ["VCG", "Annoparams", "Beats", "ECG12"]
