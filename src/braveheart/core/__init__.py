"""Core value classes: ``Annoparams``, ``ECG12``, ``VCG``, ``Beats`` (Stage 5).

The OOP spine that wires the Stage 2-4 pure functions into the object graph the
batch pipeline (Stage 8) and GUI (Stage 9) drive. All classes use value
semantics: transforming methods return new instances. Fiducial indices are stored
0-based (matching the ``annotate`` layer); the MATLAB goldens are 1-based.
"""

from __future__ import annotations

from braveheart.core.annoparams import Annoparams
from braveheart.core.beats import Beats
from braveheart.core.ecg12 import ECG12
from braveheart.core.vcg import VCG

__all__ = ["VCG", "Annoparams", "Beats", "ECG12"]
