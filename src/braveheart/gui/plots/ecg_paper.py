"""Section-7 ECG-paper figures (``PORTING-GUI.md`` G1).

The three "View/Save ECGs & Figures" viewers that render on simulated ECG paper —
ports of ``view_12lead_ecg.m`` / ``view_xyz_ecg.m`` / ``view_median12lead_ecg.m``.
Unlike the embedded Section-2 rhythm strip (``LeadPanel``) and Section-4 median panel
(``MedianBeats``), these are single-axis printout displays: every lead is stacked
vertically with a fixed mV offset, a 1 mV / 200 ms calibration pulse is prepended to
each trace, a red/pink ECG-paper grid is drawn manually (gated by the Section-7
Gridlines dropdown), a white paper rectangle sits behind, the data aspect is locked
square (200 ms ≡ 0.5 mV), and there are no R-peak or fiducial markers.

Pure view logic — every sample is read straight from already-golden ``AppState`` data
(``ecg`` / ``vcg`` / ``median_12l`` / ``median_vcg``); nothing is recomputed. The
right-click Save-.png / Pop-Out contract is inherited from :class:`MplCanvas`.

The grid + paper are **theme-invariant** (white paper, black traces, pink/salmon grid —
an ECG printout looks the same in dark mode); only the figure surround and the
labels/title follow the active :class:`~braveheart.gui.theme.Palette`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
from matplotlib.collections import LineCollection
from matplotlib.patches import Rectangle

from braveheart.gui.plots.mpl_canvas import MplCanvas

if TYPE_CHECKING:
    import numpy.typing as npt
    from matplotlib.axes import Axes

    from braveheart.gui.controller import Controller
    from braveheart.gui.theme import Palette

# Grid colors, hardcoded in the MATLAB drawing functions (theme-invariant): minor pink,
# major salmon, both at linewidth 0.8. White paper + black traces are constant too.
_GRID_MINOR = (0.9373, 0.6667, 0.6667)
_GRID_MAJOR = (0.9020, 0.3922, 0.3922)
_GRID_LW = 0.8
_PAPER_WHITE = (1.0, 1.0, 1.0)
_TRACE_BLACK = (0.0, 0.0, 0.0)
_TRACE_LW = 1.0

# ECG-paper grid spacing: 0.5 mV / 0.1 mV vertical, 200 ms / 40 ms horizontal.
_Y_LARGE = 0.5
_Y_SMALL = 0.1
_X_LARGE_MS = 200.0
_X_SMALL_MS = 40.0

# The empty left gutter (samples) that holds the lead labels (MATLAB xlim left = -400,
# labels drawn at x = -250).
_LEFT_MARGIN = 400.0
_LABEL_X = -250.0
_LABEL_FONT = 10
_TITLE_FONT = 14


def _mround(x: float) -> int:
    """MATLAB ``round`` (half away from zero); ``np.round`` is banker's, disagreeing."""
    return int(math.floor(x + 0.5)) if x >= 0 else int(math.ceil(x - 0.5))


def _cal_pulse(sample_time: float) -> npt.NDArray[np.float64]:
    """The 1 mV / 200 ms calibration square wave prepended to each trace.

    Layout (samples): 100 leading NaN, a quarter-pulse baseline at 0, the 1 mV pulse, a
    quarter-pulse baseline, 50 trailing NaN — the ``view_12lead_ecg.m`` ``sqwave``.
    The caller adds the lead's first sample so the pulse sits at the trace start level.
    """
    full = _mround(_X_LARGE_MS / sample_time)  # samples in 200 ms
    quarter = _mround(_X_LARGE_MS / sample_time / 4)
    return np.concatenate(
        [
            np.full(100, np.nan),
            np.zeros(quarter),
            np.ones(full),
            np.zeros(quarter),
            np.full(50, np.nan),
        ]
    )


@dataclass
class _PaperLayout:
    """Everything :meth:`EcgPaperCanvas.refresh` needs to draw one figure.

    ``traces``/``labels`` are already in final data coordinates (y-offset applied).
    ``x_large`` also fixes the square aspect (``x_large / 0.5``); ``paper_width`` is the
    white-rectangle extent; ``xmax`` is the right ``xlim`` (the trace length).
    """

    traces: list[tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]]
    labels: list[tuple[float, float, str]]
    yceil: float
    paper_width: float
    xmax: float
    x_small: float
    x_large: float


