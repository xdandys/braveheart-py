"""braveheart — Python port of the BraveHeart ECG/VCG analysis tool.

A headless library (+ CLI and, later, a PySide6 GUI) for computing Global
Electrical Heterogeneity (GEH), lead morphology, and VCG-loop morphology from
12-lead ECGs, with numerical parity to the MATLAB original (BIVectors/BRAVEHEART,
GPL-3) proven by golden regression tests.

See ``PLAN.md`` at the repo root for the staged roadmap.
"""

from __future__ import annotations

__version__ = "0.1.0"

__all__ = ["__version__"]
