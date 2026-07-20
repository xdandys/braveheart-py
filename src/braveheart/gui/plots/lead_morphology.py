"""Lead Morphology pop-out figures (``PORTING-GUI.md`` G4).

Port of ``view_lead_morph_fig.m``, launched by the Section-5 **Lead Morphology**
button (the one selector that pops out figures instead of switching the center
stack). MATLAB's single function opens four windows; this module supplies the three
*plots* (the values table is a Qt dialog — see
:mod:`braveheart.gui.dialogs.lead_morph_table`):

* :class:`LeadMorphologyCanvas` — a 4×4 grid of the 16 median-beat lead traces, each
  with R/S dashed amplitude lines, an R↔S "Δ" bar, a T-peak marker, fiducial dots, and
  a *Fixed Y Axes* right-click toggle (``LM_scale_y``).
* :class:`SuperimposedLeadsCanvas` — all 16 median leads overlaid on one axis.
* :class:`FrontalAxisCanvas` — the polar QRS frontal-axis plot with the normal-axis
  band and a Normal/Left/Right/Extreme deviation title.

Pure view logic — every value is read from already-golden ``AppState`` data
(``lead_morph`` amplitudes, ``median_12l`` / ``median_vcg`` signals, ``medianbeat``
fiducials); nothing is recomputed. The only arithmetic is view-layer (ms↔sample T-peak
conversion, ±autoscale, the deviation string). Each canvas is a *direct* ``MplCanvas``
subclass (like :class:`~braveheart.gui.plots.summary.SummaryCanvas`) and inherits the
right-click Save-.png / Pop-Out contract.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import TYPE_CHECKING, cast

import numpy as np
from PySide6.QtGui import QAction

from braveheart.gui.plots._fiducials import fiducial as _fiducial
from braveheart.gui.plots.mpl_canvas import MplCanvas
from braveheart.gui.readouts import format_matlab

if TYPE_CHECKING:
    import numpy.typing as npt
    from matplotlib.axes import Axes
    from matplotlib.projections.polar import PolarAxes
    from PySide6.QtWidgets import QMenu

    from braveheart.gui.state import AppState
    from braveheart.gui.theme import Palette

# The 12 ECG panels: (ECG12 attribute / subplot title, LeadMorphology field prefix).
# The morph prefixes L1/L2/L3 map to ECG12 leads I/II/III (Lead_Morphology.m stores
# them renamed); the augmented order is avF, avL, avR (== the MATLAB `lead` list, NOT
# the port's ECG12 field order avR/avF/avL — every access here is by name, not index).
_GRID_12L: tuple[tuple[str, str], ...] = (
    ("I", "L1"), ("II", "L2"), ("III", "L3"),
    ("avF", "avF"), ("avL", "avL"), ("avR", "avR"),
    ("V1", "V1"), ("V2", "V2"), ("V3", "V3"),
    ("V4", "V4"), ("V5", "V5"), ("V6", "V6"),
)  # fmt: skip
# The 4 VCG panels (attribute == prefix == title).
_GRID_VCG: tuple[str, ...] = ("X", "Y", "Z", "VM")

# Line widths (view_lead_morph_fig.m): trace 1.5, superimposed medians 1.2 / VM 1.5.
_TRACE_LW = 1.5
_SUPER_LW = 1.2
_SUPER_VM_LW = 1.5
# Right-margin room for the R/S/Δ/T text (MATLAB xlim = [0 len+125]).
_XPAD = 125
_RS_BAR_X = 5  # RS delta bar at x = len + 5
_TEXT_X = 10  # R/S/Δ text at x = len + 10
_TEXT_FONT = 9

# Theme-invariant colors hardcoded in view_lead_morph_fig.m (like polar_svg.py). The
# MATLAB-black reference rays follow the theme foreground instead so they stay visible
# in dark mode (§4 deviation, matching G3's normal_range/polar figures).
_BAND_YELLOW = (1.0, 1.0, 0.82)  # normal-axis sector
_GRAY_RAY = (0.9216, 0.9216, 0.9216)  # -30/0/30/60° reference spokes
_BLUE_RAY = (0.0, 0.4470, 0.7410)  # +90°/-30° normal-range bounds
_RED = (1.0, 0.0, 0.0)  # QRS-axis needle
_ZERO_GREEN = (0.0, 0.6, 0.0)  # superimposed zero line


def _style_axis(ax: Axes, fg: tuple[float, float, float]) -> None:
    """Recolor spines + ticks + tick labels to the theme foreground."""
    for spine in ax.spines.values():
        spine.set_color(fg)
    ax.tick_params(axis="both", which="both", colors=fg)


def _auto_ylim(
    r: float, s: float, tmax: float, sig: npt.NDArray[np.float64]
) -> tuple[float, float]:
    """Per-lead dynamic y-limits (view_lead_morph_fig.m:136-142).

    ``scale = |max(R, T)| + |min(S, T)|``; the window is ``[min(S,T) - 0.2·scale,
    max(R,T) + 0.2·scale]``. An all-NaN lead falls back to ``[-1, 1]`` (MATLAB's guard
    against an empty ``ylim``).
    """
    if sig.size == 0 or bool(np.all(np.isnan(sig))):
        return (-1.0, 1.0)
    hi_src = np.array([r, tmax], dtype=float)
    lo_src = np.array([s, tmax], dtype=float)
    if bool(np.all(np.isnan(hi_src))) or bool(np.all(np.isnan(lo_src))):
        return (-1.0, 1.0)
    top = float(np.nanmax(hi_src))
    bot = float(np.nanmin(lo_src))
    scale = abs(top) + abs(bot)
    return (bot - 0.2 * scale, top + 0.2 * scale)


class _LeadPanel:
    """One panel's already-resolved data (signal + amplitudes + fiducials)."""

    __slots__ = ("title", "sig", "r", "s", "rs", "tmax", "tloc")

    def __init__(
        self,
        title: str,
        sig: npt.NDArray[np.float64],
        r: float,
        s: float,
        rs: float,
        tmax: float,
        tloc: int,
    ) -> None:
        self.title = title
        self.sig = sig
        self.r = r
        self.s = s
        self.rs = rs
        self.tmax = tmax
        self.tloc = tloc


