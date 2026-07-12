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

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, cast

from PySide6.QtCore import QObject, Signal

from braveheart.core import ECG12, VCG, Annoparams
from braveheart.gui.state import AppState
from braveheart.gui.theme import Theme
from braveheart.signal.pacing import find_and_interpolate_pacing_spikes_12L

if TYPE_CHECKING:
    import numpy.typing as npt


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
        #: Optional GUI hook returning the current widget-derived Annoparams (set by
        #: MainWindow via params.to_annoparams). None → the controller uses defaults,
        #: which keeps a bare, widget-less Controller (the headless tests) working.
        self._params_provider: Callable[[], Annoparams] | None = None

    @property
    def state(self) -> AppState:
        return self._state

    def set_params_provider(self, provider: Callable[[], Annoparams] | None) -> None:
        """Register the widget→Annoparams marshaller (C1); see :meth:`_build_aps`."""
        self._params_provider = provider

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

    def _build_aps(self, *, cwt: bool) -> Annoparams:
        """Assemble the ``Annoparams`` for a load, honouring Safe Mode + CWT.

        The base comes from the C1 params provider when one is registered (the live
        app: every Section-1/3/9 widget marshalled via ``params.to_annoparams``);
        otherwise it is a fresh ``Annoparams()`` (the headless tests, which drive a
        bare Controller with no widgets and rely on the ``cwt=`` kwarg below). Two
        overrides then apply on top:

        - **Safe Mode** (MATLAB ``reload_Callback``): drop ``pkthresh`` to 10 and
          disable interpolation + both spike-removal modes, so a broken ECG can at
          least be visualized. Safe Mode wins over everything.
        - **CWT Spike Filter**: with no provider, the ``cwt`` kwarg forces
          ``cwt_spike_removal`` on so the indicator can report ``lead_ispaced``
          (detection only — see :meth:`_process`); with a provider the widget already
          carries it, and this is a harmless re-assert of the same value.
        """
        aps = (
            self._params_provider()
            if self._params_provider is not None
            else Annoparams()
        )
        if self._state.safe_mode:
            aps.pkthresh = 10
            aps.interpolate = 0
            aps.spike_removal = 0
            aps.cwt_spike_removal = 0
        elif cwt:
            aps.cwt_spike_removal = 1
        return aps

    def _process(self, path: str, fmt: str | None, *, cwt: bool) -> None:
        """Read + filter + build the VCG + detect R-peaks (no signal emitted).

        Mirrors the *display* half of MATLAB's Load callback (``display_leads.m``),
        not the full Calculate pipeline: no ``batch_calc`` runs here (that is Phase
        D1). ``maxRR_hr`` is passed as ``NaN`` exactly as ``batch_calc`` does.

        When the CWT Spike Filter is on (and not Safe Mode) it additionally runs the
        golden-tested pacing detector to populate ``lead_ispaced`` for the Section-1
        indicator. This is **detection only** — the interpolated / re-filtered signal
        that ``batch_calc`` produces from paced ECGs stays in D1; the displayed trace
        is unchanged. ``lead_ispaced`` is recomputed (or cleared to ``None``) on every
        call, so a CWT-off reload clears a stale paced state.

        Raises whatever the loader raises (bad path/format/parse); callers surface it.
        """
        aps = self._build_aps(cwt=cwt)
        ecg_raw = ECG12.from_file(path, format=fmt)
        filtered, _highpass_lvl = ecg_raw.filter(float("nan"), aps)
        vcg = VCG.from_ecg(filtered, aps)
        qrs = vcg.peaks(aps)

        lead_ispaced: dict[str, int] | None = None
        if aps.cwt_spike_removal and not self._state.safe_mode:
            *_, lead_ispaced = find_and_interpolate_pacing_spikes_12L(
                cast("dict[str, npt.ArrayLike]", ecg_raw.leads),
                ecg_raw.hz,
                aps.pacer_zcut,
                aps.pacer_zpk,
                aps.pacer_maxscale,
            )

        state = self._state
        state.filename = str(Path(path))
        state.ecg_format = fmt
        state.ecg_raw = ecg_raw
        state.ecg = filtered
        state.vcg = vcg
        state.qrs = qrs
        state.aps = aps
        state.lead_ispaced = lead_ispaced

    @staticmethod
    def _sibling_files(path: str) -> list[str]:
        """Alphabetized list of same-extension files in ``path``'s directory.

        Ports MATLAB's Load-Dir ``dir(fullfile(pathname,'*ext'))`` + ``sortrows``.
        Uses the same ``str(Path(...))`` normalization as ``AppState.filename`` so
        the loaded file's index can be found by equality.
        """
        p = Path(path)
        return sorted(
            str(q) for q in p.parent.iterdir() if q.is_file() and q.suffix == p.suffix
        )

    def load(
        self, path: str, fmt: str, *, load_dir: bool = False, cwt: bool = False
    ) -> None:
        """Browse-load an ECG and (optionally) build the directory file list.

        With ``load_dir`` the folder's same-extension files become the navigable
        ``file_list`` (arrows step through them); otherwise the list is just this
        file. New arguments are keyword-only with defaults so the B1 two-arg call
        still works. Emits ``state_changed`` exactly once.
        """
        self._process(path, fmt, cwt=cwt)
        state = self._state
        normalized = str(Path(path))
        if load_dir:
            state.file_list = self._sibling_files(path)
            state.file_index = (
                state.file_list.index(normalized)
                if normalized in state.file_list
                else 0
            )
        else:
            state.file_list = [normalized]
            state.file_index = 0
        self.state_changed.emit()

    def reload(
        self, path: str | None = None, fmt: str | None = None, *, cwt: bool = False
    ) -> None:
        """Reprocess the current (or given) path in place — MATLAB ``reload_Callback``.

        Reads the path from ``path`` (the editable path box) or falls back to the
        loaded ``filename``; a no-op with no signal if empty. Reuses the lightweight
        B1 path (not ``batch_calc``) and does **not** rebuild ``file_list``.
        """
        target = path if path is not None else self._state.filename
        if not target:
            return
        self._process(
            target,
            fmt if fmt is not None else self._state.ecg_format,
            cwt=cwt,
        )
        self.state_changed.emit()

    def next_file(self, *, fmt: str | None = None, cwt: bool = False) -> None:
        """Advance to the next file in ``file_list`` and reprocess it (MATLAB →)."""
        self._step_file(+1, fmt=fmt, cwt=cwt)

    def prev_file(self, *, fmt: str | None = None, cwt: bool = False) -> None:
        """Step to the previous file in ``file_list`` and reprocess it (MATLAB ←)."""
        self._step_file(-1, fmt=fmt, cwt=cwt)

    def _step_file(self, delta: int, *, fmt: str | None, cwt: bool) -> None:
        state = self._state
        new_index = state.file_index + delta
        if not (0 <= new_index < len(state.file_list)):
            return  # bounds guard: no move, no signal
        state.file_index = new_index
        self._process(
            state.file_list[new_index],
            fmt if fmt is not None else state.ecg_format,
            cwt=cwt,
        )
        self.state_changed.emit()

    def set_safe_mode(self, on: bool) -> None:  # noqa: FBT001
        """Toggle Safe Mode (Utilities page). Affects only the next load/reload."""
        self._state.safe_mode = bool(on)

    def calculate(self) -> None:
        """Run ``batch_calc`` on the loaded ECG (implemented in Phase D1)."""
        raise NotImplementedError("wired in Phase D1")


__all__ = ["Controller"]
