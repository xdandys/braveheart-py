"""Per-beat SVG / SAI statistics for the X/Y/Z Stats figure (``xyz_stats.m``).

The X/Y/Z Stats diagnostic popup plots, for one lead, the Spatial Ventricular
Gradient (SVG) and Sum Absolute Integral (SAI) of *every* beat. Those per-beat
vectors are not produced anywhere else in the pipeline — :class:`VCGCalc` carries
only the *median-beat* SVG/SAI — so this leaf ports ``xyz_stats.m``'s two per-beat
loops (``original/xyz_stats.m:52-76``) as a headless, golden-tested function the GUI
controller merely calls (the "no computation in ``gui/``" rule, ``PORTING-GUI.md`` §3).

The building blocks are already golden: SAI is :func:`~braveheart.math.vectors.saiqrst`
per beat; SVG is ``sample_time * trapz`` of each lead over ``[Q, Tend]``. This function
is the faithful composition, pinned against MATLAB R2026a by
``tests/metrics/test_xyz_stats.py``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

import numpy as np
import numpy.typing as npt

from braveheart.math.vectors import saiqrst

if TYPE_CHECKING:
    from braveheart.core import VCG, Beats


class XyzBeatStats(NamedTuple):
    """Per-beat SVG / SAI arrays from :func:`xyz_beat_stats` (one entry per beat).

    ``svg_*`` are ``sample_time * trapz(lead[Q:Tend])`` (mV·ms); ``sai_*`` are
    :func:`saiqrst` over the same window (mV·ms). Beats with a NaN ``Tend`` (or
    ``Q``) are ``nan`` throughout, matching ``xyz_stats.m``.
    """

    svg_x: npt.NDArray[np.float64]
    svg_y: npt.NDArray[np.float64]
    svg_z: npt.NDArray[np.float64]
    sai_x: npt.NDArray[np.float64]
    sai_y: npt.NDArray[np.float64]
    sai_z: npt.NDArray[np.float64]
    sai_vm: npt.NDArray[np.float64]


def xyz_beat_stats(
    vcg: VCG, beats: Beats, sample_time: float, baseline_flag: str
) -> XyzBeatStats:
    """Per-beat SVG (X/Y/Z) and SAI (X/Y/Z/VM) over every beat (``xyz_stats.m``).

    ``vcg`` supplies the full-length X/Y/Z/VM leads; ``beats`` supplies the 0-based
    fiducials — each beat is integrated over ``[Q, Tend]`` inclusive (MATLAB's
    ``Q(i):Tend(i)``). ``baseline_flag`` selects :func:`saiqrst`'s baseline reference
    (``aps.baseline_flag``). Returns a :class:`XyzBeatStats` of seven ``N``-length
    arrays; a beat whose ``Tend``/``Q`` is NaN yields NaN everywhere for that beat.
    """
    x = np.asarray(vcg.X, dtype=float).ravel()
    y = np.asarray(vcg.Y, dtype=float).ravel()
    z = np.asarray(vcg.Z, dtype=float).ravel()
    vm = np.asarray(vcg.VM, dtype=float).ravel()

    q_arr = np.asarray(beats.Q, dtype=float).ravel()
    tend_arr = np.asarray(beats.Tend, dtype=float).ravel()
    n = q_arr.size

    svg_x = np.full(n, np.nan)
    svg_y = np.full(n, np.nan)
    svg_z = np.full(n, np.nan)
    sai_x = np.full(n, np.nan)
    sai_y = np.full(n, np.nan)
    sai_z = np.full(n, np.nan)
    sai_vm = np.full(n, np.nan)

    for i in range(n):
        if np.isnan(tend_arr[i]) or np.isnan(q_arr[i]):
            continue
        q = int(q_arr[i])
        tend = int(tend_arr[i])
        # MATLAB Q(i):Tend(i) is 1-based inclusive; 0-based inclusive is [q:tend+1].
        win = slice(q, tend + 1)
        sai_x[i], sai_y[i], sai_z[i], sai_vm[i] = saiqrst(
            x[win], y[win], z[win], vm[win], sample_time, baseline_flag
        )
        svg_x[i] = sample_time * float(np.trapezoid(x[win]))
        svg_y[i] = sample_time * float(np.trapezoid(y[win]))
        svg_z[i] = sample_time * float(np.trapezoid(z[win]))

    return XyzBeatStats(svg_x, svg_y, svg_z, sai_x, sai_y, sai_z, sai_vm)


__all__ = ["XyzBeatStats", "xyz_beat_stats"]
