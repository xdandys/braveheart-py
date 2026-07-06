"""The ten main-window Sections as composite widgets.

Each Section of the MATLAB GUI (see ``PORTING-GUI.md`` §5) becomes a self-contained
``QWidget`` here, assembled by :mod:`braveheart.gui.main_window`. Stage A2 adds the
left/center Sections 1-4 (all inert); A3 adds Sections 5-10.
"""

from __future__ import annotations

from braveheart.gui.panels.annotation_panel import AnnotationPanel
from braveheart.gui.panels.load_panel import LoadPanel
from braveheart.gui.panels.median_panel import MedianPanel
from braveheart.gui.panels.rhythm_panel import RhythmPanel

__all__ = ["AnnotationPanel", "LoadPanel", "MedianPanel", "RhythmPanel"]