class LeadMorphologyCanvas(MplCanvas):
    """The 4×4 Median Beat Morphology grid. Blank until Calculate has run."""

    _WINDOW_SIZE = (1600, 1000)
    _fixed_y: bool = False  # class default; instances/twins may override

    # -- chart contract / window -----------------------------------------------

    def export_name(self) -> str:
        return f"{super().export_name()}_lead_morph_ecg"

    def preferred_window_size(self) -> tuple[int, int]:
        return self._WINDOW_SIZE

    def window_title(self) -> str:
        stem = Path(self.controller.state.filename or "figure").stem
        return f"{stem} — Lead Morphology"

    def _make_twin(self) -> LeadMorphologyCanvas:
        twin = type(self)(self.controller)
        twin._fixed_y = self._fixed_y  # carry the Fixed-Y toggle into the pop-out
        twin.refresh()
        return twin

    # -- the Fixed-Y right-click toggle (LM_scale_y) ----------------------------

    def _extra_menu_actions(self, menu: QMenu) -> None:
        action = QAction("Fixed Y Axes", menu)
        action.setCheckable(True)
        action.setChecked(self._fixed_y)
        action.toggled.connect(self._set_fixed_y)
        menu.addAction(action)

    def _set_fixed_y(self, on: bool) -> None:
        self._fixed_y = on
        self.refresh()

    # -- drawing ---------------------------------------------------------------

    def _build(self) -> None:
        # 1600×1000 window → 16×10 inches, so the 600-DPI export keeps the grid aspect.
        self._figure.set_size_inches(16, 10)
        gs = self._figure.add_gridspec(4, 4, hspace=0.35, wspace=0.28)
        self._axes = [self._figure.add_subplot(gs[i]) for i in range(16)]
        self._figure.subplots_adjust(left=0.05, right=0.99, top=0.93, bottom=0.05)
        self.refresh()

    def refresh(self) -> None:
        self._apply_bg()
        palette = self.plot_palette
        state = self.controller.state
        for ax in self._axes:
            ax.clear()
            ax.set_facecolor(palette.fig_bg)
        self._figure.suptitle("")

        if state.lead_morph is None or state.median_vcg is None:
            for ax in self._axes:
                ax.axis("off")
            self.draw()  # type: ignore[no-untyped-call]
            return

        panels = self._collect(state)
        ylims = self._resolve_ylims(panels)
        fg = palette.vert_lines
        for ax, panel, ylim in zip(self._axes, panels, ylims, strict=True):
            self._draw_panel(ax, panel, ylim, palette, fg)

        name = Path(state.filename).name if state.filename else ""
        self._figure.suptitle(
            f"Median Beat Morphology - {name}", fontweight="bold", color=fg
        )
        self.draw()  # type: ignore[no-untyped-call]

    def _collect(self, state: AppState) -> list[_LeadPanel]:
        """Resolve all 16 panels' signal + amplitudes + T-peak sample index."""
        lm = state.lead_morph
        median_12l = state.median_12l
        median_vcg = state.median_vcg
        assert lm is not None and median_vcg is not None  # guarded in refresh
        q = _fiducial(state.medianbeat, "Q") or 0
        hz = median_vcg.hz

        def panel(title: str, prefix: str, sig: npt.NDArray[np.float64]) -> _LeadPanel:
            tmax = float(getattr(lm, f"{prefix}_t_max"))
            tloc_ms = float(getattr(lm, f"{prefix}_t_max_loc"))
            # ms-from-Q → sample index (view_lead_morph_fig.m:80). Q is 0-based here.
            tloc = (
                int(round((hz / 1000.0) * tloc_ms)) + q
                if not math.isnan(tloc_ms)
                else 0
            )
            return _LeadPanel(
                title,
                sig,
                float(getattr(lm, f"{prefix}_r_wave")),
                float(getattr(lm, f"{prefix}_s_wave")),
                float(getattr(lm, f"{prefix}_rs_wave")),
                tmax,
                tloc,
            )

        panels: list[_LeadPanel] = []
        if median_12l is not None:
            for attr, prefix in _GRID_12L:
                panels.append(
                    panel(attr, prefix, np.asarray(getattr(median_12l, attr)).ravel())
                )
        else:  # median_12l should exist post-Calculate; degrade to empty traces
            for attr, prefix in _GRID_12L:
                panels.append(panel(attr, prefix, np.array([], dtype=float)))
        for lead in _GRID_VCG:
            panels.append(
                panel(lead, lead, np.asarray(getattr(median_vcg, lead)).ravel())
            )
        return panels

    def _resolve_ylims(self, panels: list[_LeadPanel]) -> list[tuple[float, float]]:
        """Per-lead auto limits, or the shared-height centered window when Fixed-Y."""
        auto = [_auto_ylim(p.r, p.s, p.tmax, p.sig) for p in panels]
        if not self._fixed_y:
            return auto
        # LM_scale_y: one shared span [axMin, axMax], each panel translated so its
        # signal's excursion is vertically centered (equal top/bottom margins).
        ax_min = min(lo for lo, _ in auto)
        ax_max = max(hi for _, hi in auto)
        fixed: list[tuple[float, float]] = []
        for panel in panels:
            sig = panel.sig
            if sig.size == 0 or bool(np.all(np.isnan(sig))):
                fixed.append((ax_min, ax_max))
                continue
            max_sig = float(np.nanmax(sig))
            min_sig = float(np.nanmin(sig))
            top = ax_max - max_sig
            bot = min_sig - ax_min
            dy = top - (top + bot) / 2.0
            fixed.append((ax_min - dy, ax_max - dy))
        return fixed

    def _draw_panel(
        self,
        ax: Axes,
        panel: _LeadPanel,
        ylim: tuple[float, float],
        palette: Palette,
        fg: tuple[float, float, float],
    ) -> None:
        sig = panel.sig
        n = sig.size
        ax.plot(np.arange(n), sig, color=palette.xyz_ecg, linewidth=_TRACE_LW)

        for loc in self._fiducial_locs():
            if loc is not None and 0 <= loc < n:
                ax.scatter(loc, sig[loc], facecolors="none", edgecolors=fg)

        # R/S dashed amplitude lines + zero baseline.
        ax.plot([0, n], [panel.r, panel.r], linestyle="--", color=palette.vm_ecg)
        ax.plot([0, n], [panel.s, panel.s], linestyle="--", color=palette.vm_ecg)
        ax.plot([0, n], [0, 0], linestyle=":", color=fg)
        ax.set_xlim(0, n + _XPAD)
        ax.set_ylim(*ylim)

        # R↔S vertical Δ bar + right-margin text.
        ax.plot([n + _RS_BAR_X, n + _RS_BAR_X], [panel.s, panel.r], color=fg)
        labels = (
            (0.5 * (panel.r + panel.s), f"Δ = {format_matlab(panel.rs, 2)}"),
            (panel.r, f"R = {format_matlab(panel.r, 2)}"),
            (panel.s, f"S = {format_matlab(panel.s, 2)}"),
        )
        for y, text in labels:
            ax.text(n + _TEXT_X, y, text, fontsize=_TEXT_FONT, color=fg)

        ax.set_title(panel.title, color=fg)
        ax.set_ylabel("mV", color=fg)

        # T-peak marker + stem + label (above for positive, below for negative).
        tloc, tmax = panel.tloc, panel.tmax
        if not math.isnan(tmax):
            ax.scatter(tloc, tmax, facecolors="none", edgecolors=palette.vm_ecg)
            ax.plot([tloc, tloc], [0, tmax], color=fg)
            if tmax > 0:
                ax.text(tloc - 30, tmax + 0.1 * panel.rs,
                        f"T = {format_matlab(tmax, 2)}", color=fg)  # fmt: skip
            elif tmax < 0:
                ax.text(tloc - 30, tmax - 0.1 * abs(panel.rs),
                        f"T = {format_matlab(tmax, 2)}", color=fg)  # fmt: skip
        _style_axis(ax, fg)

    def _fiducial_locs(self) -> tuple[int | None, int | None, int | None]:
        medianbeat = self.controller.state.medianbeat
        return (
            _fiducial(medianbeat, "Q"),
            _fiducial(medianbeat, "S"),
            _fiducial(medianbeat, "Tend"),
        )


