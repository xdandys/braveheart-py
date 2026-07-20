"""Embedded, themed plot canvases.

Reusable canvases drawn *inside* the Qt widgets. Chrome comes from the Qt palette; the
signal/marker colors come from :class:`braveheart.gui.theme.Palette` (Qt's palette can't
reach plot content). B1 adds the base :class:`MplCanvas` and the Section-2
:class:`LeadPanel`, D1 the :class:`MedianBeats` median panel, E1 the 3D
:class:`VcgLoopView`.

The 3D views are pyqtgraph/OpenGL, not matplotlib. Nothing exported here may import
``pyqtgraph.opengl`` at module scope — see the note in ``gl_support`` on why (the center
pages are all built eagerly, so it would reach every test process); the GL modules are
imported lazily, behind :func:`~braveheart.gui.plots.gl_support.gl_available`.
"""

from __future__ import annotations

from braveheart.gui.plots.ecg_paper import (
    MedianEcgCanvas,
    TwelveLeadCanvas,
    XyzEcgCanvas,
)
from braveheart.gui.plots.gl_support import gl_available
from braveheart.gui.plots.lead_panel import LeadPanel
from braveheart.gui.plots.median_beats import MedianBeats
from braveheart.gui.plots.mpl_canvas import MplCanvas, open_figure_window
from braveheart.gui.plots.selected_beat import SelectedBeatViewer
from braveheart.gui.plots.speed_graph import SpeedGraph
from braveheart.gui.plots.summary import SummaryCanvas
from braveheart.gui.plots.vcg_loop_gl import FullVcgWindow, VcgLoopView
from braveheart.gui.plots.vcg_morph_gl import VcgMorphView
from braveheart.gui.plots.vcg_scene import (
    LoopScene,
    PlaneMesh,
    build_loop_scene,
    build_morph_scene,
)

__all__ = [
    "FullVcgWindow",
    "LeadPanel",
    "LoopScene",
    "MedianBeats",
    "MedianEcgCanvas",
    "MplCanvas",
    "PlaneMesh",
    "SelectedBeatViewer",
    "SpeedGraph",
    "SummaryCanvas",
    "TwelveLeadCanvas",
    "VcgLoopView",
    "VcgMorphView",
    "XyzEcgCanvas",
    "build_loop_scene",
    "build_morph_scene",
    "gl_available",
    "open_figure_window",
]
