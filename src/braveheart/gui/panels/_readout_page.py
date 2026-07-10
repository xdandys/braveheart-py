"""Shared base for the center-stack pages that show a grid of metric readouts.

The VCG-Calculations, VCG-Speed, VCG-Morphology, and Utilities pages all keep the
same two collections — ``readouts`` (``{tag: value label}``, filled in Phase D) and
``_colored`` (``(label, palette-field)`` pairs repainted on theme toggle) — and share
one ``retheme`` body. This base holds them, plus :meth:`grid_box`, the wrapper that
turns a :func:`~braveheart.gui.panels._widgets.value_grid` spec into a titled box and
files its readouts/colored labels away.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from PySide6.QtWidgets import QGroupBox, QVBoxLayout, QWidget

from braveheart.gui.panels._widgets import recolor_labels, tiny_title, value_grid

if TYPE_CHECKING:
    from collections.abc import Sequence

    from PySide6.QtWidgets import QLabel

    from braveheart.gui.controller import Controller
    from braveheart.gui.panels._widgets import Cell


class ReadoutPage(QWidget):
    """A center page whose metric labels are collected for value-fill + recoloring."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller
        #: {matlab_tag: value label} — zero-filled now, filled in Phase D.
        self.readouts: dict[str, QLabel] = {}
        #: (label, palette-field) pairs recolored on theme toggle by :meth:`retheme`.
        self._colored: list[tuple[QLabel, str]] = []

    def grid_box(
        self,
        title: str,
        cells: Sequence[Sequence[Cell | None]],
        *,
        colors: str | Sequence[str | None | Sequence[str | None]] | None = None,
        value_align: Literal["right", "left"] = "right",
        spacing: int | None = None,
    ) -> QGroupBox:
        """A titled box wrapping a :func:`value_grid`, collecting its readouts."""
        box = QGroupBox(title)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)  # value_grid supplies the inner padding
        if spacing is not None:
            layout.setSpacing(spacing)
        grid, readouts, colored = value_grid(
            cells, colors=colors, value_align=value_align
        )
        self.readouts.update(readouts)
        self._colored.extend(colored)
        layout.addWidget(grid)
        return tiny_title(box)

    def retheme(self) -> None:
        """Recolor the collected metric labels for the active theme."""
        recolor_labels(self._colored, self.controller.state.theme)


__all__ = ["ReadoutPage"]
