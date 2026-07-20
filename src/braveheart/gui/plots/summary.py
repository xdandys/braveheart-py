"""Summary figure — the main one-page report (``PORTING-GUI.md`` G2).

Port of ``summary_figure.m``, launched by the Section-7 **Summary** button. A 7-row
report: the top 3/7 is the median VCG beat (VM + X/Y/Z overlaid) with Qon/Qoff/Tend
vertical markers, ±0.05 mV horizontal lines, and a text block (X/Y/Z cross-correlation,
good-quality probability, QRS, QT); the bottom four rows are full-length X / Y / Z / VM
rhythm strips with R-peak scatter dots and ``PVC``/``Out`` labels at removed-beat
locations.

Pure view logic — every value is read straight from already-golden ``AppState`` data
(``median_vcg`` / ``medianbeat`` / ``vcg`` / ``beats`` / ``correlation_test`` /
``quality``); nothing is recomputed. The only arithmetic is view-layer unit conversion
(``QRS = (S-Q)·1000/hz``, ``QT = (Tend-Q)·1000/hz`` — ms↔samples). The right-click
Save-.png / Pop-Out contract is inherited from :class:`MplCanvas`.

This is a *direct* ``MplCanvas`` subclass, **not** an :class:`EcgPaperCanvas`: the
Summary report is a plain multi-panel figure with no ECG-paper grid.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from braveheart.gui.plots.mpl_canvas import MplCanvas

if TYPE_CHECKING:
    import numpy.typing as npt
    from matplotlib.axes import Axes

    from braveheart.gui.theme import Palette

# Y and Z traces are MATLAB default-ColorOrder rows 2 and 3, hardcoded in
# summary_figure.m (theme-invariant, unlike the txtcolor/xyzecg-driven X/VM).
_Y_COLOR = (0.8500, 0.3250, 0.0980)  # orange
_Z_COLOR = (0.9290, 0.6940, 0.1250)  # yellow
_TEND_COLOR = (1.0, 0.0, 0.0)  # red

# Median-panel line widths (summary_figure.m): VM 2, X/Y/Z 1.2, fiducials 1.15.
_VM_LW = 2.0
_XYZ_LW = 1.2
_FIDUCIAL_LW = 1.15
# Rhythm-strip trace + zero-line widths.
_STRIP_LW = 1.0
_ZERO_LW = 0.5
# ±0.05 mV reference lines on the median panel.
_REF_MV = 0.05
# R-peak scatter marker area (matplotlib default is ~36; MATLAB scatter default ~36).
_SCATTER_SIZE = 36
_TEXT_FONT = 12
_LABEL_FONT = 10

# Hardcoded (theme-invariant) strip colors, keyed by the sentinel names used in _STRIPS.
_STRIP_COLORS = {"_y": _Y_COLOR, "_z": _Z_COLOR, "_red": _TEND_COLOR}

# The four rhythm strips, top-to-bottom: (lead, trace color, y-label, zero-line color
# or None). A color is either a `Palette` field name (theme-driven X/VM: txtcolor/
# xyzecg) or a `_STRIP_COLORS` sentinel (the hardcoded ColorOrder Y/Z). The zero line
# is red on X, txtcolor on Y/Z, absent on VM.
_STRIPS: tuple[tuple[str, str, str, str | None], ...] = (
    ("X", "vert_lines", "X (mV)", "_red"),
    ("Y", "_y", "Y (mV)", "vert_lines"),
    ("Z", "_z", "Z (mV)", "vert_lines"),
    ("VM", "xyz_ecg", "VM (mV)", None),
)


class SummaryCanvas(MplCanvas):
    """The Summary report (``summary_figure.m``). Blank until Calculate has run."""

    _WINDOW_SIZE = (1200, 900)

    # -- chart contract / window -----------------------------------------------

    # export_name inherits MplCanvas's file-stem default (MATLAB saves "<name>.png",
    # no suffix), so no override is needed.

    def preferred_window_size(self) -> tuple[int, int]:
        return self._WINDOW_SIZE

    def window_title(self) -> str:
        stem = self.export_name()
        return f"{stem} — Summary"

    # -- drawing ---------------------------------------------------------------

    def _build(self) -> None:
        # 7 rows: the median beat spans rows 0-2, the four strips take rows 3-6. Not
        # x-shared — the top panel is one median beat, the strips are the full rhythm.
        gs = self._figure.add_gridspec(7, 1, hspace=0.55)
        self._ax_top = self._figure.add_subplot(gs[0:3])
        self._ax_strips = [self._figure.add_subplot(gs[3 + i]) for i in range(4)]
        self._figure.subplots_adjust(left=0.06, right=0.995, top=0.95, bottom=0.06)
        self.refresh()

    def refresh(self) -> None:
        self._apply_bg()
        palette = self.plot_palette
        state = self.controller.state
        for ax in (self._ax_top, *self._ax_strips):
            ax.clear()
            ax.set_facecolor(palette.fig_bg)

        if not state.is_calculated:
            for ax in (self._ax_top, *self._ax_strips):
                ax.axis("off")
            self.draw()  # type: ignore[no-untyped-call]
            return

        self._draw_median(palette)
        self._draw_strips(palette)
        self.draw()  # type: ignore[no-untyped-call]

    def _draw_median(self, palette: Palette) -> None:
        ax = self._ax_top
        state = self.controller.state
        median_vcg = state.median_vcg
        medianbeat = state.medianbeat
        corr = state.correlation_test
        quality = state.quality
        assert median_vcg is not None and medianbeat is not None  # is_calculated
        fg = palette.vert_lines

        x = median_vcg.X.ravel()
        y = median_vcg.Y.ravel()
        z = median_vcg.Z.ravel()
        vm = median_vcg.VM.ravel()
        n = vm.size
        t = np.arange(n)
        stacked = np.concatenate([x, y, z, vm])
        max_line = float(np.max(stacked))
        min_line = float(np.min(stacked))

        # Traces (VM first so it sits behind X/Y/Z, matching the MATLAB plot order).
        (h_vm,) = ax.plot(t, vm, color=palette.xyz_ecg, linewidth=_VM_LW, label="VM")
        (h_x,) = ax.plot(t, x, color=fg, linewidth=_XYZ_LW, label="X")
        (h_y,) = ax.plot(t, y, color=_Y_COLOR, linewidth=_XYZ_LW, label="Y")
        (h_z,) = ax.plot(t, z, color=_Z_COLOR, linewidth=_XYZ_LW, label="Z")

        ax.axhline(0.0, color=fg, linestyle="--")
        (h_dot,) = ax.plot(
            [0, n], [_REF_MV, _REF_MV], color=fg, linestyle=":", label="0.05 mV"
        )
        ax.plot([0, n], [-_REF_MV, -_REF_MV], color=fg, linestyle=":")

        qon = medianbeat.Q.item()
        qoff = medianbeat.S.item()
        tend = medianbeat.Tend.item()
        (h_qon,) = ax.plot(
            [qon, qon], [min_line, max_line], color=fg,
            linestyle="--", linewidth=_FIDUCIAL_LW, label="QRS Start",
        )  # fmt: skip
        (h_qoff,) = ax.plot(
            [qoff, qoff], [min_line, max_line], color=palette.blue_text,
            linestyle="--", linewidth=_FIDUCIAL_LW, label="QRS End",
        )  # fmt: skip
        (h_toff,) = ax.plot(
            [tend, tend], [min_line, max_line], color=_TEND_COLOR,
            linestyle="--", linewidth=_FIDUCIAL_LW, label="Tend",
        )  # fmt: skip

        hz = median_vcg.hz
        prob = quality.prob_value if quality is not None else float("nan")
        cx = corr.x if corr is not None else float("nan")
        cy = corr.y if corr is not None else float("nan")
        cz = corr.z if corr is not None else float("nan")
        text_string = (
            f"X / Y / Z Cross Correlation = {cx:0.3f} / {cy:0.3f} / {cz:0.3f} \n"
            f"Good Quality Probability = {100 * prob:3.1f}% \n"
            f"QRS = {(qoff - qon) * (1000 / hz):3.0f} ms \n"
            f"QT = {(tend - qon) * (1000 / hz):3.0f} ms"
        )
        peak = int(np.argmax(vm))
        # va="top" anchors the block's top edge at 0.8·peak so it hangs *down* into the
        # panel; matplotlib's default baseline alignment grows the 4 lines upward and
        # pokes above the top spine at the default window size.
        ax.text(
            peak + round(100 * (hz / 1000)),
            0.8 * vm[peak],
            text_string,
            fontsize=_TEXT_FONT,
            color=fg,
            verticalalignment="top",
        )

        ax.set_ylabel("mV", fontweight="bold", color=fg)
        ax.set_title(Path(state.filename).name if state.filename else "", color=fg)
        ax.set_xlim(0, n)
        self._style_axis(ax, fg)
        # MATLAB sets only the legend TextColor; the box inherits the figure background,
        # so theme it to fig_bg (else the default white box clashes in dark mode).
        ax.legend(
            handles=[h_vm, h_x, h_y, h_z, h_qon, h_qoff, h_toff, h_dot],
            labelcolor=fg,
            facecolor=palette.fig_bg,
            edgecolor=fg,
        )

    def _draw_strips(self, palette: Palette) -> None:
        state = self.controller.state
        vcg = state.vcg
        beats = state.beats
        assert vcg is not None and beats is not None  # is_calculated
        fg = palette.vert_lines
        qrs = beats.QRS.astype(int)
        pvc = beats.QRS_rem_pvc.astype(int)
        outlier = beats.QRS_rem_outlier.astype(int)

        def color(name: str) -> tuple[float, float, float]:
            """Resolve a strip color name: a hardcoded sentinel or a Palette field."""
            return _STRIP_COLORS.get(name) or getattr(palette, name)

        for ax, (lead, color_field, ylabel, zero_field) in zip(
            self._ax_strips, _STRIPS, strict=True
        ):
            sig: npt.NDArray[np.float64] = getattr(vcg, lead).ravel()
            n = sig.size
            ax.plot(np.arange(n), sig, color=color(color_field), linewidth=_STRIP_LW)
            ax.scatter(qrs, sig[qrs], s=_SCATTER_SIZE, color=palette.full_vcg_marker)

            if zero_field is not None:
                ax.plot(
                    [0, n], [0, 0], color=color(zero_field), linestyle="--",
                    linewidth=_ZERO_LW,
                )  # fmt: skip

            # Set the y-range before labeling so a label's vertical direction can adapt
            # to the beat's polarity: R-peaks near the top hang down, but the Z lead's
            # downward peaks sit near the bottom, so those must grow up instead.
            lo, hi = float(np.min(sig)), float(np.max(sig))
            scale = abs(hi - lo)
            ymin, ymax = lo - 0.1 * scale, hi + 0.1 * scale
            ax.set_ylim(ymin, ymax)
            ax.set_xlim(0, n)

            self._label_beats(ax, pvc, sig, " PVC", fg, ymin, ymax)
            self._label_beats(ax, outlier, sig, " Out", fg, ymin, ymax)
            ax.set_xticks(np.arange(0, n + 1, 1000))
            ax.set_yticklabels([])
            ax.set_ylabel(ylabel, color=fg)
            self._style_axis(ax, fg)
            if lead == "VM":
                ax.set_xlabel("Samples", color=fg)

    @staticmethod
    def _label_beats(
        ax: Axes,
        indices: npt.NDArray[np.intp],
        sig: npt.NDArray[np.float64],
        text: str,
        fg: tuple[float, float, float],
        ymin: float,
        ymax: float,
    ) -> None:
        """Draw a `PVC`/`Out` label at each beat, keeping it inside the strip box.

        The anchor is the signal value at the beat, so the vertical direction adapts
        to polarity: a peak in the strip's upper half hangs the label *down*
        (``va="top"``), one in the lower half grows it *up* (``va="bottom"``) — else
        the Z lead's downward R-peaks would push the label off the bottom edge.
        ``clip_on`` is a final guard for a beat near the right edge.
        """
        midpoint = 0.5 * (ymin + ymax)
        for idx in indices:
            va = "top" if sig[idx] > midpoint else "bottom"
            ax.text(
                idx, sig[idx], text, fontsize=_LABEL_FONT, color=fg,
                verticalalignment=va, clip_on=True,
            )  # fmt: skip

    @staticmethod
    def _style_axis(ax: Axes, fg: tuple[float, float, float]) -> None:
        """Recolor spines + ticks + tick labels to the theme foreground."""
        for spine in ax.spines.values():
            spine.set_color(fg)
        ax.tick_params(axis="both", which="both", colors=fg)


__all__ = ["SummaryCanvas"]
