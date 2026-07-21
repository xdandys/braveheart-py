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
from datetime import datetime
from pathlib import Path
from typing import cast

import numpy as np
import numpy.typing as npt
from PySide6.QtCore import QObject, Signal

from braveheart.annotate import com_or_rpeak, find_outliers, median_fit, pvc_stats
from braveheart.core import ECG12, VCG, Annoparams, Beats
from braveheart.gui.diagnostics import (
    NoiseDiagnostics,
    OffsetDiagnostics,
    OutlierDiagnostics,
    PacingDetectionDiagnostics,
    PacingInterpDiagnostics,
    PvcDiagnostics,
    PvcLeadStats,
    ThresholdDiagnostics,
    XyzStatsDiagnostics,
)
from braveheart.gui.error_log import write_error_log
from braveheart.gui.state import AppState, Demographics
from braveheart.gui.theme import Theme
from braveheart.io import load_demographics, write_unformatted
from braveheart.math import matlab_round
from braveheart.metrics import (
    AbnormalVals,
    ModuleFlags,
    NormalVals,
    Quality,
    Qualparams,
    VCGCalc,
    VcgSpeed,
    module_output,
    twave_values,
    vcg_speed,
    xyz_beat_stats,
)
from braveheart.pipeline import (
    AnnoResult,
    BatchOutput,
    append_processed,
    append_processed_xlsx,
    batch_calc,
    convert_folder,
    export_table,
)
from braveheart.pipeline import (
    export_data_bundle as _write_data_bundle,
)
from braveheart.pipeline import (
    export_medians as _write_medians,
)
from braveheart.pipeline import (
    export_xyz_beats as _write_xyz_beats,
)
from braveheart.signal import (
    baseline_wander_trend,
    find_and_interpolate_pacing_spikes_12L,
    findpeakswavelet,
    noise_test,
    pacing_spike_detection_12L,
)


def _percentile_line(values: npt.ArrayLike, th: int) -> float:
    """The ``th``-th of MATLAB's ``quantile(values, 100)`` (threshold-tuner guide).

    ``quantile(x, 100)`` returns 100 quantiles at plotting positions
    ``((1:100)-0.5)/100`` with linear interpolation and endpoint clamping; indexing
    ``th`` picks probability ``(th-0.5)/100``. Reproduced with ``np.interp`` so the
    Threshold popup's dashed guide line + green supra-threshold highlight land exactly
    where ``threshold_figure_gui.m`` puts them. View-layer only (a display guide, not a
    reported metric).
    """
    xs = np.sort(np.asarray(values, dtype=float).ravel())
    n = xs.size
    if n == 0:
        return float("nan")
    pos = (np.arange(1, n + 1) - 0.5) / n
    return float(np.interp((th - 0.5) / 100.0, pos, xs))


def _beat_area(vm: npt.NDArray[np.float64], q: float, tend: float) -> float:
    """``round(trapz(VM[Q:Tend]))`` for one beat (``outlier_figure.m:150-161``).

    Matches the area ``find_outliers`` computes internally (``matlab_round`` of the
    trapezoid), so the number printed over the Area bar equals the value that drove the
    Area-outlier flag. NaN fiducials → NaN, as MATLAB.
    """
    if np.isnan(q) or np.isnan(tend):
        return float("nan")
    return float(matlab_round(np.trapezoid(vm[int(q) : int(tend) + 1])))


