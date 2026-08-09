"""braveheart — Python port of the BraveHeart ECG/VCG analysis tool.

A headless library (+ CLI and a PySide6 GUI) for computing Global Electrical
Heterogeneity (GEH), lead morphology, and VCG-loop morphology from 12-lead ECGs,
with numerical parity to the MATLAB original (BIVectors/BRAVEHEART, GPL-3) proven
by golden regression tests.
"""

from __future__ import annotations

#: The port's own version (SemVer). This is what pip/PyPI resolve and sort on, and
#: it moves on *this project's* schedule — bump it for fork changes, independently
#: of upstream. See the "Versioning" section in README.md.
__version__ = "0.1.1.dev0"

#: The MATLAB BraveHeart release this port is at numerical parity with. This is
#: metadata, not part of ``__version__``: it moves only when a new upstream release
#: is merged and the golden suite re-greened. It is also the single source of truth
#: for the version stamped into result rows (``pipeline.annoresult.VERSION``).
__upstream_version__ = "1.8.2"


def version_banner() -> str:
    """Human-facing version line composing both axes.

    e.g. ``"0.1.0 (parity: MATLAB BraveHeart v1.8.2)"`` — used by the CLI
    ``--version`` output and the GUI title / About dialog.
    """
    return f"{__version__} (parity: MATLAB BraveHeart v{__upstream_version__})"


__all__ = ["__version__", "__upstream_version__", "version_banner"]
