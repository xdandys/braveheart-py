"""Normal Values figure — patient metrics vs normal ranges (``PORTING-GUI.md`` G3).

Port of ``normal_range_figure.m``, launched by the Section-7 **Normal Vals.** button.
A 2×5 grid, one panel per GEH metric that has a published normal range (the 10 fields
``NormalVals.labels()[5:]``). Each panel draws the patient's value against the
demographic-adjusted normal band; the patient marker and its value label turn **red**
when the value falls outside the band.

Three panel styles (`normal_range_figure.m`): a linear band+line for the magnitude /
SAI / SVG-component metrics, a 0–180° polar wedge+spoke for the elevation / QRST-angle
metrics, and a −180…180° clockwise polar for the SVG azimuth.

Pure view logic — every number is read from already-golden ``AppState``: the value from
``state.geh`` (``VCGCalc``), the band from ``state.normal_vals``, and the red/black
decision from ``state.abnormal_vals`` (the same name-keyed join ``readouts.py`` uses).
Nothing is recomputed; the normal ranges are the library's golden ``NormalVals``. The
right-click Save-.png / Pop-Out contract is inherited from :class:`MplCanvas`.

A *direct* ``MplCanvas`` subclass (like :class:`SummaryCanvas`), **not** an
:class:`EcgPaperCanvas`: this is a report figure, no ECG-paper grid.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import TYPE_CHECKING, cast

import numpy as np
from matplotlib.patches import Rectangle

from braveheart.gui.plots.mpl_canvas import MplCanvas
from braveheart.gui.readouts import format_matlab

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.projections.polar import PolarAxes

    from braveheart.gui.state import AppState, Demographics
    from braveheart.gui.theme import Palette

# Theme-invariant colors, hardcoded at the MATLAB plot sites (matching summary.py's
# _Y_COLOR precedent): the pale-yellow normal band, the gray band-boundary labels/ticks,
# and the abnormal red.
_BAND = (1.0, 1.0, 0.6902)
_GRAY = (0.4, 0.4, 0.4)
_RED = (1.0, 0.0, 0.0)

#: Grid color. MATLAB sets near-black (``set(gca,'GridColor',[0.1 0.1 0.1])``); softened
#: to gray here so the gridlines don't compete with the data spokes.
_GRID = (0.6, 0.6, 0.6)

# Line widths (normal_range_figure.m): band spokes 1.5, patient spoke/line 3, gray edges
# 0.7.
_PATIENT_LW = 3.0
_EDGE_LW = 0.7

# Panel render kinds.
_LINEAR = "linear"
_ANGLE = "angle"  # polar, 0–180°
_AZ = "az"  # polar, −180…180° clockwise (svg_area_az only)

#: The 10 range fields (= ``NormalVals.labels()[5:]``) with their panel title and render
#: kind, in MATLAB subplot order (``textlabels`` + ``angleplot`` in the figure).
_PANELS: tuple[tuple[str, str, str], ...] = (
    ("svg_area_mag", "SVG Magnitude", _LINEAR),
    ("svg_area_az", "SVG Azimuth", _AZ),
    ("svg_area_el", "SVG Elevation", _ANGLE),
    ("sai_vm", "SAI VM", _LINEAR),
    ("sai_qrst", "SAI QRST", _LINEAR),
    ("svg_x", "SVG X", _LINEAR),
    ("svg_y", "SVG Y", _LINEAR),
    ("svg_z", "SVG Z", _LINEAR),
    ("qrst_angle_area", "Area QRST Angle", _ANGLE),
    ("qrst_angle_peak", "Peak QRST Angle", _ANGLE),
)


class NormalRangesCanvas(MplCanvas):
    """The Normal Values report (``normal_range_figure.m``). Blank until Calculate."""

    _WINDOW_SIZE = (1500, 500)

    # -- chart contract / window -----------------------------------------------

    def export_name(self) -> str:
        return f"{super().export_name()}_normal_ranges"

    def preferred_window_size(self) -> tuple[int, int]:
        return self._WINDOW_SIZE

    def window_title(self) -> str:
        stem = Path(self.controller.state.filename or "figure").stem
        return f"{stem} — Normal Ranges"

    # -- drawing ---------------------------------------------------------------

    def _build(self) -> None:
        # Projection is fixed per field, so the axes can be created once: the two angle
        # kinds are polar, the linear kind cartesian. Row-major 2×5, matching
        # subplot(2,5,i+1-start).
        # Match the window's wide 3:1 aspect up front, so both the embedded canvas and
        # the Save-.png export (which renders the figure at its current size) start with
        # room for the 10 panels + wide title — the default 4:3 crams the ticks/title.
        self._figure.set_size_inches(15, 5)
        self._axes: list[Axes] = []
        for i, (_field, _label, kind) in enumerate(_PANELS):
            projection = "polar" if kind in (_ANGLE, _AZ) else None
            self._axes.append(
                self._figure.add_subplot(2, 5, i + 1, projection=projection)
            )
        self._figure.subplots_adjust(
            left=0.04, right=0.98, top=0.86, bottom=0.08, wspace=0.35, hspace=0.35
        )
        self.refresh()

    def refresh(self) -> None:
        self._apply_bg()
        palette = self.plot_palette
        state = self.controller.state
        for ax in self._axes:
            ax.clear()
            ax.set_facecolor(palette.fig_bg)

        # geh/normal_vals are independent of is_calculated (a future module flag could
        # null geh, H3), so guard on them directly.
        if state.geh is None or state.normal_vals is None:
            for ax in self._axes:
                ax.axis("off")
            self._figure.suptitle("")
            self.draw()  # type: ignore[no-untyped-call]
            return

        self._draw_suptitle(palette, state)
        for ax, (field, label, kind) in zip(self._axes, _PANELS, strict=True):
            value = float(getattr(state.geh, field))
            lln, uln = (float(x) for x in getattr(state.normal_vals, field))
            abnormal = self._is_abnormal(state, field)
            line_color = _RED if abnormal else palette.vert_lines
            if kind == _LINEAR:
                self._draw_linear(ax, value, lln, uln, label, line_color, palette)
            else:
                self._draw_polar(
                    cast("PolarAxes", ax),
                    value,
                    lln,
                    uln,
                    label,
                    line_color,
                    palette,
                    kind,
                )
        self.draw()  # type: ignore[no-untyped-call]

    @staticmethod
    def _is_abnormal(state: AppState, field: str) -> bool:
        """Red ⇔ the value is out of range, read straight off ``abnormal_vals``.

        Mirrors ``normal_range_figure.m:80``'s inline ``< LLN || > ULN``; the library's
        ``AbnormalVals`` already computed exactly that (NaN → flag 0 → black).
        """
        if state.abnormal_vals is None:
            return False
        return float(getattr(state.abnormal_vals, field)) != 0.0

    def _draw_suptitle(self, palette: Palette, state: AppState) -> None:
        """Super-title from the *raw* ``demographics`` (which can be N/A), not
        ``normal_vals`` (whose blanks are filled with population means).
        """
        demo: Demographics = state.demographics
        age = self._num_or_na(demo.age)
        bmi = self._num_or_na(demo.bmi)
        sex = (
            {1.0: "M", 0.0: "F"}.get(demo.male, "N/A")
            if demo.male is not None
            else "N/A"
        )
        race = (
            {1.0: "White", 0.0: "Not White"}.get(demo.white, "N/A")
            if demo.white is not None
            else "N/A"
        )
        title = (
            f"Selected Normal Ranges: Age = {age}, Sex = {sex}, "
            f"BMI = {bmi}, Race = {race}"
        )
        self._figure.suptitle(
            title, fontsize=14, fontweight="bold", color=palette.vert_lines
        )

    @staticmethod
    def _num_or_na(value: float | None) -> str:
        """MATLAB ``string(x)`` when numeric, else ``'N/A'`` (ints print bare)."""
        if value is None:
            return "N/A"
        return str(int(value)) if float(value).is_integer() else str(value)

    # -- linear panel (normal_range_figure.m:165-221) --------------------------

    def _draw_linear(
        self,
        ax: Axes,
        value: float,
        lln: float,
        uln: float,
        label: str,
        line_color: tuple[float, float, float],
        palette: Palette,
    ) -> None:
        fg = palette.vert_lines
        xpad = math.ceil(max(abs(0.1 * lln), abs(0.1 * uln), 20) / 10) * 10
        x_min = min(lln, value)
        x_max = max(uln, value)
        lo, hi = x_min - xpad, x_max + xpad

        ax.set_ylim(0, 1)
        ax.set_xlim(lo, hi)
        # X-tick step + rounded ends (normal_range_figure.m:182-202).
        xt1 = (math.floor if lo < 0 else math.ceil)(lo / 10) * 10
        xt2 = (math.floor if hi < 0 else math.ceil)(hi / 10) * 10
        step = 30 if (hi - lo) > 140 else 20
        ticks = np.arange(xt1 - xpad, xt2 + xpad + 1e-9, step)
        ax.set_xticks(ticks)
        ax.set_yticks([])

        # Yellow band rectangle [LLN, ULN] × [0.4, 0.6]; patient line; gray edges.
        ax.add_patch(
            Rectangle((lln, 0.4), uln - lln, 0.2, facecolor=_BAND, edgecolor="none")
        )
        ax.plot([value, value], [0.3, 0.7], color=line_color, linewidth=_PATIENT_LW)
        ax.plot([lln, lln], [0.3, 0.7], color=_GRAY, linewidth=_EDGE_LW)
        ax.plot([uln, uln], [0.3, 0.7], color=_GRAY, linewidth=_EDGE_LW)

        ax.text(
            value, 0.77, format_matlab(value, 1), color=line_color,
            fontweight="bold", ha="center",
        )  # fmt: skip
        ax.text(lln, 0.25, format_matlab(lln, 1), color=_GRAY, ha="center")
        ax.text(uln, 0.25, format_matlab(uln, 1), color=_GRAY, ha="center")

        ax.set_title(label, color=fg)
        ax.xaxis.grid(visible=True, color=_GRID)
        ax.set_axisbelow(False)  # Layer='top'
        for spine in ax.spines.values():
            spine.set_color(_GRID)  # outline gray, matching the grid
        ax.tick_params(axis="x", colors=fg)

    # -- polar panels (normal_range_figure.m:87-161) ---------------------------

    def _draw_polar(
        self,
        ax: PolarAxes,
        value: float,
        lln: float,
        uln: float,
        label: str,
        line_color: tuple[float, float, float],
        palette: Palette,
        kind: str,
    ) -> None:
        fg = palette.vert_lines
        # Yellow band wedge over [LLN, ULN] at r 0..1 (replaces the 0.5° spoke loop).
        theta = np.linspace(math.radians(lln), math.radians(uln), 180)
        ax.fill_between(theta, 0, 1, color=_BAND)
        ax.plot(
            [math.radians(lln), math.radians(lln)],
            [0.8, 1.0],
            color=_GRAY,
            linewidth=_EDGE_LW,
        )
        ax.plot(
            [math.radians(uln), math.radians(uln)],
            [0.8, 1.0],
            color=_GRAY,
            linewidth=_EDGE_LW,
        )
        # Patient spoke.
        ax.plot(
            [0, math.radians(value)], [0, 1], color=line_color, linewidth=_PATIENT_LW
        )

        ax.set_ylim(0, 1)
        ax.set_yticks([])
        ax.set_theta_zero_location("E")
        if kind == _AZ:
            ax.set_theta_direction(-1)  # clockwise
            ax.set_thetamin(-180)
            ax.set_thetamax(180)
            # Stop before +180: it coincides with -180, and drawing both stacks the two
            # labels into a smeared "180".
            ax.set_thetagrids(np.arange(-180, 180, 30))
            # Value placed opposite the angle (normal_range_figure.m:161).
            ax.text(
                math.radians(-value), -0.3, format_matlab(value, 1),
                color=line_color, fontweight="bold", ha="center",
            )  # fmt: skip
        else:
            ax.set_thetamin(0)
            ax.set_thetamax(180)
            ax.set_thetagrids(
                np.arange(0, 181, 15),
                ["0", "", "30", "", "60", "", "90", "", "120", "", "150", "", "180"],
            )
            # Below the semicircle's flat edge, with a gap so it clears the chart.
            ax.text(
                math.radians(270), 0.32, format_matlab(value, 1),
                color=line_color, fontweight="bold", ha="center",
            )  # fmt: skip

        # Gray band-limit labels just outside the wedge edges.
        ax.text(
            math.radians(lln - 10), 0.8, format_matlab(lln, 1), color=_GRAY, ha="center"
        )
        ax.text(
            math.radians(uln + 10), 0.8, format_matlab(uln, 1), color=_GRAY, ha="center"
        )

        ax.set_title(label, color=fg)
        ax.tick_params(colors=fg)
        ax.grid(color=_GRID)
        for spine in ax.spines.values():
            spine.set_color(_GRID)  # outline gray, matching the grid
        ax.set_axisbelow(False)  # Layer='top'


__all__ = ["NormalRangesCanvas"]