class Controller(QObject):
    """Owns the :class:`AppState` and mediates all library access."""

    #: Emitted after the active theme changes; listeners read ``state.theme``.
    theme_changed = Signal()
    #: Emitted after any data change that panels should redraw from.
    state_changed = Signal()
    #: Emitted on a *pure selection change* — the beat set is unchanged, only which
    #: beat is active (``state.selection``). Listeners redraw the Selected-Beat Viewer
    #: and the green highlight without the full-list churn a ``state_changed`` would
    #: trigger in ``BeatEditor.refresh_beats`` (F1 = ``activebeats_list_Callback``).
    selection_changed = Signal()
    #: Emitted only when a *new file* has been processed (Load / Reload / the arrows) —
    #: never by Calculate or a removal. Listeners that push file content back into
    #: user-editable widgets must use this, not ``state_changed``: the demographics
    #: auto-fill (= MATLAB's, which lives inside ``reload_Callback``,
    #: ``braveheart_gui.m:3357-3387``) would otherwise overwrite what the user typed
    #: every time they pressed Calculate. Always emitted *before* ``state_changed``.
    file_loaded = Signal()

    def __init__(
        self, parent: QObject | None = None, theme: Theme = Theme.LIGHT
    ) -> None:
        super().__init__(parent)
        self._state = AppState(theme=theme)
        #: Optional GUI hook returning the current widget-derived Annoparams (set by
        #: MainWindow via params.to_annoparams). None → the controller uses defaults,
        #: which keeps a bare, widget-less Controller (the headless tests) working.
        self._params_provider: Callable[[], Annoparams] | None = None
        #: The same hook for the Utilities-page demographics (D3, set by MainWindow via
        #: demographics.pull_demographics). None → all-missing, so the normal-range
        #: regression falls back to its population means.
        self._demographics_provider: Callable[[], Demographics] | None = None
        #: The same hook for the Utilities-page module flags (H3, set by MainWindow via
        #: params.pull_module_flags). None → all modules on (the CLI default).
        self._module_flags_provider: Callable[[], ModuleFlags] | None = None
        #: When set (Utilities "Error Logging"), a failed load/Calculate writes a
        #: timestamped braveheart_error_log_*.txt before re-raising (H3, set via
        #: :meth:`set_error_logging`).
        self._error_logging = False

    @property
    def state(self) -> AppState:
        return self._state

    def set_params_provider(self, provider: Callable[[], Annoparams] | None) -> None:
        """Register the widget→Annoparams marshaller (C1); see :meth:`_build_aps`."""
        self._params_provider = provider

    def set_demographics_provider(
        self, provider: Callable[[], Demographics] | None
    ) -> None:
        """Register the widget→Demographics pull (D3); see :meth:`_classify_normal`."""
        self._demographics_provider = provider

    def set_module_flags_provider(
        self, provider: Callable[[], ModuleFlags] | None
    ) -> None:
        """Register the widget→ModuleFlags pull (H3); read by :meth:`calculate`."""
        self._module_flags_provider = provider

    def set_error_logging(self, on: bool) -> None:  # noqa: FBT001 - Qt slot
        """Toggle the Utilities "Error Logging" flag (H3); see :meth:`_log_error`.

        Persists on the controller and is consulted only when a load or Calculate
        raises. Emits nothing — it changes no displayed data.
        """
        self._error_logging = bool(on)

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

    # -- beat selection (F1) ---------------------------------------------------

    def select_beat(self, index: int) -> None:
        """Set the active beat and notify listeners — MATLAB ``activebeats_list``.

        Clamps ``index`` to ``[0, nBeats-1]`` (so a Prev at beat 0 or a Next at the last
        beat stays put), and is a no-op with no signal when there are no beats or the
        clamped index already equals the current selection. Read-only: the beat set is
        untouched — this only moves ``state.selection`` and emits ``selection_changed``.
        """
        beats = self._state.beats
        if beats is None:
            return
        clamped = max(0, min(index, beats.length() - 1))
        if clamped == self._state.selection:
            return
        self._state.selection = clamped
        self.selection_changed.emit()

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
        try:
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
        except Exception as exc:  # noqa: BLE001 - log then re-raise, never swallow
            self._log_error(aps, exc, filename=Path(path).name)
            raise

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

    def _log_error(
        self, aps: Annoparams, exc: BaseException, *, filename: str | None = None
    ) -> None:
        """Write the error log if Error Logging is on; never mask the real error.

        The log goes to the current working directory (= MATLAB's ``getcurrentdir``).
        A failure *writing* the log is swallowed so the original exception still
        propagates unchanged.
        """
        if not self._error_logging:
            return
        name = filename if filename is not None else (self._state.filename or "")
        try:
            write_error_log(Path.cwd(), name, aps, exc)
        except OSError:
            pass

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
        state.median_12l = None
        state.beatsig_vcg = None
        state.nqrs_orig = None
        state.noise = None
        state.geh = None
        state.lead_morph = None
        state.vcg_morph = None
        state.beat_stats = None
        state.quality = None
        state.correlation_test = None
        state.batchout = None
        state.normal_vals = None
        state.abnormal_vals = None
        state.demographics = Demographics()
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
        self.file_loaded.emit()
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
        self.file_loaded.emit()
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
        self.file_loaded.emit()
        self.state_changed.emit()

    def set_safe_mode(self, on: bool) -> None:  # noqa: FBT001
        """Toggle Safe Mode (Utilities page). Affects only the next load/reload."""
        self._state.safe_mode = bool(on)

    def _widget_aps(self) -> Annoparams:
        """The live widget ``Annoparams`` (C1), or defaults for a bare Controller.

        Unlike :meth:`_build_aps` this applies no Safe-Mode/CWT overrides: MATLAB's
        Calculate and removal callbacks each call ``pull_guiparams`` bare.
        """
        return (
            self._params_provider()
            if self._params_provider is not None
            else Annoparams()
        )

    def _apply_removal(
        self, beats: Beats, kind: str, calc_aps: Annoparams, qps: Qualparams
    ) -> BatchOutput | None:
        """Delete the beats flagged ``kind`` (``"pvc"``/``"outlier"``) and recompute.

        Ports the shared core of ``remove_pvcs_GUI.m`` / ``remove_outliers_GUI.m``:
        delete the flagged beats, then re-run ``batch_calc`` with the survivors as
        ``ovrbeats`` so every metric is recomputed off the cleaned beat set. Returns
        ``None`` when nothing is flagged (MATLAB's ``sum(beats.outlier) > 0`` gate,
        ``remove_outliers_GUI.m:48``) — callers then leave the state untouched.

        ``calc_aps`` must already carry ``pvc_removal = outlier_removal = 0``: that is
        MATLAB's loop prevention (``braveheart_gui.m:2309-2310``), stopping the
        ``batch_calc`` inside a removal from removing *again* and recursing.

        ``Beats.delete`` accumulates the removed R-peaks into ``QRS_rem_pvc`` /
        ``QRS_rem_outlier``, which the summary figure (G2) later reads.
        """
        assert self._state.ecg_raw is not None  # noqa: S101 - callers guard
        mask = beats.pvc if kind == "pvc" else beats.outlier
        index = np.flatnonzero(mask)
        if index.size == 0:
            return None
        cleaned = beats.delete(index, kind)
        return batch_calc(self._state.ecg_raw, calc_aps, qps, ovrbeats=cleaned)

    def _store_results(
        self,
        batchout: BatchOutput,
        beats: Beats,
        aps: Annoparams,
        qps: Qualparams,
        flags: ModuleFlags,
    ) -> None:
        """Write one analysis pass into ``AppState`` (no signal; callers emit once).

        ``beats`` is passed separately from ``batchout.beats_final`` because Calculate
        carries the PVC/outlier *flags* on it, which ``batch_calc`` itself never sets
        (see :meth:`calculate`).

        Refreshes the displayed signal (``ecg``/``vcg``) from the batchout, as MATLAB
        does (``braveheart_gui.m:857-858``), so the rhythm strip, its fiducial overlays
        and the PVC/outlier glyph y-values all come from the very VCG the beats were
        annotated on — even when filter params changed since Load. It deliberately does
        **not** touch ``lead_ispaced`` or ``hr``: MATLAB never redraws the pacing
        indicator on Calculate and explicitly skips the HR recalc (``:844``), and this
        path bypasses ``_build_aps``, so writing ``lead_ispaced`` here would blank the
        indicator whenever Calculate's aps lacks the CWT flag Load ran with.
        """
        state = self._state
        geh, lead_morph, vcg_morph = module_output(
            batchout.median_12L, batchout.medianvcg1, batchout.medianbeat, aps, flags
        )
        state.ecg = batchout.filtered_ecg
        state.vcg = batchout.filtered_vcg
        state.beats = beats
        # Refresh the R-peaks from the calculated beats so the rhythm-strip stars +
        # fiducial overlays track any outlier/PVC removal (Load's were pre-removal).
        state.qrs = np.asarray(beats.QRS, dtype=np.intp)
        state.medianbeat = batchout.medianbeat
        state.median_vcg = batchout.medianvcg1
        state.median_12l = batchout.median_12L
        state.beatsig_vcg = batchout.beatsig_vcg
        state.correlation_test = batchout.correlation_test
        state.beat_stats = batchout.beat_stats
        state.quality = batchout.quality
        # Stashed for F3's median-mode shift (recomputes Quality without batch_calc).
        state.nqrs_orig = batchout.NQRS_orig
        state.noise = batchout.noise
        state.geh = geh
        state.lead_morph = lead_morph
        state.vcg_morph = vcg_morph
        state.aps = aps
        state.qps = qps
        state.module_flags = flags
        # Retain the whole (post-removal) batchout so Export can rebuild a
        # CLI-identical AnnoResult row and reach the raw signals for the .mat
        # bundle without recomputing (H2). Every result path funnels through here.
        state.batchout = batchout
        self._classify_normal(geh)

    def _classify_normal(self, geh: VCGCalc | None) -> None:
        """Compare the GEH metrics against this patient's normal ranges (D3).

        Ports the head of ``update_gui_values.m``'s arrow pass (``:189-192``): pull the
        demographics off the Utilities widgets, build the per-patient ``NormalVals``,
        and classify ``geh`` against it. ``hr`` is the Load-time ``batchout.hr_orig``
        (MATLAB's ``handles.hr``, ``braveheart_gui.m:3530``) — deliberately *not*
        recomputed here, matching :meth:`_store_results`. Any missing covariate (an
        empty age box, an "N/A" sex, Safe Mode's absent HR) is passed through as
        ``None``, which ``NormalVals`` replaces with its population mean.

        Lives here rather than in the view because it calls the library — the arrows
        themselves are then a pure lookup on ``state.abnormal_vals``.
        """
        state = self._state
        state.demographics = (
            self._demographics_provider()
            if self._demographics_provider is not None
            else Demographics()
        )
        if geh is None:  # the GEH module is off (H3) — nothing to compare
            state.normal_vals = None
            state.abnormal_vals = None
            return
        demo = state.demographics
        nml = NormalVals.from_demographics(
            age=demo.age, male=demo.male, white=demo.white, bmi=demo.bmi, hr=state.hr
        )
        state.normal_vals = nml
        state.abnormal_vals = AbnormalVals.from_vals(geh, nml)

    def speed_trace(self, blank_q_ms: float, blank_t_ms: float) -> VcgSpeed | None:
        """Median-loop speed/accel curves for the VCG-Speed graph (E3, ``speed.py``).

        Returns ``None`` until Calculate has produced a median beat. Recomputes on
        demand so editing the blanking textboxes re-derives the bands and feature
        segments without a full ``batch_calc`` — exactly as ``speed_graph_gui.m``
        re-reads the textboxes each call. The sole library caller for the speed graph
        (the "no computation in ``gui/``" rule): the widget only supplies the two
        blanking values and draws the result.

        ``medianbeat`` fiducials are 0-based (:class:`Beats`); ``vcg_speed`` wants the
        1-based samples ``speed_graph_gui.m`` uses, so ``Q``/``S``/``Tend`` lift +1.
        """
        median_vcg = self._state.median_vcg
        medianbeat = self._state.medianbeat
        if median_vcg is None or medianbeat is None:
            return None
        fids = []
        for name in ("Q", "S", "Tend"):
            arr = np.asarray(getattr(medianbeat, name), dtype=float).ravel()
            if arr.size == 0 or np.isnan(arr[0]):
                return None
            fids.append(int(arr[0]) + 1)  # 0-based Beats -> 1-based vcg_speed
        q, s, tend = fids
        return vcg_speed(
            median_vcg.X,
            median_vcg.Y,
            median_vcg.Z,
            median_vcg.sample_time(),
            q,
            s,
            tend,
            blank_q_ms,
            blank_t_ms,
        )

    def sensitivity_table(self, step: int) -> list[list[float | str]] | None:
        """Fiducial sensitivity ``full_data`` matrix (``sensitivity_analysis_button``).

        Returns ``None`` until Calculate has produced a median beat. Sweeps Q/S/Tend
        over ``±step`` samples through ``build_sensitivity_table`` (= MATLAB
        ``geh_sensitivity``); the window handler writes the CSV. Uses the live widget
        ``Annoparams`` (bare, like ``pull_guiparams`` in the MATLAB callback).
        """
        from braveheart.pipeline.sensitivity import build_sensitivity_table

        median_vcg = self._state.median_vcg
        medianbeat = self._state.medianbeat
        if median_vcg is None or medianbeat is None:
            return None
        return build_sensitivity_table(median_vcg, medianbeat, self._widget_aps(), step)

    # -- diagnostic popups (H1) ------------------------------------------------
    # Each recomputes on demand from already-loaded data, mirroring the MATLAB
    # diagnostic-figure callbacks (which re-run detection/noise tests each open).
    # Like speed_trace, they are the sole library caller for their popup — the widget
    # only draws the returned bundle. All read the *live* widget Annoparams so the
    # figure reflects the current controls (the eye-test: peaks track pkthresh/maxBPM).

    def noise_diagnostics(self) -> NoiseDiagnostics | None:
        """Raw/filtered leads + baseline-wander trend + HF/LF noise for the Noise
        Reduction popup (``noise_reduction_figure.m``). ``None`` until a file is loaded.

        The wander trend is present only when the baseline-wander (highpass) filter is
        on, matching MATLAB's ``if aps.highpass == 1`` guard. Thresholds come from the
        active :class:`Qualparams` (defaults pre-Calculate), as MATLAB reads them from
        ``Qualparams.csv``.
        """
        state = self._state
        ecg_raw = state.ecg_raw
        ecg = state.ecg
        if ecg_raw is None or ecg is None:
            return None
        aps = self._widget_aps()
        qps = state.qps or Qualparams()
        hz = ecg_raw.hz
        hf_thresh = float(qps.hf_noise[0])  # HF flags when SNR < low bound
        lf_thresh = float(qps.lf_noise[1])  # LF flags when wander var >= high bound
        # ECG12.leads is dict[str, NDArray]; the helpers want dict[str, ArrayLike] (dict
        # is invariant), so cast as batch_calc does at its noise_test call.
        leads = cast("dict[str, npt.ArrayLike]", ecg_raw.leads)
        nt = noise_test(
            leads,
            hz,
            hf_thresh,
            lf_thresh,
            wavelet_name_lowpass=aps.wavelet_name_lowpass,
            wavelet_name_highpass=aps.wavelet_name_highpass,
        )
        wander: dict[str, npt.NDArray[np.float64]] | None = None
        if aps.highpass == 1:
            hr = state.hr if state.hr is not None else 60.0  # unused unless level == 0
            wander = baseline_wander_trend(
                leads,
                hz,
                hr,
                aps.wavelet_name_highpass,
                aps.wavelet_level_highpass,
            )
        return NoiseDiagnostics(
            raw={
                n: np.asarray(v, dtype=float).ravel() for n, v in ecg_raw.leads.items()
            },
            filtered={
                n: np.asarray(v, dtype=float).ravel() for n, v in ecg.leads.items()
            },
            wander=wander,
            hz=hz,
            sig_noise_ratio=np.asarray(nt["sig_noise_ratio"], dtype=float),
            hf_noise_matrix=np.asarray(nt["hf_noise_matrix"], dtype=float),
            lf_noise_var=np.asarray(nt["lf_noise_var"], dtype=float),
            lf_noise_matrix=np.asarray(nt["lf_noise_matrix"], dtype=float),
            hf_thresh=hf_thresh,
            lf_thresh=lf_thresh,
        )

    def pacing_detection_diagnostics(self) -> PacingDetectionDiagnostics | None:
        """|Mod-Z| traces + spike bounds for the Pacemaker Spike Detection (Z-cutoff)
        popup — the ``debug`` figure of ``pacer_interpolation_button_Callback``.

        Returns ``None`` unless a signal is loaded and the live params enable CWT spike
        removal (``aps.cwt_spike_removal == 1``). Unlike the interpolation overlay this
        does **not** require interpolation or that pacing was found — MATLAB draws the
        detection figure for every CWT-on Show (its outer ``if`` gate), so the user can
        tune the Z cutoff even on an unpaced ECG.
        """
        state = self._state
        ecg_raw = state.ecg_raw
        if ecg_raw is None:
            return None
        aps = self._widget_aps()
        if aps.cwt_spike_removal != 1:
            return None
        det = pacing_spike_detection_12L(
            cast("dict[str, npt.ArrayLike]", ecg_raw.leads),
            ecg_raw.hz,
            aps.pacer_zcut,
            aps.pacer_zpk,
            aps.pacer_maxscale,
        )
        return PacingDetectionDiagnostics(
            ecg={
                n: np.asarray(v, dtype=float).ravel() for n, v in ecg_raw.leads.items()
            },
            z=det.z,
            starts=det.starts,
            ends=det.ends,
            pacer_zcut=float(aps.pacer_zcut),
            pacer_zpk=float(aps.pacer_zpk),
            pacer_maxscale=int(aps.pacer_maxscale),
            cutfreq=det.cutfreq,
        )

    def pacing_interp_diagnostics(self) -> PacingInterpDiagnostics | None:
        """Pre-spike / post-interpolation / removed-spike leads for the Pacing Spike
        Interpolation popup (``pacer_interpolation_button_Callback``).

        Returns ``None`` unless a signal is loaded and the live params enable both CWT
        spike removal and interpolation (MATLAB's ``aps.cwt_spike_removal == 1`` +
        ``aps.interpolate == 1`` gates), *and* the lead-count gate that ``batch_calc``
        applies (``sum(ispaced) >= pacer_spike_num``) is met with spikes actually found.

        Re-runs the already-golden :func:`find_and_interpolate_pacing_spikes_12L` from
        the raw ECG (as MATLAB re-derives ``ecg_raw_postinterp``/``pacer_spikes`` at
        load) rather than reaching into ``state.batchout`` (which is ``None`` before
        Calculate) — so the figure works right after Load, matching the original.
        """
        state = self._state
        ecg_raw = state.ecg_raw
        if ecg_raw is None:
            return None
        aps = self._widget_aps()
        if aps.cwt_spike_removal != 1 or aps.interpolate != 1:
            return None
        leads = cast("dict[str, npt.ArrayLike]", ecg_raw.leads)
        spikeless, spikes, ispaced = find_and_interpolate_pacing_spikes_12L(
            leads,
            ecg_raw.hz,
            aps.pacer_zcut,
            aps.pacer_zpk,
            aps.pacer_maxscale,
        )
        # Lead-count gate (= batch_calc.py): nothing paced -> nothing to show.
        if (
            spikeless is None
            or spikes is None
            or sum(ispaced.values()) < aps.pacer_spike_num
        ):
            return None
        return PacingInterpDiagnostics(
            prespike={
                n: np.asarray(v, dtype=float).ravel() for n, v in ecg_raw.leads.items()
            },
            postspike={
                n: np.asarray(v, dtype=float).ravel() for n, v in spikeless.items()
            },
            pacer_spikes={
                n: np.asarray(v, dtype=float).ravel() for n, v in spikes.items()
            },
            lead_ispaced=ispaced,
            hz=ecg_raw.hz,
        )

    def threshold_detection(self) -> ThresholdDiagnostics | None:
        """R-peak detection at the current pkthresh/maxBPM for the Threshold popup
        (``threshold_figure_gui.m``). ``None`` until a VCG exists (loaded).

        Runs ``VCG.peaks`` twice — ``pkfilter = 0`` then ``= 1`` — each with optional
        ``remove_pacer_spikes`` pass, plus ``findpeakswavelet`` for the filtered panel's
        wavelet reconstruction (normalised to the raw VM amplitude, as MATLAB).
        """
        state = self._state
        vcg = state.vcg
        if vcg is None:
            return None
        aps = self._widget_aps()
        hz = vcg.hz
        th = int(aps.pkthresh)
        maxbpm = float(aps.maxBPM)
        vm = np.asarray(vcg.VM, dtype=float).ravel()

        aps0 = dataclasses.replace(aps, pkfilter=0)
        if aps0.spike_removal:
            spikeless, _ = vcg.remove_pacer_spikes(vcg.peaks(aps0), aps0)
            locs = spikeless.peaks(aps0)
        else:
            locs = vcg.peaks(aps0)

        aps1 = dataclasses.replace(aps, pkfilter=1)
        if aps1.spike_removal:
            spikeless_f, _ = vcg.remove_pacer_spikes(vcg.peaks(aps1), aps1)
            locs_filt = spikeless_f.peaks(aps1)
            vm_source = spikeless_f.VM
        else:
            locs_filt = vcg.peaks(aps1)
            vm_source = vcg.VM

        _, qrs_filt_raw, vm_filt = findpeakswavelet(vm_source, maxbpm, hz, th, "sym4")
        vm_filt = np.asarray(vm_filt, dtype=float).ravel()
        vmax_filt = float(np.max(vm_filt)) if vm_filt.size else 0.0
        if vmax_filt != 0.0:
            vm_filt = vm_filt * (float(np.max(vm)) / vmax_filt)

        return ThresholdDiagnostics(
            vm=vm,
            vm_filt=vm_filt,
            locs=np.asarray(locs, dtype=np.intp),
            locs_filt=np.asarray(locs_filt, dtype=np.intp),
            qrs_filt_raw=np.asarray(qrs_filt_raw, dtype=np.intp),
            d=int(matlab_round(hz * 60.0 / maxbpm)),
            thresh=_percentile_line(np.abs(vm), th),
            thresh_filt=_percentile_line(np.abs(vm_filt), th),
            pkthresh=th,
            maxbpm=maxbpm,
        )

    def outlier_diagnostics(self) -> OutlierDiagnostics | None:
        """Per-beat interval/area outlier flags + values for the Outlier popup
        (``outlier_figure.m``). ``None`` until Calculate has produced beats.

        Calls the golden ``find_outliers`` for the ``6 x N`` flag matrix; the interval
        arrays are sample differences and ``area`` is ``round(trapz(VM[Q:Tend]))`` per
        beat (the numbers over the bars) — recomputed here exactly as the MATLAB figure
        does, so nothing is computed in the widget.
        """
        state = self._state
        beats = state.beats
        vcg = state.vcg
        if beats is None or vcg is None:
            return None
        cutpt = float(self._widget_aps().modz_cutoff)
        vm = np.asarray(vcg.VM, dtype=float).ravel()
        matrix, _ = find_outliers(beats.beatmatrix(), vm, cutpt)
        q = np.asarray(beats.Q, dtype=float).ravel()
        qrs = np.asarray(beats.QRS, dtype=float).ravel()
        s = np.asarray(beats.S, dtype=float).ravel()
        tend = np.asarray(beats.Tend, dtype=float).ravel()
        area = np.array([_beat_area(vm, q[i], tend[i]) for i in range(q.size)])
        return OutlierDiagnostics(
            outlier_matrix=np.asarray(matrix, dtype=int),
            qr=qrs - q,
            rs=s - qrs,
            jt=tend - s,
            rt=tend - qrs,
            qt=tend - q,
            area=area,
            cutpt=cutpt,
        )

    def offset_diagnostics(self) -> OffsetDiagnostics | None:
        """Raw vs. baseline-corrected 12-lead + VCG traces for the Offsets popup
        (``median_offset_measure_GUI.m``). ``None`` until a file is loaded.

        The uncorrected VCG is re-derived from ``ecg_raw`` via the golden
        ``VCG.from_ecg`` (the one recompute the MATLAB figure does); the corrected
        ``ecg`` / ``vcg`` come straight from state.
        """
        state = self._state
        ecg_raw = state.ecg_raw
        ecg = state.ecg
        vcg = state.vcg
        if ecg_raw is None or ecg is None or vcg is None:
            return None
        aps = self._widget_aps()
        vcg_noshift = VCG.from_ecg(ecg_raw, aps)
        return OffsetDiagnostics(
            raw_12l={
                n: np.asarray(v, dtype=float).ravel() for n, v in ecg_raw.leads.items()
            },
            corr_12l={
                n: np.asarray(v, dtype=float).ravel() for n, v in ecg.leads.items()
            },
            raw_vcg={
                "X": np.asarray(vcg_noshift.X, dtype=float).ravel(),
                "Y": np.asarray(vcg_noshift.Y, dtype=float).ravel(),
                "Z": np.asarray(vcg_noshift.Z, dtype=float).ravel(),
                "VM": np.asarray(vcg_noshift.VM, dtype=float).ravel(),
            },
            corr_vcg={
                "X": np.asarray(vcg.X, dtype=float).ravel(),
                "Y": np.asarray(vcg.Y, dtype=float).ravel(),
                "Z": np.asarray(vcg.Z, dtype=float).ravel(),
                "VM": np.asarray(vcg.VM, dtype=float).ravel(),
            },
            hz=ecg_raw.hz,
            baseline_on=bool(aps.baseline_correct_flag),
        )

    def xyz_stats_diagnostics(self, lead: str) -> XyzStatsDiagnostics | None:
        """Per-beat SVG/SAI/QRS-dur/QT + median-beat overlay for the X/Y/Z Stats popup
        (``xyz_stats.m``), for one of ``"X"``/``"Y"``/``"Z"``. ``None`` until Calculate.

        Per-beat SVG/SAI come from golden :func:`~braveheart.metrics.xyz_beat_stats`;
        the durations are trivial ``sample_time`` × fiducial differences. The overlay
        reads the already-computed median VCG / constituent beats / correlation.
        """
        state = self._state
        beats = state.beats
        vcg = state.vcg
        median_vcg = state.median_vcg
        beatsig = state.beatsig_vcg
        medianbeat = state.medianbeat
        corr = state.correlation_test
        if (
            beats is None
            or vcg is None
            or median_vcg is None
            or beatsig is None
            or medianbeat is None
            or corr is None
        ):
            return None
        sample_time = 1000.0 / vcg.hz
        aps = self._widget_aps()
        stats = xyz_beat_stats(vcg, beats, sample_time, aps.baseline_flag)
        idx = {"X": 0, "Y": 1, "Z": 2}[lead]
        svg = (stats.svg_x, stats.svg_y, stats.svg_z)[idx]
        sai = (stats.sai_x, stats.sai_y, stats.sai_z)[idx]
        s = np.asarray(beats.S, dtype=float).ravel()
        q = np.asarray(beats.Q, dtype=float).ravel()
        tend = np.asarray(beats.Tend, dtype=float).ravel()
        return XyzStatsDiagnostics(
            lead=lead,
            svg=svg,
            sai=sai,
            qrs_dur=sample_time * (s - q),
            qt_int=sample_time * (tend - q),
            median_trace=np.asarray(getattr(median_vcg, lead), dtype=float).ravel(),
            beat_traces=np.atleast_2d(np.asarray(getattr(beatsig, lead), dtype=float)),
            q=int(np.asarray(medianbeat.Q).ravel()[0]),
            s=int(np.asarray(medianbeat.S).ravel()[0]),
            tend=int(np.asarray(medianbeat.Tend).ravel()[0]),
            xcorr=float(getattr(corr, lead.lower())),
        )

    def pvc_diagnostics(self) -> PvcDiagnostics | None:
        """Per-lead PVC cross-correlation / RMSE reference rows + markers for the PVC
        Data popup (``pvc_data_visualization.m``). ``None`` until Calculate.

        Re-runs the golden ``com_or_rpeak`` + ``pvc_stats`` per X/Y/Z lead (exactly as
        ``Beats.find_pvcs`` does, but keeping the N×N matrices the figure displays),
        then forms the ≥2-of-3-lead consensus.
        """
        state = self._state
        beats = state.beats
        vcg = state.vcg
        if beats is None or vcg is None:
            return None
        aps = self._widget_aps()
        r = com_or_rpeak(
            beats.QRS, vcg.VM, vcg.hz,
            align_flag=aps.align_flag, cov_thresh=aps.cov_thresh,
            cov_mf_samp=aps.cov_mf_samp(vcg.hz),
        )  # fmt: skip
        bm = np.column_stack([beats.Q, r, beats.S, beats.Tend])
        n = int(beats.length())
        lead_stats: list[PvcLeadStats] = []
        votes = np.zeros(n, dtype=int)
        for name, sig in (("X", vcg.X), ("Y", vcg.Y), ("Z", vcg.Z)):
            ps = pvc_stats(aps.pvcthresh, aps.rmse_pvcthresh, aps.keep_pvc, bm, sig)
            votes += np.asarray(ps.pvc_marker, dtype=int)
            ref = int(ps.max_index) if ps.max_index is not None else 0
            corr_mat = np.asarray(ps.norm_corr_matrix, dtype=float)
            rmse_mat = np.asarray(ps.rmse_matrix, dtype=float)
            corr_row = corr_mat[ref] if corr_mat.size else np.zeros(n)
            rmse_row = rmse_mat[ref] if rmse_mat.size else np.zeros(n)
            lead_stats.append(
                PvcLeadStats(
                    name=name,
                    ind=ref + 1,
                    corr_row=np.asarray(corr_row, dtype=float).ravel(),
                    rmse_row=np.asarray(rmse_row, dtype=float).ravel(),
                    marker=np.asarray(ps.pvc_marker, dtype=float).ravel(),
                )
            )
        final = (votes >= 2).astype(float)
        return PvcDiagnostics(
            leads=tuple(lead_stats),
            final=final,
            corr_thresh=float(aps.pvcthresh),
            rmse_thresh=float(aps.rmse_pvcthresh),
            n_beats=n,
        )

    def calculate(self) -> None:
        """Run the full analysis on the loaded ECG — MATLAB ``calculate_Callback``.

        The order is load-bearing, and it is *not* the CLI's
        (``braveheart_gui.m:821-913``):

        1. Run ``batch_calc`` with PVC/outlier removal **forced off** on a copy —
           MATLAB zeroes both flags for this run "to avoid endless outlier and PVC
           deletion issue due to more freedom with the GUI" (``:821-831``). So this
           pass annotates *every* beat and removes none.
        2. **Flag** (not remove) the PVCs and outliers on that full beat set, via
           ``find_outliers`` / ``find_pvcs`` with the *true* widget aps (``:889-893``).
           This is the only place the ``pvc``/``outlier`` masks are ever populated —
           the beat list's ``**``/``#`` column and the rhythm strip's circle/triangle
           glyphs read them, so a pass that lets ``batch_calc`` do its own removal (as
           D1 did) leaves them permanently empty.
        3. If the Section-9 **Auto** boxes are checked — they *are* ``aps.pvc_removal``
           / ``aps.outlier_removal`` (``pull_guiparams.m:37-38``) — remove the flagged
           beats, PVCs first (``:904``) then outliers (``:910``), each recomputing
           every metric off the cleaned beat set.

        With the Auto boxes at their defaults (both on) this converges exactly on
        ``batch_calc``'s own internal removal, so the numeric oracle holds: the GUI
        shows what ``braveheart analyze`` prints. Unchecking them keeps the flagged
        beats visible and armed for the Remove buttons (:meth:`remove_pvcs` /
        :meth:`remove_outliers`).

        A no-op with no signal if no ECG is loaded (the button is meaningless pre-Load).
        """
        state = self._state
        if state.ecg_raw is None:
            return
        aps = self._widget_aps()
        try:
            qps = Qualparams()
            flags = (  # Utilities module checkboxes (H3); default all-on = CLI default
                self._module_flags_provider()
                if self._module_flags_provider is not None
                else ModuleFlags()
            )
            calc_aps = dataclasses.replace(aps, pvc_removal=0, outlier_removal=0)

            batchout = batch_calc(state.ecg_raw, calc_aps, qps)
            # Flag on the full beat set. MATLAB's order (outliers, then PVCs) is
            # preserved though the two are independent — each reads only Q/QRS/S/Tend.
            beats = batchout.beats_final.find_outliers(
                batchout.filtered_vcg, aps
            ).find_pvcs(batchout.filtered_vcg, aps)

            for kind, removal in (
                ("pvc", aps.pvc_removal),
                ("outlier", aps.outlier_removal),
            ):
                if not removal:
                    continue
                removed = self._apply_removal(beats, kind, calc_aps, qps)
                if removed is not None:
                    batchout, beats = removed, removed.beats_final

            self._store_results(batchout, beats, aps, qps, flags)
        except Exception as exc:  # noqa: BLE001 - log then re-raise, never swallow
            self._log_error(aps, exc)
            raise
        self.state_changed.emit()

    def remove_pvcs(self) -> None:
        """Remove the beats flagged as PVCs — MATLAB ``pvc_button_Callback``."""
        self._remove_flagged("pvc")

    def remove_outliers(self) -> None:
        """Remove the beats flagged as outliers — MATLAB ``remove_outliers_button``."""
        self._remove_flagged("outlier")

    def _remove_flagged(self, kind: str) -> None:
        """Shared body of the two Section-9 Remove buttons.

        Only meaningful once Calculate has flagged beats (with the matching Auto box
        *off* — otherwise Calculate already removed them and nothing is flagged). Pulls
        the widget params fresh, as MATLAB's removal callbacks do. A no-op that emits
        **no** signal when there is nothing to remove, so a second click is inert.

        ``Beats.delete`` accumulates the removed R-peaks into ``QRS_rem_pvc`` /
        ``QRS_rem_outlier`` (preserved through the ``ovrbeats`` round-trip in
        ``batch_calc``), so removing PVCs then outliers accumulates both into
        ``state.beats`` for the summary figure (G2) to read.

        MATLAB's ``used_outlieremoval`` / ``used_pvcremoval`` / ``num_*emoved`` handles
        and the removal callbacks' ``success_txt`` interaction are deliberately **not**
        ported: the first three are write-only/dead in MATLAB, and ``success_txt`` is
        the *export*-success indicator (cleared here only so a stale "exported" flag
        doesn't linger) — that belongs to the export stage (H2), not F4.
        """
        state = self._state
        if state.beats is None or state.ecg_raw is None:
            return
        aps = self._widget_aps()
        qps = Qualparams()
        flags = state.module_flags or ModuleFlags()
        calc_aps = dataclasses.replace(aps, pvc_removal=0, outlier_removal=0)
        removed = self._apply_removal(state.beats, kind, calc_aps, qps)
        if removed is None:
            return
        # Stale-selection guard: the prior selection may point past the now-shorter
        # beat list. MATLAB resets to the first beat (active_beat_number = 1,
        # remove_outliers_GUI.m:70 / remove_pvcs_GUI.m:67); refresh_beats then lands
        # the list row + highlight + textbox on it.
        state.selection = 0
        self._store_results(removed, removed.beats_final, aps, qps, flags)
        self.state_changed.emit()

    # -- manual beat editing (F2) ----------------------------------------------

    def _recompute_ovrbeats(self, beats: Beats, *, reflag: bool) -> None:
        """Recompute every metric off a manually-edited beat set and emit once.

        Ports the shared tail of the delete/add/update button wrappers
        (``braveheart_gui.m:1250-1475``) and ``import_fidpts_button_Callback``: run
        ``batch_calc`` with the edited ``beats`` as ``ovrbeats`` (so it re-derives the
        median beat + every module off exactly these beats, skipping auto detection)
        and with removal forced off — MATLAB's loop prevention (``:1274-1276``), so the
        internal ``batch_calc`` cannot delete again.

        ``reflag`` re-runs ``find_outliers``/``find_pvcs`` on the result so the beat
        list's ``**``/``#`` column and the rhythm-strip glyphs track the edit (the
        Section-8 edit buttons, = the inner ``*_beat_GUI.m`` re-flag). Import passes
        ``reflag=False``: ``import_fidpts`` sets the beats verbatim and never flags.
        """
        state = self._state
        assert state.ecg_raw is not None  # noqa: S101 - callers guard (beats ⇒ loaded)
        aps = self._widget_aps()
        qps = Qualparams()
        flags = state.module_flags or ModuleFlags()
        calc_aps = dataclasses.replace(aps, pvc_removal=0, outlier_removal=0)
        batchout = batch_calc(state.ecg_raw, calc_aps, qps, ovrbeats=beats)
        final = batchout.beats_final
        if reflag:
            final = final.find_outliers(batchout.filtered_vcg, aps).find_pvcs(
                batchout.filtered_vcg, aps
            )
        self._store_results(batchout, final, aps, qps, flags)
        self.state_changed.emit()

    def delete_beat(self) -> None:
        """Delete the selected beat and recompute — MATLAB ``remove_selectbeat_button``.

        A no-op (no signal) with no beats or only one left: MATLAB's
        ``if length(handles.beats.Q) > 1`` guard (``braveheart_gui.m:1251``) keeps at
        least one beat, and ``Beats.delete`` would refuse to empty the set anyway. The
        removed R-peak is logged into ``QRS_rem_manual`` (the default flag), which the
        summary figure (G2) later reads.

        Reproduces the stale-selection guard: after the delete the previously-selected
        index may point past the shorter list, so it is clamped into range (MATLAB's
        ``active_beat_number`` reset, ``remove_outliers_GUI.m:70``).
        """
        state = self._state
        beats = state.beats
        if beats is None or beats.length() <= 1:
            return
        sel = max(0, min(state.selection or 0, beats.length() - 1))
        edited = beats.delete(sel)
        state.selection = min(sel, edited.length() - 1)
        self._recompute_ovrbeats(edited, reflag=True)

    def add_beat(self, newbeat: npt.ArrayLike) -> None:
        """Append a beat ``[Q QRS S Tend]`` (0-based) and recompute — ``add_beat_GUI``.

        ``newbeat`` is the four 0-based fiducial samples the view parsed from the
        Beat-Selection textbox. ``Beats.add`` appends it at the end (T-peak 0) **without
        sorting** — MATLAB does the same (``Beats.m:306``), so a beat entered out of
        temporal order stays last in the list. A no-op with no beats (the button is
        meaningless before Calculate). The selection is left where it was (MATLAB keeps
        ``active_beat_number``).
        """
        beats = self._state.beats
        if beats is None:
            return
        self._recompute_ovrbeats(beats.add(newbeat), reflag=True)

    def update_beat(self, newbeat: npt.ArrayLike) -> None:
        """Overwrite the selected beat's ``[Q QRS S Tend]`` — ``update_select_beat``.

        ``newbeat`` is the four 0-based fiducials from the textbox; ``Beats.change``
        writes them into the selected beat, leaving its T-peak untouched. A no-op with
        no beats or no selection.
        """
        state = self._state
        beats = state.beats
        if beats is None or state.selection is None:
            return
        self._recompute_ovrbeats(beats.change(state.selection, newbeat), reflag=True)

    def read_anno(self, path: str) -> tuple[Annoparams, Beats | None]:
        """Parse an ``.anno`` sidecar → ``(aps, beats)`` — the Import file half.

        Wraps ``Annoparams.from_file`` (the only library call, kept out of the widgets)
        and forces ``outlier_removal = pvc_removal = 0`` on the returned params: the
        beats are a manual annotation, so auto removal is disabled
        (``braveheart_gui.m:2640-2643``). The caller pushes ``aps`` onto the widgets and
        then hands ``beats`` to :meth:`set_manual_beats`.
        """
        aps, beats = Annoparams.from_file(path)
        aps.outlier_removal = 0
        aps.pvc_removal = 0
        return aps, beats

    def set_manual_beats(self, beats: Beats | None) -> None:
        """Adopt imported beats and recompute — the Import recompute half.

        Ports the tail of ``import_fidpts_button_Callback``: with beats present, run the
        same ``ovrbeats`` recompute as an Add (but ``reflag=False`` — import does not
        flag). With no beats (a params-only ``.anno``) or nothing loaded, drop the stale
        results and emit, matching MATLAB's clear-then-return.

        Must be called *after* the file's params are pushed onto the widgets: the
        recompute reads them back through the C1 ``_widget_aps`` provider, exactly as
        MATLAB's ``push_guiparams`` precedes the ``batch_calc``.
        """
        state = self._state
        if beats is None or state.ecg_raw is None:
            self._clear_results()
            self.state_changed.emit()
            return
        self._recompute_ovrbeats(beats, reflag=False)

    # -- shift fiducials (F3) ---------------------------------------------------

    def shift_fiducial(self, pt: str, shift: int, *, median: bool) -> None:
        """Shift one fiducial — ``shift_annotations_GUI.m`` + its wrapper.

        ``pt`` is the internal fiducial name, **not** the button label: ``"Q"``
        (Qon), ``"R"`` (R-peak/QRS), ``"S"`` (Qoff), ``"Tend"`` (Toff) — the
        load-bearing Qoff→``S`` / Toff→``Tend`` mapping. A no-op (no signal) before
        Calculate, on a zero/unknown shift, or when the target beat is missing.

        - ``median=False`` (individual): shift every beat's chosen fiducial, then
          reuse the F2 ``_recompute_ovrbeats`` path — ``batch_calc`` re-averages the
          median off the shifted beats and outliers/PVCs are re-flagged
          (``braveheart_gui.m:4679-4713``).
        - ``median=True``: shift only the ``medianbeat`` fiducial, recompute its
          T-peak via :func:`twave_values`, then recompute the median-only metrics
          **without** re-averaging (``:4650-4677``) — the manual median edit is kept.
        """
        state = self._state
        method = _SHIFT_METHOD.get(pt)
        if method is None or shift == 0:
            return
        if median:
            mb = state.medianbeat
            if mb is None or state.median_vcg is None:
                return
            mb = getattr(mb, method)(shift)
            # Recompute the T-peak on the median VM. twave_values is 1-based and
            # Beats fiducials are 0-based, so lift +1 in and -1 out; the offsets
            # cancel in the additive delta, matching MATLAB exactly. A collapsed
            # (<3-sample) T window raises here (unlike MATLAB's NaN) — leave T as-is.
            q, s, tend = float(mb.Q[0]), float(mb.S[0]), float(mb.Tend[0])
            try:
                _, new_t = twave_values(
                    state.median_vcg.VM,
                    state.median_vcg.hz,
                    [q + 1.0, 0.0, s + 1.0, tend + 1.0],
                    0.0,
                )
            except ValueError:
                new_t = float("nan")
            if not np.isnan(new_t):
                delta = (new_t - 1.0) - float(mb.T[0])
                if delta != 0:
                    mb = mb.shift_t(delta)
            state.medianbeat = mb
            self._recompute_median_metrics()
            self.state_changed.emit()
        else:
            beats = state.beats
            if beats is None:
                return
            self._recompute_ovrbeats(getattr(beats, method)(shift), reflag=True)

    def _recompute_median_metrics(self) -> None:
        """Recompute the median-only metrics after a median-mode shift (no signal).

        Mirrors the median branch of ``shift_annotations`` (``:4650-4677``): the
        median VCG/beatsig are untouched (no re-averaging, no ``batch_calc``), so only
        the correlation test, the metric modules, and Quality are re-derived off the
        edited ``medianbeat``; ``beats``/``beat_stats``/``qrs`` stay as they were.
        """
        state = self._state
        mb = state.medianbeat
        assert mb is not None  # noqa: S101 - shift_fiducial guards median presence
        assert state.median_vcg is not None  # noqa: S101
        assert state.median_12l is not None  # noqa: S101
        assert state.beatsig_vcg is not None  # noqa: S101
        assert state.ecg_raw is not None and state.beats is not None  # noqa: S101
        # Stashed by _store_results at Calculate; median shift is unreachable before.
        assert state.nqrs_orig is not None and state.noise is not None  # noqa: S101
        assert state.hr is not None  # noqa: S101
        aps = self._widget_aps()
        calc_aps = dataclasses.replace(aps, pvc_removal=0, outlier_removal=0)
        qps = state.qps or Qualparams()
        flags = state.module_flags or ModuleFlags()
        bs = state.beatsig_vcg
        corr = median_fit(
            {"X": bs.X, "Y": bs.Y, "Z": bs.Z},
            float(mb.Q[0]),
            float(mb.S[0]),
            float(mb.Tend[0]),
        )
        geh, lead_morph, vcg_morph = module_output(
            state.median_12l, state.median_vcg, mb, calc_aps, flags
        )
        quality = Quality.from_beats(
            state.median_vcg,
            state.ecg_raw,
            state.beats,
            mb,
            state.hr,
            state.nqrs_orig,
            corr,
            state.noise,
            calc_aps,
            qps,
        )
        state.correlation_test = corr
        state.geh = geh
        state.lead_morph = lead_morph
        state.vcg_morph = vcg_morph
        state.quality = quality
        state.aps = aps
        self._classify_normal(geh)

    # -- export (H2) ------------------------------------------------------------

    def _export_batchout(self) -> BatchOutput | None:
        """The retained batchout overlaid with the current (edited) result objects.

        Export must serialize exactly what the panels show. Every edit path
        (removals, add/delete, individual + median shift) updates the ``AppState``
        result fields but does not always refresh the stored ``batchout``; overlaying
        them here keeps the exported row/bundle consistent with the display — and for
        a plain Calculate the overlay is a numeric no-op, so the results CSV stays
        byte-identical to ``braveheart analyze`` (the §6 oracle). ``None`` before
        Calculate.
        """
        state = self._state
        bo = state.batchout
        if bo is None or state.beats is None:
            return None
        # is_calculated implies these were set alongside beats (and refreshed by
        # every edit path); assert for the type-checker.
        assert state.quality is not None  # noqa: S101
        assert state.correlation_test is not None  # noqa: S101
        assert state.beat_stats is not None  # noqa: S101
        return dataclasses.replace(
            bo,
            beats_final=state.beats,
            quality=state.quality,
            correlation_test=state.correlation_test,
            beat_stats=state.beat_stats,
        )

    def export_results(
        self, path: str | Path, *, fmt: str, note: str, now: datetime | None = None
    ) -> None:
        """Append the results row to ``path`` — ``export_button_Callback``.

        Builds the ``AnnoResult`` exactly as ``cli._run_analyze`` does, so the CSV is
        byte-identical to ``braveheart analyze`` for the same file + params, then
        appends it: a new file gets the header, an existing one only the data row (no
        duplicate header). ``fmt`` is ``".csv"`` or ``".xlsx"``; an empty ``note``
        becomes ``"."`` (MATLAB parity). No-op before Calculate.
        """
        state = self._state
        bo = self._export_batchout()
        if bo is None or state.aps is None or state.ecg_raw is None:
            return
        assert state.geh is not None and state.lead_morph is not None  # noqa: S101
        assert state.vcg_morph is not None and state.filename is not None  # noqa: S101
        ar = AnnoResult.from_result(
            filename=Path(state.filename).name,
            note=note or ".",
            source=state.ecg_format or "auto",
            aps=state.aps,
            ecg_raw=state.ecg_raw,
            batchout=bo,
            geh=state.geh,
            lead_morph=state.lead_morph,
            vcg_morph=state.vcg_morph,
            now=now,
        )
        header, rows = export_table([ar])
        if fmt == ".xlsx":
            append_processed_xlsx(path, header, rows)
        else:
            append_processed(path, header, rows)

    def export_signals_mat(self, path: str | Path, *, note: str = "") -> Path | None:
        """Write the ``_data.mat`` bundle to ``path`` — ``export_mat_data_button``.

        Returns the written path, or ``None`` (no-op) before Calculate.
        """
        state = self._state
        bo = self._export_batchout()
        if bo is None or state.beats is None or state.aps is None:
            return None
        assert state.geh is not None and state.lead_morph is not None  # noqa: S101
        assert state.vcg_morph is not None and state.filename is not None  # noqa: S101
        return _write_data_bundle(
            bo,
            beats=state.beats,
            geh=state.geh,
            lead_morph=state.lead_morph,
            vcg_morph=state.vcg_morph,
            aps=state.aps,
            filename=Path(state.filename).name,
            note=note,
            source=state.ecg_format or "auto",
            path=path,
        )

    def export_xyz_beats(self, path: str | Path) -> tuple[Path, Path] | None:
        """Write ``<path>.mat`` + ``.csv`` (full VCG) — Section-2 waveform export."""
        state = self._state
        if state.vcg is None:
            return None
        return _write_xyz_beats(state.vcg, path)

    def export_xyz_medians(self, path: str | Path) -> tuple[Path, Path] | None:
        """Write ``<path>.mat`` + ``.csv`` (medians) — Section-4 waveform export."""
        state = self._state
        if (
            state.median_12l is None
            or state.median_vcg is None
            or state.medianbeat is None
        ):
            return None
        return _write_medians(
            state.median_12l, state.median_vcg, state.medianbeat, path
        )

    def export_anno(self, path: str | Path, *, include_beats: bool) -> None:
        """Write ``<stem>.anno`` — ``export_csv_button_Callback``.

        With ``include_beats`` the beat fiducial matrix precedes the Annoparams rows
        (``Annoparams.to_file(path, beats=...)``); otherwise params only. No-op
        before Calculate (no ``aps``).
        """
        state = self._state
        if state.aps is None:
            return
        state.aps.to_file(path, beats=state.beats if include_beats else None)

    # -- convert / split (H5) --------------------------------------------------

    def convert_current_file(self, path: str | Path) -> Path | None:
        """Write the loaded raw ECG to ``path`` as unformatted text — Convert "This
        File" (``convert_format_button_Callback``, single-file branch). No-op (``None``)
        if nothing is loaded.
        """
        ecg_raw = self._state.ecg_raw
        if ecg_raw is None:
            return None
        return write_unformatted(ecg_raw, path)

    def convert_folder(
        self,
        folder: str | Path,
        fmt: str,
        *,
        progress: Callable[[int, int, str], None] | None = None,
    ) -> tuple[int, int]:
        """Convert every ``fmt`` ECG in ``folder`` to unformatted ``.txt`` — Convert
        "Directory of Files" (= ``batch_convert``). Returns ``(num_converted,
        num_errors)``. The sole library call is
        :func:`~braveheart.pipeline.convert_folder`.
        """
        return convert_folder(folder, format=fmt, progress=progress)

    def split_current_file(self, cutpt: int) -> tuple[Path, Path] | None:
        """Split the loaded raw ECG at 1-based sample ``cutpt`` — ECG Splitter
        (``launch_ecgsplit_button_Callback``).

        Writes the two halves next to the source as ``<stem>_split_1.txt`` /
        ``_split_2.txt`` (unformatted) and returns their paths. Returns ``None`` when
        nothing is loaded or ``cutpt`` is out of bounds (``1 < cutpt < length-1``,
        ``braveheart_gui.m:3892``). ``ECG12.split`` matches MATLAB's 1-based
        ``x(1:cutpt)`` for the same value, so ``cutpt`` passes straight through.
        """
        state = self._state
        ecg_raw = state.ecg_raw
        if ecg_raw is None or state.filename is None:
            return None
        if not (1 < cutpt < ecg_raw.length() - 1):
            return None
        ecg1, ecg2 = ecg_raw.split(cutpt)
        stem = Path(state.filename)
        out1 = stem.with_name(f"{stem.stem}_split_1.txt")
        out2 = stem.with_name(f"{stem.stem}_split_2.txt")
        return write_unformatted(ecg1, out1), write_unformatted(ecg2, out2)


_SHIFT_METHOD = {"Q": "shift_q", "R": "shift_r", "S": "shift_s", "Tend": "shift_tend"}


__all__ = ["Controller"]