class EcgPaperCanvas(MplCanvas):
    """Shared base for the three ECG-paper viewers (template method: ``_layout``).

    Subclasses build the trace/label geometry in :meth:`_layout`; the base draws the
    paper, grid, traces, labels, title, and locks the square aspect. The Gridlines
    dropdown value is snapshotted into ``_majorgrid``/``_minorgrid`` at construction
    (MATLAB reads ``grid_popup`` in the launch callback), so a ``refresh`` keeps it.
    """

    #: Appended to the file stem for the exported PNG (= the MATLAB save suffix).
    _EXPORT_SUFFIX = ""
    #: Human name shown in the window title bar and (via the stem) the figure title.
    _FIGURE_NAME = "ECG"
    #: Standalone-window size (MATLAB ``center_gui_figure(...)`` per figure).
    _WINDOW_SIZE = (1000, 600)

    def __init__(
        self, controller: Controller, majorgrid: bool = True, minorgrid: bool = True
    ) -> None:
        # Set before super().__init__: MplCanvas.__init__ calls _build → refresh →
        # _layout, and refresh reads these two flags.
        self._majorgrid = majorgrid
        self._minorgrid = minorgrid
        super().__init__(controller)

    # -- chart contract / window -----------------------------------------------

    def export_name(self) -> str:
        return f"{super().export_name()}{self._EXPORT_SUFFIX}"

    def preferred_window_size(self) -> tuple[int, int]:
        return self._WINDOW_SIZE

    def window_title(self) -> str:
        filename = self.controller.state.filename
        stem = Path(filename).stem if filename else "figure"
        return f"{stem} — {self._FIGURE_NAME}"

    def _make_twin(self) -> EcgPaperCanvas:
        return type(self)(self.controller, self._majorgrid, self._minorgrid)

    # -- drawing ---------------------------------------------------------------

    def _build(self) -> None:
        self._ax = self._figure.subplots()
        # Leave a top strip for the title; the rest is paper. The square aspect (set in
        # refresh) centers the data within whatever box remains.
        self._figure.subplots_adjust(left=0.015, right=0.985, top=0.94, bottom=0.02)
        self.refresh()

    def refresh(self) -> None:
        ax = self._ax
        ax.clear()
        self._apply_bg()
        palette = self.plot_palette
        ax.set_facecolor(palette.fig_bg)
        layout = self._layout()
        if layout is None:
            # Blank in the theme background until the required data is present.
            ax.axis("off")
            self.draw()  # type: ignore[no-untyped-call]
            return

        # White paper behind everything (MATLAB circshifts the rectangle to the back).
        ax.add_patch(
            Rectangle(
                (0.0, 0.0),
                layout.paper_width,
                layout.yceil,
                facecolor=_PAPER_WHITE,
                edgecolor="none",
                zorder=0,
            )
        )
        self._draw_grid(ax, layout)
        for x, y in layout.traces:
            ax.plot(x, y, color=_TRACE_BLACK, linewidth=_TRACE_LW, zorder=3)
        fg = palette.vert_lines
        label_color = self._label_color(palette)
        for lx, ly, text in layout.labels:
            ax.text(lx, ly, text, color=label_color, fontsize=_LABEL_FONT, zorder=4)

        ax.set_xlim(-_LEFT_MARGIN, layout.xmax)
        ax.set_ylim(0.0, layout.yceil)
        # Square ECG boxes: 200 ms (x) locked against 0.5 mV (y) = MATLAB daspect.
        ax.set_aspect(layout.x_large / _Y_LARGE)
        ax.axis("off")
        if self.controller.state.filename:
            ax.set_title(
                self.window_title(), color=fg, fontweight="bold", fontsize=_TITLE_FONT
            )
        self.draw()  # type: ignore[no-untyped-call]

    def _draw_grid(self, ax: Axes, layout: _PaperLayout) -> None:
        """Two manual line collections (minor then major), each gated by its flag.

        Verticals span ``[0, yceil]`` at the small/large x spacing; horizontals span
        ``[0, xmax]`` at the small/large mV spacing — confined to the paper, never the
        label gutter. Same 0.8 linewidth; only the color distinguishes minor from major.
        """
        if self._minorgrid:
            self._add_collection(
                ax,
                self._grid_segments(layout, layout.x_small, _Y_SMALL),
                _GRID_MINOR,
                zorder=1,
            )
        if self._majorgrid:
            self._add_collection(
                ax,
                self._grid_segments(layout, layout.x_large, _Y_LARGE),
                _GRID_MAJOR,
                zorder=2,
            )

    @staticmethod
    def _grid_segments(
        layout: _PaperLayout, x_step: float, y_step: float
    ) -> list[list[tuple[float, float]]]:
        yceil, xmax = layout.yceil, layout.xmax
        segments: list[list[tuple[float, float]]] = []
        for i in range(int(math.ceil(xmax / x_step)) + 1):
            x = i * x_step
            segments.append([(x, 0.0), (x, yceil)])
        for i in range(int(round(yceil / y_step)) + 1):
            y = i * y_step
            segments.append([(0.0, y), (xmax, y)])
        return segments

    @staticmethod
    def _add_collection(
        ax: Axes,
        segments: list[list[tuple[float, float]]],
        color: tuple[float, float, float],
        *,
        zorder: int,
    ) -> None:
        if segments:
            ax.add_collection(
                LineCollection(
                    segments, colors=[color], linewidths=_GRID_LW, zorder=zorder
                )
            )

    # -- subclass hooks --------------------------------------------------------

    def _label_color(self, palette: Palette) -> tuple[float, float, float]:
        """Lead-label color. Stacked figures label in the dark gutter → theme foreground
        (= MATLAB ``Color=colors.txtcolor``); the median tile labels on the white paper,
        so it overrides to black (MATLAB passes no Color arg there)."""
        return palette.vert_lines

    def _layout(self) -> _PaperLayout | None:
        """Build the trace/label geometry, or ``None`` until the data is loaded."""
        raise NotImplementedError


