"""Polar SVG figure — GEH vector orientation (``PORTING-GUI.md`` G3).

Port of ``polar_figures.m``, launched by the Section-7 **Polar SVG** button. A 1×4
polar set: the SVG / QRS / T *area* vectors drawn in the Frontal plane (XY, angle =
elevation) and the Transverse plane (XZ, angle = azimuth), the 3D QRST angles (area
solid / peak dotted against their orange upper-limit spokes), and a fourth cartesian
axis carrying the legend and a red-if-abnormal text summary.

Pure view logic — the vectors and angles are read from ``state.geh`` (``VCGCalc``), the
normal bands from ``state.normal_vals``, and the summary's red/black decision from
``state.abnormal_vals``. Nothing is recomputed. The MATLAB "shade the band with a 0.5°
loop of spokes then white-mask the inside" trick becomes a single filled polar wedge
(``fill_between``). The right-click Save-.png / Pop-Out contract is inherited from
:class:`MplCanvas`.

A *direct* ``MplCanvas`` subclass (like :class:`SummaryCanvas`) — a report figure, no
ECG-paper grid.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import TYPE_CHECKING, cast

import numpy as np
from matplotlib.lines import Line2D

from braveheart.gui.plots.mpl_canvas import MplCanvas

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.projections.polar import PolarAxes
    from matplotlib.typing import LineStyleType

    from braveheart.gui.state import AppState
    from braveheart.gui.theme import Palette

# Theme-invariant colors hardcoded in polar_figures.m.
_BAND = (1.0, 1.0, 0.6902)  # pale-yellow normal band
_ORANGE = (0.91, 0.41, 0.17)  # QRST-angle normal-limit spokes
_RED = (1.0, 0.0, 0.0)  # abnormal summary text
# Gray grid (MATLAB uses near-black [0.1 0.1 0.1]; softened to gray so the spokes read).
_GRID = (0.6, 0.6, 0.6)

# Vector line widths (polar_figures.m): SVG 5, QRS/T 1.5, QRST 3, limit spokes 1.5.
_SVG_LW = 5.0
_VEC_LW = 1.5
_ANGLE_LW = 3.0
_LIMIT_LW = 1.5

#: MATLAB forces the polar r-axis to at least this (``if rr(2) < 50: rlim([0 50])``).
_R_FLOOR = 50.0


class PolarSvgCanvas(MplCanvas):
    """The Polar SVG report (``polar_figures.m``). Blank until Calculate has run."""

    _WINDOW_SIZE = (2100, 400)

    # -- chart contract / window -----------------------------------------------

    def export_name(self) -> str:
        return f"{super().export_name()}_polar_svg"

    def preferred_window_size(self) -> tuple[int, int]:
        return self._WINDOW_SIZE

    def window_title(self) -> str:
        stem = Path(self.controller.state.filename or "figure").stem
        return f"{stem} — Polar SVG"

    # -- drawing ---------------------------------------------------------------

    def _build(self) -> None:
        # Match the window's wide aspect up front (see NormalRangesCanvas._build).
        self._figure.set_size_inches(21, 4)
        self._ax_frontal = self._figure.add_subplot(1, 4, 1, projection="polar")
        self._ax_transverse = self._figure.add_subplot(1, 4, 2, projection="polar")
        self._ax_qrst = self._figure.add_subplot(1, 4, 3, projection="polar")
        self._ax_legend = self._figure.add_subplot(1, 4, 4)
        self._all_axes = (
            self._ax_frontal, self._ax_transverse, self._ax_qrst, self._ax_legend,
        )  # fmt: skip
        self._figure.subplots_adjust(
            left=0.03, right=0.99, top=0.84, bottom=0.14, wspace=0.3
        )
        self.refresh()

    def refresh(self) -> None:
        self._apply_bg()
        palette = self.plot_palette
        state = self.controller.state
        for ax in self._all_axes:
            ax.clear()
            ax.set_facecolor(palette.fig_bg)

        if state.geh is None or state.normal_vals is None:
            for ax in self._all_axes:
                ax.axis("off")
            self.draw()  # type: ignore[no-untyped-call]
            return

        self._draw_plane(
            cast("PolarAxes", self._ax_frontal),
            state,
            palette,
            "el",
            "Frontal Plane (XY)",
        )
        self._draw_plane(
            cast("PolarAxes", self._ax_transverse), state, palette, "az",
            "Transverse Plane (XZ)",
        )  # fmt: skip
        self._draw_qrst(cast("PolarAxes", self._ax_qrst), state, palette)
        self._draw_legend(self._ax_legend, state, palette)
        self.draw()  # type: ignore[no-untyped-call]

    def _draw_plane(
        self, ax: PolarAxes, state: AppState, palette: Palette, angle: str, title: str
    ) -> None:
        """Frontal (angle=el) or Transverse (angle=az): SVG/QRS/T vectors + band."""
        geh = state.geh
        nml = state.normal_vals
        assert geh is not None and nml is not None  # guarded in refresh

        def vec(prefix: str, color: tuple[float, float, float], lw: float) -> None:
            mag = float(getattr(geh, f"{prefix}_area_mag"))
            ang = math.radians(float(getattr(geh, f"{prefix}_area_{angle}")))
            ax.plot([0, ang], [0, mag], color=color, linewidth=lw)

        # r-limit floor of 50 (computed from the vectors' magnitudes).
        mags = [float(getattr(geh, f"{p}_area_mag")) for p in ("svg", "q", "t")]
        rmax = max(max(mags), _R_FLOOR)
        ax.set_ylim(0, rmax)

        # Yellow normal band: an annular wedge over the angle band × the magnitude band.
        band_lo, band_hi = (float(x) for x in getattr(nml, f"svg_area_{angle}"))
        mag_lo, mag_hi = (float(x) for x in nml.svg_area_mag)
        theta = np.linspace(math.radians(band_lo), math.radians(band_hi), 180)
        ax.fill_between(theta, mag_lo, min(mag_hi, rmax), color=_BAND)

        vec("svg", palette.loop_vector_svg, _SVG_LW)
        vec("q", palette.loop_qrs, _VEC_LW)
        vec("t", palette.loop_t, _VEC_LW)

        if angle == "el":
            ax.set_theta_zero_location("S")  # bottom
            ax.set_thetamin(0)
            ax.set_thetamax(180)
            ax.set_thetagrids(np.arange(0, 181, 15))
            top, bottom = "Head", "Feet"  # orientation cues (polar_figures.m:100-101)
        else:  # azimuth
            ax.set_theta_zero_location("E")
            ax.set_theta_direction(-1)  # clockwise
            ax.set_thetamin(-180)
            ax.set_thetamax(180)
            # Stop before +180: it coincides with -180, and drawing both stacks the two
            # labels into a smeared "180".
            ax.set_thetagrids(np.arange(-180, 180, 15))
            # Radial tick labels run up toward the top, tilted slightly right (default
            # would lay them along the lower-right spoke, over the data vectors).
            ax.set_rlabel_position(-80)
            top, bottom = "Anterior", "Posterior"  # polar_figures.m:151-152

        fg = palette.vert_lines
        # Extra title pad leaves room for the "Head"/"Anterior" cue lifted above it.
        ax.set_title(title, color=fg, pad=34)
        ax.tick_params(colors=fg)
        ax.grid(color=_GRID)
        for spine in ax.spines.values():
            spine.set_color(_GRID)  # outline gray, matching the grid
        ax.set_axisbelow(False)  # Layer='top'
        # MATLAB places these as figure-level annotations; axis-relative is cleaner and
        # tracks the axis in a 1×4 Qt layout (§4 faithful-behavior improvement). Pushed
        # clear of the top/bottom degree labels so they don't collide.
        ax.text(
            0.5,
            1.08,
            top,
            transform=ax.transAxes,
            ha="center",
            fontweight="bold",
            color=fg,
        )
        ax.text(
            0.5,
            -0.16,
            bottom,
            transform=ax.transAxes,
            ha="center",
            fontweight="bold",
            color=fg,
        )

    def _draw_qrst(self, ax: PolarAxes, state: AppState, palette: Palette) -> None:
        """3D QRST angles: orange upper-limit spokes + black area/peak spokes."""
        geh = state.geh
        nml = state.normal_vals
        assert geh is not None and nml is not None
        fg = palette.vert_lines
        lim_area = float(nml.qrst_angle_area[1])  # ULN only
        lim_peak = float(nml.qrst_angle_peak[1])

        ax.plot([0, math.radians(lim_area)], [0, 1], color=_ORANGE, linewidth=_LIMIT_LW)
        ax.plot(
            [0, math.radians(lim_peak)], [0, 1], color=_ORANGE, linewidth=_LIMIT_LW,
            linestyle=":",
        )  # fmt: skip
        ax.plot(
            [0, math.radians(float(geh.qrst_angle_area))],
            [0, 1],
            color=fg,
            linewidth=_ANGLE_LW,
        )
        ax.plot(
            [0, math.radians(float(geh.qrst_angle_peak))], [0, 1], color=fg,
            linewidth=_ANGLE_LW, linestyle=":",
        )  # fmt: skip

        ax.set_ylim(0, 1)
        ax.set_yticks([])
        ax.set_theta_zero_location("E")
        ax.set_thetamin(0)
        ax.set_thetamax(180)
        ax.set_thetagrids(np.arange(0, 181, 15))
        ax.set_title("3D QRST Angles", color=fg)
        ax.tick_params(colors=fg)
        ax.grid(color=_GRID)
        for spine in ax.spines.values():
            spine.set_color(_GRID)  # outline gray, matching the grid
        ax.set_axisbelow(False)

    def _draw_legend(self, ax: Axes, state: AppState, palette: Palette) -> None:
        """Fourth axis: the eight-entry legend + filename and red-if-abnormal lines."""
        geh = state.geh
        assert geh is not None
        fg = palette.vert_lines
        ax.axis("off")

        def proxy(
            color: tuple[float, float, float], lw: float, ls: LineStyleType = "-"
        ) -> Line2D:
            return Line2D([0], [0], color=color, linewidth=lw, linestyle=ls)

        handles = [
            proxy(palette.loop_vector_svg, _SVG_LW),
            proxy(palette.loop_qrs, _VEC_LW),
            proxy(palette.loop_t, _VEC_LW),
            proxy(fg, _ANGLE_LW),
            proxy(fg, _ANGLE_LW, ":"),
            proxy(_BAND, 10.0),
            proxy(_ORANGE, 2.0),
            proxy(_ORANGE, 2.0, ":"),
        ]
        labels = [
            "Area SVG", "Area QRS", "Area T", "Area QRST Angle", "Peak QRST Angle",
            "Normal Range - SVG", "Normal Limit - Area QRST Angle",
            "Normal Limit - Peak QRST Angle",
        ]  # fmt: skip
        # Legend in the lower half, so the filename + summary block above it never
        # overlaps it (MATLAB spreads them across figure-level coords; here one axis).
        ax.legend(
            handles, labels, loc="lower left", fontsize=9,
            labelcolor=fg, facecolor=palette.fig_bg, edgecolor=fg,
        )  # fmt: skip

        # Filename + the three SVG summary lines, each red when out of range.
        name = Path(state.filename).name if state.filename else ""
        ax.text(
            0.02, 0.98, name, transform=ax.transAxes,
            fontsize=12, fontweight="bold", color=fg,
        )  # fmt: skip
        summary = (
            ("svg_area_mag", f"SVG Magnitude = {geh.svg_area_mag:.1f} mv*ms"),
            ("svg_area_az", f"SVG Azimuth = {geh.svg_area_az:.1f} deg"),
            ("svg_area_el", f"SVG Elevation = {geh.svg_area_el:.1f} deg"),
        )
        for i, (field, text) in enumerate(summary):
            color = _RED if self._is_abnormal(state, field) else fg
            ax.text(
                0.02, 0.89 - 0.07 * i, text, transform=ax.transAxes,
                fontsize=10, fontweight="bold", color=color,
            )  # fmt: skip

    @staticmethod
    def _is_abnormal(state: AppState, field: str) -> bool:
        """Red ⇔ out of range, read off ``abnormal_vals`` (polar_figures.m:193)."""
        if state.abnormal_vals is None:
            return False
        return float(getattr(state.abnormal_vals, field)) != 0.0


__all__ = ["PolarSvgCanvas"]
