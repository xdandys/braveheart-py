"""The center-panel selector row.

A row of six buttons that choose which center-panel page the
:class:`~braveheart.gui.panels.info_stack.InfoStack` shows. Five drive a stacked page
(``tab1``–``tab5``); the sixth, **Lead Morphology**, opens a pop-out figure.

The five page buttons share one exclusive check group, so the active page reads at a
glance. Selecting a page is pure view navigation (no computation).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QPushButton, QWidget

from braveheart.gui.dialogs import LeadMorphTableDialog
from braveheart.gui.panels._widgets import set_bold
from braveheart.gui.plots.lead_morphology import (
    FrontalAxisCanvas,
    LeadMorphologyCanvas,
    SuperimposedLeadsCanvas,
)
from braveheart.gui.plots.mpl_canvas import open_figure_window

if TYPE_CHECKING:
    from braveheart.gui.controller import Controller

#: The six selector buttons in **visual left-to-right order**. Each is
#: ``(caption, page_key)``; ``page_key`` is ``None`` for Lead Morphology (a pop-out, not
#: a stacked page). Keys match :class:`~braveheart.gui.panels.info_stack.InfoStack`.
SELECTOR_BUTTONS: list[tuple[str, str | None]] = [
    ("Vectorcardiogram", "tab1"),
    ("VCG Calculations", "tab2"),
    ("Lead Morphology", None),
    ("VCG Morphology", "tab5"),
    ("VCG Speed", "tab3"),
    ("Utilities", "tab4"),
]

#: The page shown at startup.
DEFAULT_PAGE = "tab1"


class DisplaySelector(QWidget):
    """The six-button center-panel selector row."""

    #: Emitted with a page key (``"tab1"`` …) when a page button is chosen.
    page_selected = Signal(str)

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)

        #: {caption: button} for every selector button.
        self.buttons: dict[str, QPushButton] = {}
        # Exclusive check group over the five page buttons → active-page indicator.
        self._page_group = QButtonGroup(self)
        self._page_group.setExclusive(True)

        #: {page_key: button} for the five page buttons (no Lead Morphology).
        self.page_buttons: dict[str, QPushButton] = {}
        for caption, key in SELECTOR_BUTTONS:
            button = set_bold(QPushButton(caption))
            self.buttons[caption] = button
            row.addWidget(button)
            if key is None:
                # Lead Morphology: a pop-out, not a page — momentary button that opens
                # the four figure/table windows.
                self.lead_morph_button = button
                continue
            button.setCheckable(True)
            self.page_buttons[key] = button
            self._page_group.addButton(button)
            button.clicked.connect(
                lambda _checked=False, k=key: self.page_selected.emit(k)
            )

        self.page_buttons[DEFAULT_PAGE].setChecked(True)

        # Lead Morphology pop-out: the button opens four windows (three figures + the
        # values table), each retained here so Qt does not garbage-collect them. Gated
        # on Calculate — the only selector button disabled pre-Calculate.
        self._figure_windows: list[QWidget] = []
        self.lead_morph_button.clicked.connect(self._open_lead_morphology)
        controller.state_changed.connect(self._update_enabled)
        controller.file_loaded.connect(self._update_enabled)
        self._update_enabled()

    def _open_lead_morphology(self) -> None:
        """Open the three Lead Morphology figures + the values table."""
        self._retain(open_figure_window(LeadMorphologyCanvas(self.controller)))
        self._retain(open_figure_window(SuperimposedLeadsCanvas(self.controller)))
        self._retain(open_figure_window(FrontalAxisCanvas(self.controller)))
        table = LeadMorphTableDialog(self.controller)
        table.show()
        self._retain(table)

    def _retain(self, window: QWidget) -> None:
        """Keep a launched window alive; drop it once the user closes it."""
        self._figure_windows.append(window)
        window.destroyed.connect(lambda: self._forget(window))

    def _forget(self, window: QWidget) -> None:
        if window in self._figure_windows:
            self._figure_windows.remove(window)

    def _update_enabled(self) -> None:
        self.lead_morph_button.setEnabled(self.controller.state.is_calculated)


__all__ = ["DisplaySelector", "SELECTOR_BUTTONS", "DEFAULT_PAGE"]
