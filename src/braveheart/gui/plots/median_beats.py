"""``MedianBeats`` — the Section-4 median-beat canvas (= ``display_medianbeats.m``).

One figure with four stacked axes (X, Y, Z, VM top-to-bottom), matching the four lead
labels beside it. Each axis draws, in back-to-front order: the constituent beats the
median was averaged from (dotted, X/Y/Z only), a zero baseline, three dashed vertical
fiducial lines (Qon/Qoff/Toff), the median trace itself (blue X/Y/Z, red VM), and a
blue ``*`` at the T-peak. It reads ``state.median_vcg``, ``state.beatsig_vcg`` and
``state.medianbeat`` — never recomputes (the controller owns every library call).
Blank in the theme background until Calculate has run.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from braveheart.gui.plots._fiducials import fiducial as _fiducial
from braveheart.gui.plots.mpl_canvas import MplCanvas

if TYPE_CHECKING:
    import numpy.typing as npt
    from matplotlib.axes import Axes

    from braveheart.gui.controller import Controller

# Lead order, top-to-bottom, and which palette color paints each median trace (same as
# LeadPanel): X/Y/Z share `xyz_ecg`; VM is the vector-magnitude red `vm_ecg`.
_LEADS: tuple[tuple[str, str], ...] = (
    ("X", "xyz_ecg"),
    ("Y", "xyz_ecg"),
    ("Z", "xyz_ecg"),
    ("VM", "vm_ecg"),
)

#: Fraction of each lead's beatsig peak-to-peak padded above/below (MATLAB ±0.1·scale).
_Y_PAD = 0.1
#: Line widths (display_medianbeats.m): median 1.5, dashed fiducials 1.2, baseline 0.5.
#: Constituent beats a touch heavier than MATLAB's hairline so the high-contrast
#: `vert_lines` dots read as prominent (darker in light / lighter in dark).
_MEDIAN_LW = 1.5
_FIDUCIAL_LW = 1.2
_BASELINE_LW = 0.5
_BEATSIG_LW = 0.7
#: The selected constituent beat, overplotted green on X/Y/Z (activebeats_list).
_SELECTED_LW = 1.1
#: T-peak star size (MATLAB MarkerSize 8 → matplotlib scatter area).
_STAR_SIZE = 30
#: MATLAB-parity: the T-peak `*` is hardcoded pure blue ('b') on every axis, in both
#: light and dark mode — deliberately a different blue from the muted `xyz_ecg` median.
_TPEAK_COLOR = (0.0, 0.0, 1.0)
#: Tick-label font size + x-tick density (match LeadPanel).
_TICK_FONT = 7
_X_TICK_BINS = 10


class MedianBeats(MplCanvas):
    """The four-lead median-beat panel embedded in Section 4."""

    def __init__(self, controller: Controller) -> None:
        super().__init__(controller)
        # Same footprint as the rhythm strip so the two left-column panels align; the
        # canvas's own minimumSizeHint (~10px) would let the left column collapse.
        self.setMinimumHeight(4 * 96)
        # A pure selection change repaints the green constituent-beat overlay (F1);
        # MplCanvas only auto-wires state_changed/theme_changed.
        controller.selection_changed.connect(self.refresh)

    def _build(self) -> None:
        self._axes = self._figure.subplots(len(_LEADS), 1)
        self._figure.subplots_adjust(
            left=0.038, right=0.99, top=0.98, bottom=0.06, hspace=0.34
        )
        self.refresh()

    def refresh(self) -> None:
        state = self.controller.state
        median_vcg = state.median_vcg
        beatsig_vcg = state.beatsig_vcg
        medianbeat = state.medianbeat
        selection = state.selection
        palette = self.plot_palette
        # `vert_lines` is the theme foreground: baseline + dashed fiducials + dotted
        # constituent beats + axis chrome (black light / white dark).
        fg = palette.vert_lines
        self._apply_bg()

        # Fiducial x-positions from the single median beat (0-based); NaN-guarded.
        qon = _fiducial(medianbeat, "Q")
        qoff = _fiducial(medianbeat, "S")
        toff = _fiducial(medianbeat, "Tend")
        tpeak = _fiducial(medianbeat, "T")

        for ax, (lead, color_field) in zip(self._axes, _LEADS, strict=True):
            ax.clear()
            ax.set_facecolor(palette.fig_bg)
            self._style_axis(ax, fg)
            if median_vcg is None or beatsig_vcg is None:
                continue

            med: npt.NDArray[np.float64] = getattr(median_vcg, lead)
            beatsig: npt.NDArray[np.float64] = np.atleast_2d(getattr(beatsig_vcg, lead))
            n = med.size
            lo = float(np.min(beatsig))
            hi = float(np.max(beatsig))
            scale = abs(hi - lo)
            pad = _Y_PAD * (scale if scale else (abs(hi) or 1.0))

            # Constituent beats behind everything (X/Y/Z only; VM omits them, MATLAB).
            if lead != "VM":
                x = np.arange(beatsig.shape[1])
                for beat in beatsig:
                    ax.plot(
                        x,
                        beat,
                        color=fg,
                        linestyle=":",
                        linewidth=_BEATSIG_LW,
                        zorder=1,
                    )
                # The selected constituent beat, overplotted green (F1 highlight).
                if selection is not None and 0 <= selection < beatsig.shape[0]:
                    ax.plot(
                        x,
                        beatsig[selection],
                        color=palette.selected_beat,
                        linewidth=_SELECTED_LW,
                        zorder=6,
                    )

            ax.axhline(0.0, color=fg, linewidth=_BASELINE_LW, zorder=2)

            # Three dashed vertical fiducials spanning the padded beatsig range.
            for pos in (qon, qoff, toff):
                if pos is not None:
                    ax.axvline(
                        pos,
                        color=fg,
                        linestyle="--",
                        linewidth=_FIDUCIAL_LW,
                        zorder=3,
                    )

            ax.plot(
                np.arange(n),
                med,
                color=getattr(palette, color_field),
                linewidth=_MEDIAN_LW,
                zorder=4,
            )

            if tpeak is not None and 0 <= tpeak < n:
                ax.scatter(
                    tpeak,
                    med[tpeak],
                    marker="*",
                    color=_TPEAK_COLOR,
                    s=_STAR_SIZE,
                    zorder=5,
                )

            ax.set_xlim(0, n)
            # VM baseline is fixed at zero (padded); X/Y/Z sit symmetric about trace.
            bottom = -pad if lead == "VM" else lo - pad
            ax.set_ylim(bottom, hi + pad)
            ax.locator_params(axis="x", nbins=_X_TICK_BINS)

        self.draw()  # type: ignore[no-untyped-call]

    @staticmethod
    def _style_axis(ax: Axes, fg: tuple[float, float, float]) -> None:
        """Recolor spines + ticks + tick labels to the theme foreground `fg`."""
        for spine in ax.spines.values():
            spine.set_color(fg)
        ax.tick_params(
            axis="both", which="both", colors=fg, labelsize=_TICK_FONT, labelbottom=True
        )


__all__ = ["MedianBeats"]
