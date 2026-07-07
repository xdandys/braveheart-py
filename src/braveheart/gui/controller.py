"""``Controller`` — the only object that touches the compute library.

Replaces MATLAB's scatter of callbacks that each rebuild ``handles``. The
controller owns one :class:`~braveheart.gui.state.AppState`, exposes intent
methods (``load``, ``calculate``, ``toggle_theme``, …), mutates the state, and
emits Qt signals that panels subscribe to and redraw from. Keeping every library
call here (and nowhere in the widgets) is what makes the app testable headlessly
and enforces the "no computation in ``gui/``" rule — the widgets never compute.

In Stage A1 only the theme intent is wired; the analysis methods are stubs that
later phases (B/D/F) implement.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from braveheart.gui.state import AppState
from braveheart.gui.theme import Theme


class Controller(QObject):
    """Owns the :class:`AppState` and mediates all library access."""

    #: Emitted after the active theme changes; listeners read ``state.theme``.
    theme_changed = Signal()
    #: Emitted after any data change that panels should redraw from.
    state_changed = Signal()

    def __init__(
        self, parent: QObject | None = None, theme: Theme = Theme.LIGHT
    ) -> None:
        super().__init__(parent)
        self._state = AppState(theme=theme)

    @property
    def state(self) -> AppState:
        return self._state

    # -- theme -----------------------------------------------------------------

    def set_theme(self, theme: Theme) -> None:
        """Set the active theme and notify listeners (no-op if unchanged)."""
        if theme is self._state.theme:
            return
        self._state.theme = theme
        self.theme_changed.emit()

    def toggle_theme(self) -> None:
        """Flip between light and dark mode."""
        self.set_theme(self._state.theme.toggled())

    # -- analysis (wired in later phases) --------------------------------------

    def load(self, path: str, fmt: str) -> None:  # noqa: ARG002  (Phase B1)
        """Load an ECG file (implemented in Phase B1)."""
        raise NotImplementedError("wired in Phase B1")

    def reload(self) -> None:
        """Re-read the current file (implemented in Phase B2)."""
        raise NotImplementedError("wired in Phase B2")

    def calculate(self) -> None:
        """Run ``batch_calc`` on the loaded ECG (implemented in Phase D1)."""
        raise NotImplementedError("wired in Phase D1")


__all__ = ["Controller"]