class SuperimposedLeadsCanvas(MplCanvas):
    """All 16 median leads overlaid (view_lead_morph_fig.m:250-294)."""

    _WINDOW_SIZE = (700, 500)

    def export_name(self) -> str:
        return f"{super().export_name()}_leads_superimposed"

    def preferred_window_size(self) -> tuple[int, int]:
        return self._WINDOW_SIZE

    def window_title(self) -> str:
        stem = Path(self.controller.state.filename or "figure").stem
        return f"{stem} — Superimposed Leads"

    def _build(self) -> None:
        self._figure.set_size_inches(7, 5)
        self._ax = self._figure.add_subplot(111)
        self._figure.subplots_adjust(left=0.1, right=0.97, top=0.92, bottom=0.11)
        self.refresh()

    def refresh(self) -> None:
        self._apply_bg()
        palette = self.plot_palette
        state = self.controller.state
        ax = self._ax
        ax.clear()
        ax.set_facecolor(palette.fig_bg)

        if state.median_vcg is None or state.median_12l is None:
            ax.axis("off")
            self.draw()  # type: ignore[no-untyped-call]
            return

        fg = palette.vert_lines
        median_12l = state.median_12l
        median_vcg = state.median_vcg

        traces: list[npt.NDArray[np.float64]] = [
            np.asarray(getattr(median_vcg, lead)).ravel() for lead in ("X", "Y", "Z")
        ]
        traces += [
            np.asarray(getattr(median_12l, attr)).ravel() for attr, _ in _GRID_12L
        ]
        vm = np.asarray(median_vcg.VM).ravel()
        stacked = np.concatenate([*traces, vm])
        min_val = float(np.nanmin(stacked))
        max_val = float(np.nanmax(stacked))
        n = vm.size

        h_med = None
        for sig in traces:
            (h_med,) = ax.plot(np.arange(sig.size), sig, color=fg, linewidth=_SUPER_LW)
        (h_vm,) = ax.plot(
            np.arange(n), vm, color=palette.vm_ecg, linewidth=_SUPER_VM_LW
        )

        h_fid = None
        for loc in (
            _fiducial(state.medianbeat, "Q"),
            _fiducial(state.medianbeat, "S"),
            _fiducial(state.medianbeat, "Tend"),
        ):
            if loc is not None:
                (h_fid,) = ax.plot(
                    [loc, loc], [min_val, max_val], color=palette.blue_text,
                    linestyle="--", linewidth=_SUPER_LW,
                )  # fmt: skip
        (h_zero,) = ax.plot(
            [0, n], [0, 0], color=_ZERO_GREEN, linestyle="--", linewidth=_SUPER_LW
        )

        ax.set_ylim(min_val, max_val)
        ax.set_xlim(0, n)
        name = Path(state.filename).name if state.filename else ""
        ax.set_title(f"Superimposed Leads - {name}", color=fg)
        ax.set_xlabel("Samples", color=fg)
        ax.set_ylabel("mV", color=fg)
        _style_axis(ax, fg)
        handles = [h for h in (h_med, h_vm, h_fid, h_zero) if h is not None]
        labels = ["Medians", "Median VM", "Fiducial Pts", "Zero Line"]
        ax.legend(
            handles, labels[: len(handles)],
            labelcolor=fg, facecolor=palette.fig_bg, edgecolor=fg,
        )  # fmt: skip
        self.draw()  # type: ignore[no-untyped-call]


