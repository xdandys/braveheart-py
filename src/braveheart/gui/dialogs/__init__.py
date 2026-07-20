"""Secondary windows (``PORTING-GUI.md`` §3 ``dialogs/``).

Standalone Qt windows that are *not* themed matplotlib canvases — data tables and
diagnostic popups. The first entrant is the Lead Morphology values table (G4); the
diagnostic popups follow in Phase H.
"""

from __future__ import annotations

from braveheart.gui.dialogs.lead_morph_table import LeadMorphTableDialog

__all__ = ["LeadMorphTableDialog"]
