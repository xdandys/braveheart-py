"""Headless summary-figure renderer (``summary_figure.m`` / ``batch_calc.m:345``).

The one-page report MATLAB saves per file during a batch (``batchout.sumfig``) and
shows behind the GUI's Section-7 **Summary** button. A 7-row figure: the top 3/7 is
the median VCG beat (VM + X/Y/Z overlaid, Qon/Qoff/Tend markers, ±0.05 mV lines, and
a text block of X/Y/Z cross-correlation, good-quality probability, QRS, QT); the
bottom four rows are full-length X / Y / Z / VM rhythm strips with R-peak dots and
``PVC``/``Out`` labels at removed-beat locations.

This module is **Qt-free and pyplot-free** so it can render inside batch worker
processes (``run_batch``): :func:`render_summary_figure` only *draws* onto a
caller-supplied matplotlib ``Figure`` (no matplotlib import needed), and
:func:`save_summary_png` builds a bare ``Figure`` + Agg canvas (matplotlib imported
lazily, like ``openpyxl`` in ``serialize.py``). The GUI's ``SummaryCanvas`` (G2)
delegates its drawing here so there is a single implementation; it passes theme
colors, the batch path passes the fixed light set.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from pathlib import Path

    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

    from braveheart.annotate.median import CorrelationTest
    from braveheart.core import VCG, Beats
    from braveheart.metrics import Quality
    from braveheart.pipeline.batch_calc import BatchOutput

# Theme-invariant colors hardcoded at the MATLAB plot sites (summary_figure.m):
# Y / Z are default-ColorOrder rows 2 / 3; Tend + the X zero-line are red.
_Y_COLOR = (0.8500, 0.3250, 0.0980)  # orange
_Z_COLOR = (0.9290, 0.6940, 0.1250)  # yellow
_TEND_COLOR = (1.0, 0.0, 0.0)  # red

# Line widths (summary_figure.m): VM 2, X/Y/Z 1.2, fiducials 1.15; strips 1 / zero 0.5.
_VM_LW = 2.0
_XYZ_LW = 1.2
_FIDUCIAL_LW = 1.15
_STRIP_LW = 1.0
_ZERO_LW = 0.5
_REF_MV = 0.05
_SCATTER_SIZE = 36
_TEXT_FONT = 12
_LABEL_FONT = 10

RGB = tuple[float, float, float]


@dataclass(frozen=True)
class SummaryColors:
    """The theme-variable colors the summary figure needs (RGB, 0..1).

    Everything else (Y/Z traces, Tend, the ±0.05 lines) is theme-invariant and
    hardcoded above, matching ``summary_figure.m``.
    """

    fg: RGB  # axes/text/X foreground (MATLAB txtcolor / vert_lines)
    vm: RGB  # VM trace + VM strip (xyz_ecg)
    qrs_end: RGB  # Qoff / QRS-End vertical (blue_text)
    bg: RGB  # figure + legend background (fig_bg)
    marker: RGB  # R-peak scatter dots (full_vcg_marker)


#: On-white default, matching MATLAB's saved figures (used by the batch path).
LIGHT = SummaryColors(
    fg=(0.0, 0.0, 0.0),
    vm=(0.0, 0.4470, 0.7410),
    qrs_end=(0.0, 0.0, 1.0),
    bg=(1.0, 1.0, 1.0),
    marker=(1.0, 0.0, 1.0),
)


def build_summary_axes(fig: Figure) -> tuple[Axes, list[Axes]]:
    """Add the 7-row gridspec to ``fig`` and return ``(ax_top, ax_strips)``.

    The median beat spans rows 0-2, the four rhythm strips take rows 3-6. Callers that
    reuse persistent axes (the GUI canvas) call this once; :func:`render_summary_figure`
    calls it per render.
    """
    gs = fig.add_gridspec(7, 1, hspace=0.55)
    ax_top = fig.add_subplot(gs[0:3])
    ax_strips = [fig.add_subplot(gs[3 + i]) for i in range(4)]
    fig.subplots_adjust(left=0.06, right=0.995, top=0.95, bottom=0.06)
    return ax_top, ax_strips


def draw_summary(
    ax_top: Axes,
    ax_strips: list[Axes],
    *,
    median_vcg: VCG,
    medianbeat: Beats,
    vcg: VCG,
    beats: Beats,
    correlation_test: CorrelationTest | None,
    quality: Quality | None,
    title: str,
    colors: SummaryColors,
) -> None:
    """Draw the summary report onto the given axes (each cleared first).

    Pure matplotlib on the passed axes — no pyplot, no Qt. Both the GUI
    ``SummaryCanvas`` (persistent axes) and the batch PNG path call this, so the
    drawing lives in exactly one place.
    """
    for ax in (ax_top, *ax_strips):
        ax.clear()
        ax.set_facecolor(colors.bg)
    _draw_median(
        ax_top, median_vcg, medianbeat, correlation_test, quality, title, colors
    )
    _draw_strips(ax_strips, vcg, beats, colors)


def render_summary_figure(
    fig: Figure,
    *,
    median_vcg: VCG,
    medianbeat: Beats,
    vcg: VCG,
    beats: Beats,
    correlation_test: CorrelationTest | None,
    quality: Quality | None,
    title: str,
    colors: SummaryColors,
) -> None:
    """Draw the 7-row summary report onto ``fig`` (cleared first, axes created).

    The standalone entry point (batch PNG, pop-out); the GUI canvas instead reuses
    persistent axes via :func:`build_summary_axes` + :func:`draw_summary`.
    """
    fig.clear()
    fig.set_facecolor(colors.bg)
    ax_top, ax_strips = build_summary_axes(fig)
    draw_summary(
        ax_top,
        ax_strips,
        median_vcg=median_vcg,
        medianbeat=medianbeat,
        vcg=vcg,
        beats=beats,
        correlation_test=correlation_test,
        quality=quality,
        title=title,
        colors=colors,
    )


def save_summary_png(
    batchout: BatchOutput,
    title: str,
    path: str | Path,
    *,
    colors: SummaryColors = LIGHT,
) -> Path:
    """Render ``batchout``'s summary figure to a PNG at ``path``; return the path.

    Builds a standalone ``Figure`` + Agg canvas (matplotlib imported lazily) so it is
    safe in headless / worker-process contexts. Reads the same fields the GUI
    ``SummaryCanvas`` does, straight off the batch output.
    """
    from pathlib import Path as _Path

    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure as _Figure

    fig = _Figure(figsize=(12, 9), dpi=100)
    FigureCanvasAgg(fig)
    render_summary_figure(
        fig,
        median_vcg=batchout.medianvcg1,
        medianbeat=batchout.medianbeat,
        vcg=batchout.filtered_vcg,
        beats=batchout.beats_final,
        correlation_test=batchout.correlation_test,
        quality=batchout.quality,
        title=title,
        colors=colors,
    )
    out = _Path(path)
    fig.savefig(out, facecolor=colors.bg)
    return out


# -- drawing (ported verbatim from gui/plots/summary.py) -----------------------


def _draw_median(
    ax: Axes,
    median_vcg: VCG,
    medianbeat: Beats,
    corr: CorrelationTest | None,
    quality: Quality | None,
    title: str,
    colors: SummaryColors,
) -> None:
    fg = colors.fg
    x = np.asarray(median_vcg.X).ravel()
    y = np.asarray(median_vcg.Y).ravel()
    z = np.asarray(median_vcg.Z).ravel()
    vm = np.asarray(median_vcg.VM).ravel()
    n = vm.size
    t = np.arange(n)
    stacked = np.concatenate([x, y, z, vm])
    max_line = float(np.max(stacked))
    min_line = float(np.min(stacked))

    # VM first so it sits behind X/Y/Z (matching the MATLAB plot order).
    (h_vm,) = ax.plot(t, vm, color=colors.vm, linewidth=_VM_LW, label="VM")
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
        [qoff, qoff], [min_line, max_line], color=colors.qrs_end,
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
    ax.text(
        peak + round(100 * (hz / 1000)),
        0.8 * vm[peak],
        text_string,
        fontsize=_TEXT_FONT,
        color=fg,
        verticalalignment="top",
    )

    ax.set_ylabel("mV", fontweight="bold", color=fg)
    ax.set_title(title, color=fg)
    ax.set_xlim(0, n)
    _style_axis(ax, fg)
    ax.legend(
        handles=[h_vm, h_x, h_y, h_z, h_qon, h_qoff, h_toff, h_dot],
        labelcolor=fg,
        facecolor=colors.bg,
        edgecolor=fg,
    )


def _draw_strips(
    axes: list[Axes], vcg: VCG, beats: Beats, colors: SummaryColors
) -> None:
    fg = colors.fg
    qrs = beats.QRS.astype(int)
    pvc = beats.QRS_rem_pvc.astype(int)
    outlier = beats.QRS_rem_outlier.astype(int)

    # (lead, trace color, y-label, zero color | None): X fg / Y-Z hardcoded / VM vm.
    strips = (
        ("X", fg, "X (mV)", _TEND_COLOR),
        ("Y", _Y_COLOR, "Y (mV)", fg),
        ("Z", _Z_COLOR, "Z (mV)", fg),
        ("VM", colors.vm, "VM (mV)", None),
    )
    for ax, (lead, trace_color, ylabel, zero_color) in zip(axes, strips, strict=True):
        sig = np.asarray(getattr(vcg, lead)).ravel()
        n = sig.size
        ax.plot(np.arange(n), sig, color=trace_color, linewidth=_STRIP_LW)
        ax.scatter(qrs, sig[qrs], s=_SCATTER_SIZE, color=colors.marker)

        if zero_color is not None:
            ax.plot(
                [0, n], [0, 0], color=zero_color, linestyle="--", linewidth=_ZERO_LW
            )

        lo, hi = float(np.min(sig)), float(np.max(sig))
        scale = abs(hi - lo)
        ymin, ymax = lo - 0.1 * scale, hi + 0.1 * scale
        ax.set_ylim(ymin, ymax)
        ax.set_xlim(0, n)

        _label_beats(ax, pvc, sig, " PVC", fg, ymin, ymax)
        _label_beats(ax, outlier, sig, " Out", fg, ymin, ymax)
        ax.set_xticks(np.arange(0, n + 1, 1000))
        ax.set_yticklabels([])
        ax.set_ylabel(ylabel, color=fg)
        _style_axis(ax, fg)
        if lead == "VM":
            ax.set_xlabel("Samples", color=fg)


def _label_beats(
    ax: Axes,
    indices: np.ndarray,
    sig: np.ndarray,
    text: str,
    fg: RGB,
    ymin: float,
    ymax: float,
) -> None:
    """Draw a `PVC`/`Out` label at each beat, keeping it inside the strip box.

    The label's vertical direction adapts to the beat's polarity so the Z lead's
    downward R-peaks don't push it off the bottom edge (summary_figure.m).
    """
    midpoint = 0.5 * (ymin + ymax)
    for idx in indices:
        va = "top" if sig[idx] > midpoint else "bottom"
        ax.text(
            idx, sig[idx], text, fontsize=_LABEL_FONT, color=fg,
            verticalalignment=va, clip_on=True,
        )  # fmt: skip


def _style_axis(ax: Axes, fg: RGB) -> None:
    """Recolor spines + ticks + tick labels to the theme foreground."""
    for spine in ax.spines.values():
        spine.set_color(fg)
    ax.tick_params(axis="both", which="both", colors=fg)


__all__ = [
    "LIGHT",
    "SummaryColors",
    "build_summary_axes",
    "draw_summary",
    "render_summary_figure",
    "save_summary_png",
]