class FrontalAxisCanvas(MplCanvas):
    """Polar QRS frontal-axis plot (view_lead_morph_fig.m:298-343)."""

    _WINDOW_SIZE = (700, 500)

    def export_name(self) -> str:
        return f"{super().export_name()}_frontal_axis"

    def preferred_window_size(self) -> tuple[int, int]:
        return self._WINDOW_SIZE

    def window_title(self) -> str:
        stem = Path(self.controller.state.filename or "figure").stem
        return f"{stem} — Frontal Plane Axis"

    def _build(self) -> None:
        self._figure.set_size_inches(7, 5)
        self._ax = self._figure.add_subplot(111, projection="polar")
        self._figure.subplots_adjust(left=0.06, right=0.94, top=0.88, bottom=0.08)
        self.refresh()

    def refresh(self) -> None:
        self._apply_bg()
        palette = self.plot_palette
        state = self.controller.state
        ax = self._ax
        ax.clear()
        ax.set_facecolor(palette.fig_bg)

        if state.lead_morph is None:
            ax.axis("off")
            self.draw()  # type: ignore[no-untyped-call]
            return

        self._draw(cast("PolarAxes", ax), state, palette)
        self.draw()  # type: ignore[no-untyped-call]

    def _draw(self, ax: PolarAxes, state: AppState, palette: Palette) -> None:
        assert state.lead_morph is not None  # guarded in refresh
        axis = float(state.lead_morph.qrs_frontal_axis)
        fg = palette.vert_lines

        # Yellow normal-axis sector (-30°..+90°), a filled wedge over r ∈ [0, 1].
        theta = np.linspace(math.radians(-30), math.radians(90), 180)
        ax.fill_between(theta, 0.0, 1.0, color=_BAND_YELLOW)

        # Black dashed reference rays (→ theme fg so they show in dark mode).
        for deg in (0, 90, -90, 180):
            ax.plot(
                [0, math.radians(deg)], [0, 1], color=fg, linewidth=1, linestyle="--"
            )
        # Gray solid spokes at -30/0/30/60.
        for deg in (-30, 0, 30, 60):
            ax.plot([0, math.radians(deg)], [0, 1], color=_GRAY_RAY, linewidth=1)
        # Blue normal-range bounds at +90 and -30.
        for deg in (90, -30):
            ax.plot([0, math.radians(deg)], [0, 1], color=_BLUE_RAY, linewidth=2)
        # Red QRS-axis needle, drawn last so it sits on top.
        if not math.isnan(axis):
            ax.plot([0, math.radians(axis)], [0, 1], color=_RED, linewidth=4)

        ax.set_theta_zero_location("E")
        ax.set_theta_direction(-1)  # clockwise (ECG convention: +90° = inferior)
        ax.set_ylim(0, 1)
        ax.set_yticks([])
        ticks = [-180, -150, -120, -90, -60, -30, 0, 30, 60, 90, 120, 150]
        ax.set_thetagrids(ticks, labels=[str(t) for t in ticks])
        # Force the full circle AFTER set_thetagrids — the grids otherwise pull the
        # theta range down to the tick span and the plot renders as a half circle
        # (whether it does is matplotlib-version-dependent, hence set the limits last).
        ax.set_thetamin(-180)  # MATLAB ThetaLim = [-180 180]
        ax.set_thetamax(180)
        ax.tick_params(colors=fg)
        for spine in ax.spines.values():
            spine.set_color(fg)

        ax.set_title(f"QRS Axis = {axis:3.0f}° -- {_axis_deviation(axis)}", color=fg)


def _axis_deviation(axis: float) -> str:
    """Frontal-axis classification (view_lead_morph_fig.m:332-339)."""
    if math.isnan(axis):
        return "Normal Axis"
    if -90 < axis < -30:
        return "Left Axis Deviation"
    if axis <= -90:
        return "Extreme Axis Deviation"
    if axis > 90:
        return "Right Axis Deviation"
    return "Normal Axis"


__all__ = [
    "FrontalAxisCanvas",
    "LeadMorphologyCanvas",
    "SuperimposedLeadsCanvas",
]
