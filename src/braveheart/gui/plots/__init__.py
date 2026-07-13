"""Embedded, themed plot canvases.

Reusable matplotlib canvases drawn *inside* the Qt widgets. Chrome comes from the
Qt palette; the signal/marker colors come from :class:`braveheart.gui.theme.Palette`
(Qt's palette can't reach matplotlib content). B1 adds the base :class:`MplCanvas`
and the Section-2 :class:`LeadPanel`; later phases add the median/VCG/speed canvases.
"""

from __future__ import annotations

from braveheart.gui.plots.lead_panel import LeadPanel
from braveheart.gui.plots.median_beats import MedianBeats
from braveheart.gui.plots.mpl_canvas import MplCanvas

__all__ = ["LeadPanel", "MedianBeats", "MplCanvas"]
