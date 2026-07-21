"""Secondary windows.

Standalone Qt windows that are *not* themed matplotlib canvases — data tables and
diagnostic popups: the Lead Morphology values table, the About dialog, and the file
tools (the batch progress dialog plus the Convert / Split flows, thin ``run_convert`` /
``run_split`` functions rather than persistent windows).
"""

from __future__ import annotations

from braveheart.gui.dialogs.about import AboutDialog
from braveheart.gui.dialogs.batch_progress import BatchProgressDialog
from braveheart.gui.dialogs.convert import run_convert
from braveheart.gui.dialogs.ecg_split import run_split
from braveheart.gui.dialogs.lead_morph_table import LeadMorphTableDialog

__all__ = [
    "AboutDialog",
    "BatchProgressDialog",
    "LeadMorphTableDialog",
    "run_convert",
    "run_split",
]
