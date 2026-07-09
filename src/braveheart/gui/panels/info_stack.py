"""Section 6 — the swappable center panel (``QStackedWidget``).

Holds the five Section-6 pages the :class:`~braveheart.gui.panels.display_selector.\
DisplaySelector` switches between. A3b-1 builds the three structurally-alike plot pages
(Vectorcardiogram / VCG Speed / VCG Morphology) for real; the two heavy pages (VCG
Calculations, Utilities) are labelled placeholders until A3b-2 / A3b-3 replace them, so
page-switching is complete and eye-testable now.

:meth:`show_page` is pure view navigation (``setCurrentWidget``) — no computation —
driven by the selector's ``page_selected`` signal.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QStackedWidget, QWidget

from braveheart.gui.panels.display_selector import DEFAULT_PAGE
from braveheart.gui.panels.morphology_page import MorphologyPage
from braveheart.gui.panels.speed_page import SpeedPage
from braveheart.gui.panels.vcg_calc_page import VcgCalcPage
from braveheart.gui.panels.vcg_page import VectorcardiogramPage

if TYPE_CHECKING:
    from braveheart.gui.controller import Controller

#: The page not yet built — a labelled placeholder swapped in a later sub-stage.
_PLACEHOLDERS = {
    "tab4": "Utilities — A3b-3",
}


class InfoStack(QStackedWidget):
    """Section 6: the five-page swappable center panel (A3b-1)."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller

        self.vcg_page = VectorcardiogramPage(controller)
        self.calc_page = VcgCalcPage(controller)
        self.speed_page = SpeedPage(controller)
        self.morphology_page = MorphologyPage(controller)

        #: {page_key: page widget}, added to the stack in tab order.
        self.pages: dict[str, QWidget] = {
            "tab1": self.vcg_page,
            "tab2": self.calc_page,
            "tab3": self.speed_page,
            "tab4": self._placeholder(_PLACEHOLDERS["tab4"]),
            "tab5": self.morphology_page,
        }
        for page in self.pages.values():
            self.addWidget(page)

        self.show_page(DEFAULT_PAGE)

    def show_page(self, key: str) -> None:
        """Show the page for ``key`` (``"tab1"`` …). Pure view navigation."""
        self.setCurrentWidget(self.pages[key])

    def retheme(self) -> None:
        """Recolor the pages' theme-variant metric labels (the blue QRS readouts)."""
        self.calc_page.retheme()
        self.morphology_page.retheme()
        self.speed_page.retheme()

    @staticmethod
    def _placeholder(text: str) -> QLabel:
        label = QLabel(text)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setStyleSheet("color: palette(mid); font-size: 12px;")
        return label


__all__ = ["InfoStack"]
