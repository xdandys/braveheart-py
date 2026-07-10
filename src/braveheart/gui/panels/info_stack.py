"""Section 6 — the swappable center panel (``QStackedWidget``).

Holds the five Section-6 pages the :class:`~braveheart.gui.panels.display_selector.\
DisplaySelector` switches between: the three structurally-alike plot pages
(Vectorcardiogram / VCG Speed / VCG Morphology), the VCG Calculations grid, and the
Utilities grab-bag — all real as of A3b-3.

:meth:`show_page` is pure view navigation (``setCurrentWidget``) — no computation —
driven by the selector's ``page_selected`` signal.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import QStackedWidget, QWidget

from braveheart.gui.panels.display_selector import DEFAULT_PAGE
from braveheart.gui.panels.morphology_page import MorphologyPage
from braveheart.gui.panels.speed_page import SpeedPage
from braveheart.gui.panels.utilities_page import UtilitiesPage
from braveheart.gui.panels.vcg_calc_page import VcgCalcPage
from braveheart.gui.panels.vcg_page import VectorcardiogramPage

if TYPE_CHECKING:
    from braveheart.gui.controller import Controller


class InfoStack(QStackedWidget):
    """Section 6: the five-page swappable center panel (A3b-1)."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller

        self.vcg_page = VectorcardiogramPage(controller)
        self.calc_page = VcgCalcPage(controller)
        self.speed_page = SpeedPage(controller)
        self.morphology_page = MorphologyPage(controller)
        self.utilities_page = UtilitiesPage(controller)

        #: {page_key: page widget}, added to the stack in tab order.
        self.pages: dict[str, QWidget] = {
            "tab1": self.vcg_page,
            "tab2": self.calc_page,
            "tab3": self.speed_page,
            "tab4": self.utilities_page,
            "tab5": self.morphology_page,
        }
        for page in self.pages.values():
            self.addWidget(page)

        self.show_page(DEFAULT_PAGE)

    def show_page(self, key: str) -> None:
        """Show the page for ``key`` (``"tab1"`` …). Pure view navigation."""
        self.setCurrentWidget(self.pages[key])

    def retheme(self) -> None:
        """Recolor the pages' theme-variant labels (blue QRS readouts) and sync the
        Utilities Dark Mode button label to the active theme."""
        self.calc_page.retheme()
        self.morphology_page.retheme()
        self.speed_page.retheme()
        self.utilities_page.retheme()


__all__ = ["InfoStack"]
