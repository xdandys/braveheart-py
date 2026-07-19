"""VCG loop speed / acceleration over time (``original/speed_graph_gui.m``).

The per-sample speed and acceleration curves the VCG-Speed graph draws exist
nowhere reusable in the library: MATLAB computes them inline in the GUI figure
(``speed_graph_gui.m:59-81``), and :func:`~braveheart.metrics.geh.geh_calculations`
only keeps *scalar* reductions of a private ``speed_3d`` local. This module is the
``PORTING-GUI.md`` §3 compute-escape that pulls them out behind a clean function so
both the E3 Speed graph and the E2 loop-Speed overlay can call it.

**Not identical to GEH's speed block.** GEH computes ``speed_3d`` on the
origin-shifted, ``[Q, Tend]``-cropped coordinates; this computes it on the *raw,
full-length* median VCG leads, exactly as the MATLAB figure does. Because the
origin shift is a per-axis constant, first differences ``x(i+1)-x(i)`` are
identical, so the speed *values* agree with GEH — but the framing differs: this
array spans the whole median beat and uses absolute 1-based ``Q/S/Tend`` sample
indices for its windowed extrema (``test_speed.py`` pins both the MATLAB golden and
that agreement with ``VCGCalc.speed_qrs_max``).

**1-based indexing is load-bearing.** ``q``/``s``/``tend`` are the median beat's
1-based fiducial samples (``medianbeat.Q/S/Tend``), matching the
:func:`~braveheart.math.min_max_locs` window contract.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from braveheart.math import Extreme, min_max_locs


@dataclass(frozen=True)
class VcgSpeed:
    """Speed/acceleration curves + the four feature segments of the median beat.

    ``speed_3d`` (mV/ms) and ``accel_3d`` (mV/ms²) are full median-beat length with
    a leading ``NaN`` (no velocity at the first sample). The four :class:`Extreme`
    s carry 1-based absolute sample locations for the diamond/segment markers.
    """

    speed_3d: npt.NDArray[np.float64]
    accel_3d: npt.NDArray[np.float64]
    qrs_max: Extreme  # fastest QRS segment,  window [q+blank_q, s]
    t_max: Extreme  # fastest T segment,    window [s+blank_t, tend]
    accel_pos_max: Extreme  # max positive accel,   window [q+blank_q, n]
    accel_neg_max: Extreme  # max negative accel,   min_max_locs(-accel_3d, ...)


def vcg_speed(
    x: npt.ArrayLike,
    y: npt.ArrayLike,
    z: npt.ArrayLike,
    sample_time: float,
    q: int,
    s: int,
    tend: int,
    blank_q_ms: float,
    blank_t_ms: float,
) -> VcgSpeed:
    """Speed/accel of the median VCG loop + feature segments (``speed_graph_gui.m``).

    ``x/y/z`` are the *raw, full-length* median VCG leads (``median_vcg.X/Y/Z``);
    ``sample_time`` is ms/sample (``1000/hz``); ``q``/``s``/``tend`` are the 1-based
    QRS-onset / QRS-end / T-end fiducial samples; ``blank_q_ms``/``blank_t_ms`` are the
    QRS-onset / T-onset blanking windows in ms (``Annoparams.blanking_window_{q,t}``).
    """
    xs = np.asarray(x, dtype=float).ravel()
    ys = np.asarray(y, dtype=float).ravel()
    zs = np.asarray(z, dtype=float).ravel()
    n = xs.size

    # speed_3d(k) spans samples k-1 -> k; sample 1 = NaN (speed_graph_gui.m:59-63)
    speed_3d = np.zeros(n)
    dsq = (xs[1:] - xs[:-1]) ** 2 + (ys[1:] - ys[:-1]) ** 2 + (zs[1:] - zs[:-1]) ** 2
    speed_3d[1:] = np.sqrt(dsq) / sample_time
    speed_3d[0] = np.nan

    # accel_3d = d(speed)/dt, same segment convention, sample 1 = NaN (:70-74)
    accel_3d = np.full(n, np.nan)
    accel_3d[1:] = (speed_3d[1:] - speed_3d[:-1]) / sample_time

    # ms -> samples for the min_max_locs blanking offset (:56-57)
    blank_q = int(round(blank_q_ms / sample_time))
    blank_t = int(round(blank_t_ms / sample_time))
    hz = 1000.0 / sample_time

    # Feature segments (:77-81). QRS speed in [q+blank_q, s]; T speed in
    # [s+blank_t, tend]; positive/negative accel in [q+blank_q, n] (neg via -accel).
    qrs_max, _, _ = min_max_locs(speed_3d, q, s, blank_q, hz)
    t_max, _, _ = min_max_locs(speed_3d, s, tend, blank_t, hz)
    accel_pos_max, _, _ = min_max_locs(accel_3d, q, n, blank_q, hz)
    accel_neg_max, _, _ = min_max_locs(-accel_3d, q, n, blank_q, hz)

    return VcgSpeed(
        speed_3d=speed_3d,
        accel_3d=accel_3d,
        qrs_max=qrs_max,
        t_max=t_max,
        accel_pos_max=accel_pos_max,
        accel_neg_max=accel_neg_max,
    )


__all__ = ["VcgSpeed", "vcg_speed"]