# The 12 standard leads in clinical display order (MATLAB reorders the augmented leads:
# view_12lead_ecg.m renames fn_ecg{6..8} to avR/avL/avF). Top-to-bottom on the page.
_TWELVE_ORDER: tuple[str, ...] = (
    "I", "II", "III", "avR", "avL", "avF",
    "V1", "V2", "V3", "V4", "V5", "V6",
)  # fmt: skip

# The X,Y,Z VCG figure's four traces, top-to-bottom.
_XYZ_ORDER: tuple[str, ...] = ("X", "Y", "Z", "VM")


def _stacked_layout(
    order: tuple[str, ...],
    signal: object,
    sample_time: float,
    yceil: float,
    *,
    tail: int = 0,
) -> _PaperLayout:
    """Shared builder for the two full-length stacked figures (12-lead + X,Y,Z).

    Each lead becomes ``[pulse+lead[0], lead, tail·NaN]`` and is stacked 2 mV apart, top
    lead first. A single global shift (from the bottom lead) lifts the whole stack
    clear of zero (``view_12lead_ecg.m`` lines 140-144).
    """
    pulse = _cal_pulse(sample_time)
    tail_nan = np.full(tail, np.nan)
    rows = [
        np.concatenate([pulse + lead[0], lead, tail_nan])
        for lead in (
            np.asarray(getattr(signal, name), dtype=np.float64).ravel()
            for name in order
        )
    ]
    rowlen = rows[0].size
    x = np.arange(rowlen, dtype=np.float64)
    x_large = _X_LARGE_MS / sample_time
    x_small = _X_SMALL_MS / sample_time
    # The whole stack is shifted so the bottom lead's minimum sits at +0.2 mV.
    shift = 0.2 - float(np.nanmin(rows[-1]))

    n = len(rows)
    traces: list[tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]] = []
    labels: list[tuple[float, float, str]] = []
    for k, row in enumerate(rows):
        offset = (
            2.0 * (n - 1 - k) + shift
        )  # k=0 (top lead) highest, last lead at the bottom
        traces.append((x, row + offset))
        labels.append((_LABEL_X, float(row[100]) + 0.5 + offset, order[k]))

    paper_width = math.ceil(rowlen / x_large) * x_large
    return _PaperLayout(
        traces, labels, yceil, paper_width, float(rowlen), x_small, x_large
    )


class TwelveLeadCanvas(EcgPaperCanvas):
    """12-Lead ECG viewer (``view_12lead_ecg.m``) — the filtered ``state.ecg``."""

    _EXPORT_SUFFIX = "_12lead_ecg"
    _FIGURE_NAME = "12-Lead ECG"
    _WINDOW_SIZE = (1150, 1050)
    _YCEIL = 24.0

    def _layout(self) -> _PaperLayout | None:
        ecg = self.controller.state.ecg
        if ecg is None:
            return None
        return _stacked_layout(_TWELVE_ORDER, ecg, ecg.sample_time(), self._YCEIL)


class XyzEcgCanvas(EcgPaperCanvas):
    """X,Y,Z VCG viewer (``view_xyz_ecg.m``) — ``state.vcg`` (X/Y/Z/VM stacked)."""

    _EXPORT_SUFFIX = "_xyz_ecg"
    _FIGURE_NAME = "X,Y,Z VCG"
    _WINDOW_SIZE = (1200, 500)
    _YCEIL = 8.0

    def _layout(self) -> _PaperLayout | None:
        vcg = self.controller.state.vcg
        if vcg is None:
            return None
        # MATLAB appends an extra 50-sample NaN pad to each X,Y,Z row.
        return _stacked_layout(_XYZ_ORDER, vcg, vcg.sample_time(), self._YCEIL, tail=50)


