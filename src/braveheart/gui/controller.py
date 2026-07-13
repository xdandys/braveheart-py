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

import dataclasses
from collections.abc import Callable
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, Signal

from braveheart.core import ECG12, VCG, Annoparams
from braveheart.gui.state import AppState
from braveheart.gui.theme import Theme
from braveheart.io import load_demographics
from braveheart.metrics import ModuleFlags, Qualparams, module_output
from braveheart.pipeline import batch_calc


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
        """Load the file into the display state (no signal emitted).

        Ports MATLAB's Load (``reload_Callback``, ``braveheart_gui.m:3247``):

        - **Normal path** runs the full ``batch_calc`` wholesale (``:3528``) and
          displays straight off the batchout — ``filtered_ecg``/``filtered_vcg``
          (already baseline-corrected + CWT-spike-handled), ``beats_final.QRS`` as
          the R-peaks (``:3652``), ``lead_ispaced`` for the pacing indicator, and
          ``hr_orig`` (stored only). Outlier/PVC removal + debug are disabled for
          this pass (``:3429-3431``) — Load never cleans beats; that stays a
          Calculate concern (D1/F4). The removal-off flags are applied to a *copy*
          so ``state.aps`` keeps the true widget values (C1 round-trip invariant).
        - **Safe Mode** stops before ``batch_calc`` (``:3516``) and keeps the
          lightweight ``filter → VCG → peaks`` path so a broken ECG still draws.

        The state gate is unchanged: only the drawn fields are stored; the metric
        tail (Sections 4 / 6.x / 8) stays empty until Calculate (D1).

        Raises whatever the loader raises (bad path/format/parse); callers surface it.
        """
        aps = self._build_aps(cwt=cwt)
        ecg_raw = ECG12.from_file(path, format=fmt)
        state = self._state

        lead_ispaced: dict[str, int] | None
        hr: float | None
        if state.safe_mode:
            filtered, _highpass_lvl = ecg_raw.filter(float("nan"), aps)
            vcg = VCG.from_ecg(filtered, aps)
            qrs = vcg.peaks(aps)
            lead_ispaced = None
            hr = None
        else:
            calc_aps = dataclasses.replace(
                aps, outlier_removal=0, pvc_removal=0, debug=0
            )
            batchout = batch_calc(ecg_raw, calc_aps, Qualparams())
            filtered = batchout.filtered_ecg
            vcg = batchout.filtered_vcg
            qrs = np.asarray(batchout.beats_final.QRS, dtype=np.intp)
            lead_ispaced = batchout.lead_ispaced
            hr = batchout.hr_orig

        state.filename = str(Path(path))
        state.ecg_format = fmt
        state.ecg_raw = ecg_raw
        state.ecg = filtered
        state.vcg = vcg
        state.qrs = qrs
        state.aps = aps
        state.lead_ispaced = lead_ispaced
        state.hr = hr
        # Demographics auto-fill (C2, = MATLAB xml_demographics per load). Read via the
        # format-agnostic registry entry point; a file with none yields all-N/A.
        state.file_demographics = load_demographics(path, fmt)
        self._clear_results()

    def _clear_results(self) -> None:
        """Drop every Calculate result so a fresh load/reload starts uncalculated.

        Ports MATLAB's ``reload_Callback`` → ``clear_GEH_calculations_GUI`` /
        ``clear_beat_listbox_GUI`` (``braveheart_gui.m:3392-3393``): a newly loaded or
        reloaded file must show no stale median beats, metrics, beat list, or
        fiducial overlays until Calculate runs again. Panels reading these fields
        (median canvas, rhythm-strip fiducials, readouts, stats table) blank/reset on
        the ``None`` state; ``is_calculated`` returns to ``False``.
        """
        state = self._state
        state.beats = None
        state.medianbeat = None
        state.median_vcg = None
        state.beatsig_vcg = None
        state.geh = None
        state.lead_morph = None
        state.vcg_morph = None
        state.beat_stats = None
        state.quality = None
        state.correlation_test = None
        state.qps = None
        state.module_flags = None
        state.selection = None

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
        """Run the full analysis on the loaded ECG — MATLAB ``calculate_Callback``.

        Mirrors the CLI's ``_run_analyze`` (``cli.py``) so every number the GUI shows
        equals ``braveheart analyze`` for the same file + params (the numeric oracle):
        run ``batch_calc`` with the **true** widget ``Annoparams`` — *not* the
        removal-off copy Load uses — then ``module_output`` for the three metric
        modules, and store the results in ``AppState``. A no-op with no signal if no
        ECG is loaded (matching the button being meaningless before Load).

        The interactive / auto outlier-PVC removal (``All Auto``, the Remove buttons)
        stays deferred to F4; D1 shows the median beats + quality/correlation readouts.
        """
        state = self._state
        if state.ecg_raw is None:
            return
        aps = (
            self._params_provider()
            if self._params_provider is not None
            else Annoparams()
        )
        qps = Qualparams()
        flags = ModuleFlags()  # all modules on = CLI default; Utilities toggles → H3
        batchout = batch_calc(state.ecg_raw, aps, qps)
        geh, lead_morph, vcg_morph = module_output(
            batchout.median_12L, batchout.medianvcg1, batchout.medianbeat, aps, flags
        )

        state.beats = batchout.beats_final
        # Refresh the R-peaks from the calculated beats so the rhythm-strip stars +
        # fiducial overlays track any outlier/PVC removal (Load's were pre-removal).
        state.qrs = np.asarray(batchout.beats_final.QRS, dtype=np.intp)
        state.medianbeat = batchout.medianbeat
        state.median_vcg = batchout.medianvcg1
        state.beatsig_vcg = batchout.beatsig_vcg
        state.correlation_test = batchout.correlation_test
        state.beat_stats = batchout.beat_stats
        state.quality = batchout.quality
        state.geh = geh
        state.lead_morph = lead_morph
        state.vcg_morph = vcg_morph
        state.aps = aps
        state.qps = qps
        state.module_flags = flags
        self.state_changed.emit()


__all__ = ["Controller"]
