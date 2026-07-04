"""GEH (Global Electrical Heterogeneity) metrics (``original/GEH_calculations.m``).

:func:`geh_calculations` is a faithful, pure-array port of the MATLAB function:
given a median VCG already cropped to ``[Q, Tend]`` plus the 1-based QRS-end
index ``qend`` in that cropped frame, it returns the 73 GEH scalars as a
:class:`GEHResult`. :class:`~braveheart.metrics.vcg_calc.VCGCalc` wraps it and
adds the remaining loop/interval/quality fields.

**1-based indexing is load-bearing.** ``qend`` indexes the cropped frame the same
way the Stage-2 leaves (:func:`~braveheart.math.mean_vector`,
:func:`~braveheart.math.max_vector`, :func:`~braveheart.math.vm_integral`) expect;
the QRS and T windows deliberately overlap at ``qend``. Angles are in degrees.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from braveheart.core.annoparams import Annoparams
from braveheart.math import (
    max_vector,
    mean_vector,
    min_max_locs,
    saiqrst,
    shift_xyz,
    vm_integral,
)

_YD = np.array([0.0, 1.0, 0.0])  # frontal/sagittal reference (Y polar axis)


def _angle_between(u: npt.NDArray[np.float64], v: npt.NDArray[np.float64]) -> float:
    """Angle (degrees) between two 3-vectors, ``atan2(|u x v|, u . v)``.

    Matches both MATLAB forms used in ``GEH_calculations.m`` —
    ``atan2d(norm(cross),dot)`` and ``rad2deg(atan2(norm(cross),dot))`` — which are
    numerically identical.
    """
    cross = np.cross(u, v)
    return float(
        np.degrees(np.arctan2(float(np.linalg.norm(cross)), float(np.dot(u, v))))
    )


@dataclass(frozen=True)
class GEHResult:
    """The 73 scalar outputs of :func:`geh_calculations` (GEH_calculations.m:24)."""

    svg_x: float
    svg_y: float
    svg_z: float
    svg_area_mag: float
    sai_x: float
    sai_y: float
    sai_z: float
    sai_qrst: float
    svg_qrs_angle_area: float
    svg_qrs_angle_peak: float
    svg_t_angle_area: float
    svg_t_angle_peak: float
    svg_area_el: float
    svg_area_az: float
    svg_peak_el: float
    svg_peak_az: float
    q_peak_el: float
    t_peak_el: float
    q_peak_az: float
    t_peak_az: float
    q_area_el: float
    t_area_el: float
    q_area_az: float
    t_area_az: float
    qrst_angle_peak_frontal: float
    qrst_angle_area_frontal: float
    qrst_angle_area: float
    qrst_angle_peak: float
    sai_vm: float
    q_peak_mag: float
    t_peak_mag: float
    q_area_mag: float
    t_area_mag: float
    svg_peak_mag: float
    X_mid: float
    Y_mid: float
    Z_mid: float
    XQ_area: float
    YQ_area: float
    ZQ_area: float
    XT_area: float
    YT_area: float
    ZT_area: float
    XQ_peak: float
    YQ_peak: float
    ZQ_peak: float
    XT_peak: float
    YT_peak: float
    ZT_peak: float
    svg_svg_angle: float
    speed_max: float
    speed_min: float
    speed_med: float
    time_speed_max: float
    time_speed_min: float
    speed_qrs_max: float
    speed_qrs_min: float
    speed_qrs_med: float
    time_speed_qrs_max: float
    time_speed_qrs_min: float
    speed_t_max: float
    speed_t_min: float
    speed_t_med: float
    time_speed_t_max: float
    time_speed_t_min: float
    svg_area_qrs_peak_angle: float
    qrst_distance_area: float
    qrst_distance_peak: float
    VMQ_area: float
    VMT_area: float
    sti_qrst: float
    sti_qrs: float
    sti_t: float


def geh_calculations(
    x: npt.ArrayLike,
    y: npt.ArrayLike,
    z: npt.ArrayLike,
    vm: npt.ArrayLike,
    sample_time: float,
    qend: int,
    aps: Annoparams,
) -> GEHResult:
    """Compute the 73 GEH metrics on a cropped median VCG (``GEH_calculations.m``).

    ``x/y/z/vm`` are the median VCG leads cropped to ``[Q, Tend]``; ``sample_time``
    is ms/sample (``1000/hz``); ``qend`` is the 1-based QRS-end index in the
    cropped frame. ``aps`` supplies ``baseline_flag``/``origin_flag`` and the
    ``blanking_window_{q,t}`` speed-search guards.
    """
    x = np.asarray(x, dtype=float).ravel()
    y = np.asarray(y, dtype=float).ravel()
    z = np.asarray(z, dtype=float).ravel()
    vm = np.asarray(vm, dtype=float).ravel()

    baseline_flag = aps.baseline_flag
    origin_flag = aps.origin_flag
    # ms -> samples
    blanking_window_q = int(round(aps.blanking_window_q / sample_time))
    blanking_window_t = int(round(aps.blanking_window_t / sample_time))
    qend = int(qend)

    # SAI QRST -- uses x, y, z BEFORE the origin shift
    sai_x, sai_y, sai_z, sai_vm = saiqrst(x, y, z, vm, sample_time, baseline_flag)
    sai_qrst = sai_x + sai_y + sai_z

    # SVG / area (mean) vectors -- also before the origin shift
    xq_area, xt_area, yq_area, yt_area, zq_area, zt_area = mean_vector(
        x, y, z, sample_time, qend, baseline_flag
    )
    svg_x = xq_area + xt_area
    svg_y = yq_area + yt_area
    svg_z = zq_area + zt_area
    svg_area_mag = float(np.sqrt(svg_x**2 + svg_y**2 + svg_z**2))
    vector_q_mean = np.array([xq_area, yq_area, zq_area])
    vector_t_mean = np.array([xt_area, yt_area, zt_area])
    q_area_mag = float(np.sqrt(xq_area**2 + yq_area**2 + zq_area**2))
    t_area_mag = float(np.sqrt(xt_area**2 + yt_area**2 + zt_area**2))

    # Shift X, Y, Z to origin -- subsequent peak/speed calcs use the shifted coords
    sh = shift_xyz(x, y, z, origin_flag)
    x_mid, y_mid, z_mid = sh.x_mid, sh.y_mid, sh.z_mid
    xs, ys, zs = sh.x, sh.y, sh.z

    # Peak (max) vectors -- on shifted coords, origin (0,0,0)
    xq_peak, yq_peak, zq_peak, xt_peak, yt_peak, zt_peak = max_vector(
        xs, ys, zs, 0.0, 0.0, 0.0, sample_time, qend
    )
    vector_q_max = np.array([xq_peak, yq_peak, zq_peak])
    vector_t_max = np.array([xt_peak, yt_peak, zt_peak])
    q_peak_mag = float(np.sqrt(xq_peak**2 + yq_peak**2 + zq_peak**2))
    t_peak_mag = float(np.sqrt(xt_peak**2 + yt_peak**2 + zt_peak**2))
    svg_peak_mag = float(
        np.sqrt(
            (xq_peak + xt_peak) ** 2
            + (yq_peak + yt_peak) ** 2
            + (zq_peak + zt_peak) ** 2
        )
    )

    # QRST angles
    qrst_angle_peak = _angle_between(vector_q_max, vector_t_max)
    qrst_angle_area = _angle_between(vector_q_mean, vector_t_mean)

    # Spatial (elevation/azimuth) angles
    svg_mean_vector = np.array([svg_x, svg_y, svg_z])
    svg_max_vector = np.array([xq_peak + xt_peak, yq_peak + yt_peak, zq_peak + zt_peak])

    svg_area_el = _angle_between(svg_mean_vector, _YD)
    svg_area_az = float(np.degrees(np.arctan2(svg_z, svg_x)))
    svg_peak_el = _angle_between(svg_max_vector, _YD)
    svg_peak_az = float(np.degrees(np.arctan2(zq_peak + zt_peak, xq_peak + xt_peak)))
    q_peak_el = _angle_between(vector_q_max, _YD)
    t_peak_el = _angle_between(vector_t_max, _YD)
    q_peak_az = float(np.degrees(np.arctan2(zq_peak, xq_peak)))
    t_peak_az = float(np.degrees(np.arctan2(zt_peak, xt_peak)))
    q_area_el = _angle_between(vector_q_mean, _YD)
    t_area_el = _angle_between(vector_t_mean, _YD)
    q_area_az = float(np.degrees(np.arctan2(zq_area, xq_area)))
    t_area_az = float(np.degrees(np.arctan2(zt_area, xt_area)))

    # Spatial SVG angles
    svg_qrs_angle_area = _angle_between(svg_mean_vector, vector_q_mean)
    svg_qrs_angle_peak = _angle_between(svg_max_vector, vector_q_max)
    svg_t_angle_area = _angle_between(svg_mean_vector, vector_t_mean)
    svg_t_angle_peak = _angle_between(svg_max_vector, vector_t_max)
    svg_area_qrs_peak_angle = _angle_between(svg_mean_vector, vector_q_max)

    # QRST tip distances
    qrst_distance_area = float(np.linalg.norm(vector_q_mean - vector_t_mean))
    qrst_distance_peak = float(np.linalg.norm(vector_q_max - vector_t_max))

    # Frontal-plane QRST angles (z-component zeroed)
    q_max_frontal = np.array([xq_peak, yq_peak, 0.0])
    t_max_frontal = np.array([xt_peak, yt_peak, 0.0])
    q_mean_frontal = np.array([xq_area, yq_area, 0.0])
    t_mean_frontal = np.array([xt_area, yt_area, 0.0])
    qrst_angle_peak_frontal = _angle_between(q_max_frontal, t_max_frontal)
    qrst_angle_area_frontal = _angle_between(q_mean_frontal, t_mean_frontal)

    # SVG-SVG angle (area SVG vs peak SVG)
    svg_svg_angle = _angle_between(svg_mean_vector, svg_max_vector)

    # Speeds -- on shifted coords. speed_3d(n) spans samples n-1 -> n; sample 1 = NaN.
    n = xs.size
    speed_3d = np.zeros(n)
    dsq = (xs[1:] - xs[:-1]) ** 2 + (ys[1:] - ys[:-1]) ** 2 + (zs[1:] - zs[:-1]) ** 2
    speed_3d[1:] = np.sqrt(dsq) / sample_time
    speed_3d[0] = np.nan  # sample 1 is meaningless

    hz = 1000.0 / sample_time
    qrst_max, qrst_min, qrst_med = min_max_locs(speed_3d, 1, n, blanking_window_q, hz)
    qrs_max, qrs_min, qrs_med = min_max_locs(speed_3d, 1, qend, blanking_window_q, hz)
    t_max, t_min, t_med = min_max_locs(speed_3d, qend, n, blanking_window_t, hz)

    # Speed-time integrals -- speed_3d already carries sample_time, so no re-scale.
    speed_qrs = speed_3d[:qend]
    speed_t = speed_3d[qend - 1 :]  # MATLAB-parity: QRS/T overlap at qend
    sti_qrst = float(np.trapezoid(speed_3d[~np.isnan(speed_3d)]))
    sti_qrs = float(np.trapezoid(speed_qrs[~np.isnan(speed_qrs)]))
    sti_t = float(np.trapezoid(speed_t[~np.isnan(speed_t)]))

    # VM voltage-time integrals
    _, vmq_area, vmt_area = vm_integral(vm, qend, sample_time, baseline_flag)

    return GEHResult(
        svg_x=svg_x,
        svg_y=svg_y,
        svg_z=svg_z,
        svg_area_mag=svg_area_mag,
        sai_x=sai_x,
        sai_y=sai_y,
        sai_z=sai_z,
        sai_qrst=sai_qrst,
        svg_qrs_angle_area=svg_qrs_angle_area,
        svg_qrs_angle_peak=svg_qrs_angle_peak,
        svg_t_angle_area=svg_t_angle_area,
        svg_t_angle_peak=svg_t_angle_peak,
        svg_area_el=svg_area_el,
        svg_area_az=svg_area_az,
        svg_peak_el=svg_peak_el,
        svg_peak_az=svg_peak_az,
        q_peak_el=q_peak_el,
        t_peak_el=t_peak_el,
        q_peak_az=q_peak_az,
        t_peak_az=t_peak_az,
        q_area_el=q_area_el,
        t_area_el=t_area_el,
        q_area_az=q_area_az,
        t_area_az=t_area_az,
        qrst_angle_peak_frontal=qrst_angle_peak_frontal,
        qrst_angle_area_frontal=qrst_angle_area_frontal,
        qrst_angle_area=qrst_angle_area,
        qrst_angle_peak=qrst_angle_peak,
        sai_vm=sai_vm,
        q_peak_mag=q_peak_mag,
        t_peak_mag=t_peak_mag,
        q_area_mag=q_area_mag,
        t_area_mag=t_area_mag,
        svg_peak_mag=svg_peak_mag,
        X_mid=x_mid,
        Y_mid=y_mid,
        Z_mid=z_mid,
        XQ_area=xq_area,
        YQ_area=yq_area,
        ZQ_area=zq_area,
        XT_area=xt_area,
        YT_area=yt_area,
        ZT_area=zt_area,
        XQ_peak=xq_peak,
        YQ_peak=yq_peak,
        ZQ_peak=zq_peak,
        XT_peak=xt_peak,
        YT_peak=yt_peak,
        ZT_peak=zt_peak,
        svg_svg_angle=svg_svg_angle,
        speed_max=qrst_max.val,
        speed_min=qrst_min.val,
        speed_med=qrst_med,
        time_speed_max=qrst_max.loc_time,
        time_speed_min=qrst_min.loc_time,
        speed_qrs_max=qrs_max.val,
        speed_qrs_min=qrs_min.val,
        speed_qrs_med=qrs_med,
        time_speed_qrs_max=qrs_max.loc_time,
        time_speed_qrs_min=qrs_min.loc_time,
        speed_t_max=t_max.val,
        speed_t_min=t_min.val,
        speed_t_med=t_med,
        time_speed_t_max=t_max.loc_time,
        time_speed_t_min=t_min.loc_time,
        svg_area_qrs_peak_angle=svg_area_qrs_peak_angle,
        qrst_distance_area=qrst_distance_area,
        qrst_distance_peak=qrst_distance_peak,
        VMQ_area=vmq_area,
        VMT_area=vmt_area,
        sti_qrst=sti_qrst,
        sti_qrs=sti_qrs,
        sti_t=sti_t,
    )