# The Median Beats 4x4 tile, bottom row to top row; each row's four columns are median
# beats laid side-by-side. Signal names are explicit (X/Y/Z/VM come from median_vcg, the
# rest from median_12l) so nothing depends on the library's lead field order
# (= view_median12lead_ecg.m new_ecg rows 1-4 + the fn{...} label indices).
_MEDIAN_ROWS: tuple[tuple[str, ...], ...] = (
    ("X", "Y", "Z", "VM"),
    ("V3", "V4", "V5", "V6"),
    ("avL", "avR", "V1", "V2"),
    ("I", "II", "III", "avF"),
)
_VCG_LEADS = frozenset({"X", "Y", "Z", "VM"})
#: NaN gap between adjacent beats and after the leading pulse (MATLAB nan(300)/nan(50)).
_BEAT_GAP = 300
_ROW_LEAD_GAP = 50


class MedianEcgCanvas(EcgPaperCanvas):
    """Median Beats viewer (``view_median12lead_ecg.m``) — a 4x4 tile of median beats.

    Needs both ``state.median_12l`` (the 12 ECG leads) and ``state.median_vcg``
    (X/Y/Z/VM), so it is blank until Calculate runs. Rows use dynamic vertical spacers
    (``|max-min|`` per row) rather than the fixed 2 mV of the stacked figures.
    """

    _EXPORT_SUFFIX = "_median_beats"
    _FIGURE_NAME = "Median Beats"
    _WINDOW_SIZE = (1000, 500)

    def _label_color(self, palette: Palette) -> tuple[float, float, float]:
        # Column labels sit on the white paper, so they are always black (MATLAB draws
        # them with no Color arg) — a theme-foreground white would vanish in dark mode.
        return _TRACE_BLACK

    def _layout(self) -> _PaperLayout | None:
        ecg = self.controller.state.median_12l
        vcg = self.controller.state.median_vcg
        if ecg is None or vcg is None:
            return None
        sample_time = ecg.sample_time()
        pulse = _cal_pulse(sample_time)
        gap = np.full(_BEAT_GAP, np.nan)
        lead_gap = np.full(_ROW_LEAD_GAP, np.nan)

        def beat(name: str) -> npt.NDArray[np.float64]:
            source = vcg if name in _VCG_LEADS else ecg
            return np.asarray(getattr(source, name), dtype=np.float64).ravel()

        rows: list[npt.NDArray[np.float64]] = []
        for names in _MEDIAN_ROWS:
            parts: list[npt.NDArray[np.float64]] = [pulse, lead_gap]
            for name in names:
                parts.extend((beat(name), gap))
            rows.append(np.concatenate(parts))

        spacers = [float(np.nanmax(r) - np.nanmin(r)) for r in rows]
        mins = [float(np.nanmin(r)) for r in rows]
        yceil = sum(spacers) + 0.6
        rowlen = rows[0].size
        x = np.arange(rowlen, dtype=np.float64)
        x_large = _X_LARGE_MS / sample_time
        x_small = _X_SMALL_MS / sample_time

        beatlen = beat("I").size
        # Column label x-positions (MATLAB text(275,...) / text(350+len+225,...) / ...).
        col_x = (
            275.0,
            350.0 + beatlen + 225.0,
            350.0 + 2.0 * (beatlen + 225.0) + 75.0,
            350.0 + 3.0 * (beatlen + 225.0) + 150.0,
        )

        traces: list[tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]] = []
        labels: list[tuple[float, float, str]] = []
        cumulative = 0.0  # sum of the spacers of the rows already placed below this one
        for row, names, spacer, row_min in zip(
            rows, _MEDIAN_ROWS, spacers, mins, strict=True
        ):
            base = cumulative + abs(row_min) + 0.1
            traces.append((x, row + base))
            label_y = cumulative + abs(row_min) + 1.1
            for cx, name in zip(col_x, names, strict=True):
                labels.append((cx, label_y, name))
            cumulative += spacer

        paper_width = math.ceil(rowlen / x_large) * x_large
        return _PaperLayout(
            traces, labels, yceil, paper_width, float(rowlen), x_small, x_large
        )


__all__ = ["EcgPaperCanvas", "TwelveLeadCanvas", "XyzEcgCanvas", "MedianEcgCanvas"]
