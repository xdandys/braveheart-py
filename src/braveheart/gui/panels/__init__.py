"""The ten main-window Sections as composite widgets.

Each Section of the MATLAB GUI (see ``PORTING-GUI.md`` §5) becomes a self-contained
``QWidget`` here, assembled by :mod:`braveheart.gui.main_window`. Stage A2 adds the
left/center Sections 1-4; A3a adds the right column Sections 7-9; A3b adds the
center selector + stack (Sections 5-6). All inert until later phases wire them.
"""

from __future__ import annotations

from braveheart.gui.panels.annotation_panel import AnnotationPanel
from braveheart.gui.panels.beat_editor import BeatEditor
from braveheart.gui.panels.figure_bar import FigureBar
from braveheart.gui.panels.load_panel import LoadPanel
from braveheart.gui.panels.median_panel import MedianPanel
from braveheart.gui.panels.removal_panel import RemovalPanel
from braveheart.gui.panels.rhythm_panel import RhythmPanel

__all__ = [
    "AnnotationPanel",
    "BeatEditor",
    "FigureBar",
    "LoadPanel",
    "MedianPanel",
    "RemovalPanel",
    "RhythmPanel",
]
