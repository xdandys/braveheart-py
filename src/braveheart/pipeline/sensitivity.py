"""Fiducial sensitivity analysis -- port of ``original/geh_sensitivity.m``.

The compute behind the GUI **Sensitivity** button
(``sensitivity_analysis_button_Callback`` in ``braveheart_gui.m``). It perturbs
each of the Q, S, and Tend fiducials of a median beat by ``-step .. +step``
samples, recomputes all 85 :class:`~braveheart.metrics.VCGCalc` metrics at every
shift, and reports how much each metric moves -- an annotation-robustness report,
*not* a display gain.

The output is MATLAB's ``full_data`` cell matrix (``list[list]``): a header row,
then, for each of Q / S / Tend, the ``2*step+1`` shift rows followed by a blank
line and eight per-column stat rows (Mean, Std Deviation, blank, Median, IQR,
blank, Max Change, % Max Change), with two blank spacer rows between blocks.
:func:`write_sensitivity_csv` serialises it exactly like MATLAB ``writecell``.

Homed in ``pipeline/`` (Qt-free, no file dialog) alongside ``summary_figure.py``
so the GUI merely calls it -- the one-rule "no computation in ``gui/``".
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import numpy.typing as npt

from braveheart.core import VCG, Annoparams, Beats
from braveheart.math.quantile import matlab_quantile
from braveheart.metrics import VCGCalc

# The blank-cell marker MATLAB writes for spacer lines and NaN stat cells
# (``blank_cell = {'.'}`` / ``geh_stats_cell(isnan) = {'.'}``).
_BLANK = "."

# The eight per-column stat-row labels, in MATLAB ``col`` order. The two `' '`
# rows are the ``nan(1,n)`` separators inside ``geh_stats_*`` (all-blank rows).
_STAT_LABELS = (
    "Mean",
    "Std Deviation",
    " ",
    "Median",
    "IQR",
    " ",
    "Max Change",
    "% Max Change",
)

# Cell = a float value, a note/label string, or the blank marker.
Cell = float | str
Row = list[Cell]


def _shifted(medianbeat: Beats, point: str, shift: int) -> Beats:
    """Shift one fiducial (``shift_q``/``shift_s``/``shift_tend``)."""
    if point == "Q":
        return medianbeat.shift_q(shift)
    if point == "S":
        return medianbeat.shift_s(shift)
    return medianbeat.shift_tend(shift)


def _note(point: str, shift: int, beat: Beats) -> str:
    """MATLAB ``strcat('shift Q', ' ', num2str(i), ' :    ', num2str(beatmatrix))``.

    Cosmetic label column; the beat-matrix samples are lifted to 1-based to match
    what MATLAB prints (the port stores 0-based fiducials).
    """
    bm = (beat.beatmatrix().ravel() + 1.0).astype(int)
    return f"shift {point} {shift} :    " + "  ".join(str(int(v)) for v in bm)


def _stat_rows(
    vals: npt.NDArray[np.float64], init: npt.NDArray[np.float64]
) -> list[Row]:
    """The 8 stat rows (label + 85 cells) for one Q/S/Tend block.

    ``vals`` is ``(2*step+1, 85)``; ``init`` the unshifted (i==0) row. Mirrors
    ``geh_stats_*`` in ``geh_sensitivity.m``: mean/std(ddof=1)/median propagate
    NaN (MATLAB default), ``iqr`` is the 75th-25th Hazen percentile
    (:func:`matlab_quantile`, NaN-omitting), and Max Change is the NaN-omitting
    max of ``|value - init|`` (MATLAB ``max``). ``% Max Change`` is
    ``|100 * maxchange / init|``.
    """
    n = vals.shape[1]
    with np.errstate(all="ignore"):
        mean = np.mean(vals, axis=0)
        std = np.std(vals, axis=0, ddof=1)
        median = np.median(vals, axis=0)
        iqr = np.array(
            [
                float(np.diff(matlab_quantile(vals[:, p], np.array([0.25, 0.75])))[0])
                for p in range(n)
            ]
        )
        maxchange = np.nanmax(np.abs(vals - init), axis=0)
        maxpct = np.abs(100.0 * maxchange / init)

    blank_stat = np.full(n, np.nan)
    matrix = np.vstack(
        [mean, std, blank_stat, median, iqr, blank_stat, maxchange, maxpct]
    )
    rows: list[Row] = []
    for label, stat_row in zip(_STAT_LABELS, matrix, strict=True):
        # MATLAB replaces every NaN stat cell with the blank marker '.'.
        cells: Row = [(_BLANK if np.isnan(v) else float(v)) for v in stat_row]
        rows.append([label, *cells])
    return rows


def build_sensitivity_table(
    median_vcg: VCG, medianbeat: Beats, aps: Annoparams, step: int
) -> list[Row]:
    """Build MATLAB's ``full_data`` cell matrix (``geh_sensitivity.m``).

    Sweeps Q, then S, then Tend over ``-step .. +step`` samples, recomputing
    :meth:`VCGCalc.from_beat` on ``median_vcg`` at every shift. Returns the row
    list (header + three Q/S/Tend blocks) ready for :func:`write_sensitivity_csv`.
    """
    labels = VCGCalc.labels()
    n = len(labels)
    header: Row = ["note", *labels]
    table: list[Row] = [header]

    shifts = list(range(-step, step + 1))
    blank: Row = [_BLANK] * (n + 1)

    for bi, point in enumerate(("Q", "S", "T")):
        shift_rows: list[Row] = []
        vals = np.empty((len(shifts), n), dtype=float)
        init = np.full(n, np.nan)
        for k, s in enumerate(shifts):
            beat = _shifted(medianbeat, point, s)
            v = VCGCalc.from_beat(median_vcg, beat, aps).values()
            vals[k] = v
            if s == 0:
                init = v
            shift_rows.append([_note(point, s, beat), *(float(x) for x in v)])

        table.extend(shift_rows)
        table.append(blank)
        table.extend(_stat_rows(vals, init))
        if bi < 2:
            table.append(blank)
            table.append(blank)

    return table


def _fmt(cell: Cell) -> str:
    """Format one cell: floats at MATLAB ``writecell`` precision (~%.15g)."""
    if isinstance(cell, str):
        return cell
    return f"{cell:.15g}"


def write_sensitivity_csv(path: str | Path, table: list[Row]) -> None:
    """Write ``full_data`` to CSV (= MATLAB ``writecell(full_data, filename)``)."""
    lines = [",".join(_fmt(c) for c in row) for row in table]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
