"""``Controller`` — the only object that touches the compute library.

Replaces MATLAB's scatter of callbacks that each rebuild ``handles``. The
controller owns one :class:`~braveheart.gui.state.AppState`, exposes intent
methods (``load``, ``calculate``, ``toggle_theme``, …), mutates the state, and
emits Qt signals that panels subscribe to and redraw from. Keeping every library
call here (and nowhere in the widgets) is what makes the app testable headlessly
and enforces the "no computation in ``gui/``" rule — the widgets never compute.

Only the theme intent is wired so far; the analysis methods are stubs that later
phases (B/D/F) implement.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, Signal

from braveheart.core import ECG12, VCG, Annoparams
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

    def load(self, path: str, fmt: str) -> None:
        """Read an ECG file, filter it, build the VCG, and detect R-peaks.

        Mirrors the *display* half of MATLAB's Load callback (``display_leads.m``),
        not the full Calculate pipeline: no ``batch_calc`` runs here (that is Phase
        D1). The transform-matrix and filtering widgets are ignored for now — B1
        uses ``Annoparams()`` defaults (Kors, wavelet filtering on); Phase C1 wires
        the widgets in via ``params.py``.

        ``maxRR_hr`` is passed as ``NaN`` exactly as ``batch_calc`` does — the
        empirical estimate only drives the (non-default) auto low-frequency filter
        display, which B1 does not show.

        Raises whatever the loader raises (bad path/format/parse); the caller
        (``LoadPanel``) surfaces it to the user.
        """
        aps = Annoparams()
        ecg_raw = ECG12.from_file(path, format=fmt)
        filtered, _highpass_lvl = ecg_raw.filter(float("nan"), aps)
        vcg = VCG.from_ecg(filtered, aps)
        qrs = vcg.peaks(aps)

        state = self._state
        state.filename = str(Path(path))
        state.ecg_raw = ecg_raw
        state.ecg = filtered
        state.vcg = vcg
        state.qrs = qrs
        state.aps = aps
        self.state_changed.emit()

    def reload(self) -> None:
        """Re-read the current file (implemented in Phase B2)."""
        raise NotImplementedError("wired in Phase B2")

    def calculate(self) -> None:
        """Run ``batch_calc`` on the loaded ECG (implemented in Phase D1)."""
        raise NotImplementedError("wired in Phase D1")


__all__ = ["Controller"]
