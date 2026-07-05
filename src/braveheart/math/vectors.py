"""VCG vector/integration leaf utilities (MATLAB parity).

Ports the area/peak/integration leaf functions from ``original/``:
``max_vector``, ``mean_vector``, ``mean_vector_leadmorph``, ``saiqrst``,
``vm_integral``, ``min_max_locs`` and ``shift_xyz``.

**1-based indexing is load-bearing.** Fiducial arguments (``qend``, ``fidpts``,
``start``/``stop``/``B``) are 1-based sample indices/counts as in MATLAB. The QRS
and T integration windows deliberately overlap at ``qend`` (``x(1:qend)`` and
``x(qend:end)``), matching the source.
"""

from __future__ import annotations

from typing import NamedTuple

import numpy as np
import numpy.typing as npt


def _apply_baseline(
    arr: npt.NDArray[np.float64], baseline_flag: str
) -> npt.NDArray[np.float64]:
    """Subtract the chosen baseline reference from ``arr`` (shared by the area fns).

    ``'zero_baseline'`` none; ``'Tend'`` last sample; ``'Qon'`` first sample;
    ``'Avg'`` midpoint of first/last.
    """
    if baseline_flag == "zero_baseline":
        return arr
    if baseline_flag == "Tend":
        return arr - float(arr[-1])
    if baseline_flag == "Qon":
        return arr - float(arr[0])
    if baseline_flag == "Avg":
        return arr - (float(arr[0]) + float(arr[-1])) / 2.0
    raise ValueError(f"Unknown baseline_flag: {baseline_flag}")


def max_vector(
    x: npt.ArrayLike,
    y: npt.ArrayLike,
    z: npt.ArrayLike,
    xorig: float,
    yorig: float,
    zorig: float,
    sample_time: float,
    qend: int,
) -> tuple[float, float, float, float, float, float]:
    """QRS-peak and T-peak vector tips (``original/max_vector.m``).

    Returns ``(XQ_max, YQ_max, ZQ_max, XT_max, YT_max, ZT_max)`` — the loop points
    farthest from ``(xorig, yorig, zorig)`` within the QRS window ``1:qend`` and
    the T window ``qend+1:end``. ``sample_time`` is accepted but unused (parity).
    """
    xa = np.asarray(x, dtype=float).ravel()
    ya = np.asarray(y, dtype=float).ravel()
    za = np.asarray(z, dtype=float).ravel()
    dist = np.sqrt((xa - xorig) ** 2 + (ya - yorig) ** 2 + (za - zorig) ** 2)

    qi = int(np.argmax(dist[:qend]))
    ti = int(np.argmax(dist[qend:])) + qend
    return (
        float(xa[qi]),
        float(ya[qi]),
        float(za[qi]),
        float(xa[ti]),
        float(ya[ti]),
        float(za[ti]),
    )


def mean_vector(
    x: npt.ArrayLike,
    y: npt.ArrayLike,
    z: npt.ArrayLike,
    sample_time: float,
    qend: int,
    baseline_flag: str,
) -> tuple[float, float, float, float, float, float]:
    """Mean/area vector per axis over QRS and T (``original/mean_vector.m``).

    Returns ``(XQ_mean, XT_mean, YQ_mean, YT_mean, ZQ_mean, ZT_mean)``.
    """
    out: list[float] = []
    for axis in (x, y, z):
        arr = _apply_baseline(np.asarray(axis, dtype=float).ravel(), baseline_flag)
        out.append(float(sample_time * np.trapezoid(arr[:qend])))
        out.append(float(sample_time * np.trapezoid(arr[qend - 1 :])))
    return out[0], out[1], out[2], out[3], out[4], out[5]


def mean_vector_leadmorph(
    x: npt.ArrayLike, sample_time: float, fidpts: npt.ArrayLike, baseline_flag: str
) -> tuple[float, float]:
    """Single-lead QRS/T areas (``original/mean_vector_leadmorph.m``).

    ``fidpts`` are 1-based ``[Q, QRS, S, T, ...]``; uses ``q=fidpts[0]``,
    ``s=fidpts[2]``, ``t=fidpts[3]``. Returns ``(QRS_area, T_area)``.
    """
    fp = np.asarray(fidpts).ravel()
    q, s, t = int(fp[0]), int(fp[2]), int(fp[3])
    arr = _apply_baseline(np.asarray(x, dtype=float).ravel(), baseline_flag)
    qrs_area = float(sample_time * np.trapezoid(arr[q - 1 : s]))
    t_area = float(sample_time * np.trapezoid(arr[s - 1 : t]))
    return qrs_area, t_area


def saiqrst(
    x: npt.ArrayLike,
    y: npt.ArrayLike,
    z: npt.ArrayLike,
    vm: npt.ArrayLike,
    sample_time: float,
    baseline_flag: str,
) -> tuple[float, float, float, float]:
    """Sum Absolute Integral QRST over the whole beat (``original/saiqrst.m``).

    Returns ``(sai_x, sai_y, sai_z, sai_vm)``.
    """
    result = []
    for axis in (x, y, z, vm):
        arr = _apply_baseline(np.asarray(axis, dtype=float).ravel(), baseline_flag)
        result.append(float(sample_time * np.trapezoid(np.abs(arr))))
    return result[0], result[1], result[2], result[3]


def vm_integral(
    vm: npt.ArrayLike, qend: int, sample_time: float, baseline_flag: str
) -> tuple[float, float, float]:
    """Area under the VM lead, total/QRS/T (``original/vm_integral.m``).

    Returns ``(VM_area, VMQ_area, VMT_area)``. QRS/T windows overlap at ``qend``.
    """
    arr = _apply_baseline(np.asarray(vm, dtype=float).ravel(), baseline_flag)
    vm_area = float(np.trapezoid(arr) * sample_time)
    vmq_area = float(np.trapezoid(arr[:qend]) * sample_time)
    vmt_area = float(np.trapezoid(arr[qend - 1 :]) * sample_time)
    return vm_area, vmq_area, vmt_area


class Extreme(NamedTuple):
    """One extremum returned by :func:`min_max_locs` (1-based sample indices)."""

    val: float
    loc_samp: int
    loc_samp_st: int
    loc_time: float
    loc_time1: float
    loc_time2: float


def min_max_locs(
    s: npt.ArrayLike, start: int, stop: int, b: int, hz: float
) -> tuple[Extreme, Extreme, float]:
    """Max/min of a speed signal in window ``S(start+B : stop)`` (``min_max_locs.m``).

    ``start``/``stop``/``b`` are 1-based samples/counts. Returns ``(Max, Min,
    median_val)`` with locations as absolute 1-based indices and times in ms. The
    two per-segment times (``S1`` at ``loc_samp-2``, ``S2`` at ``loc_samp-1``)
    reflect that each speed value spans two samples.

    NaN samples in the window are ignored (``nanargmax``/``nanargmin``/
    ``nanmedian``), matching MATLAB ``max``/``min``/``median(...,'omitnan')``.
    GEH's ``speed_3d`` carries a NaN at sample 1, which the QRS/QRST windows
    (``B = 0``) include; the extremum must skip it.
    """
    # MATLAB-parity: 1-based index arithmetic (+start-1+B); do not change without golden
    sig = np.asarray(s, dtype=float).ravel()
    seg = sig[start + b - 1 : stop]  # MATLAB S(start+B : stop)

    def build(idx0: int, val: float) -> Extreme:
        loc_samp = idx0 + start + b  # (idx0+1) + start - 1 + B, 1-based absolute
        time2 = (loc_samp - 1) * 1000.0 / hz
        time1 = (loc_samp - 2) * 1000.0 / hz
        return Extreme(
            val=float(val),
            loc_samp=int(loc_samp),
            loc_samp_st=int(loc_samp - 1),
            loc_time=float((time1 + time2) / 2.0),
            loc_time1=float(time1),
            loc_time2=float(time2),
        )

    # MATLAB-parity: MATLAB max/min skip NaN, but on an all-NaN window (e.g. a
    # degenerate median beat with qend == 1 -> the QRS speed segment is just the
    # NaN sample-1 placeholder) MATLAB returns (NaN, index 1) rather than erroring.
    # np.nanargmax/argmin raise "All-NaN slice" there, which module_output would
    # swallow into a fully-NaN VCGCalc; instead mirror MATLAB and keep the NaN
    # extremum local so the non-speed GEH fields (SAI/SVG/area/angles) stay finite.
    if seg.size == 0 or np.all(np.isnan(seg)):
        max_i = min_i = 0
        median_val = float("nan")
    else:
        max_i = int(np.nanargmax(seg))
        min_i = int(np.nanargmin(seg))
        median_val = float(np.nanmedian(seg))
    max_ext = build(max_i, seg[max_i] if seg.size else float("nan"))
    min_ext = build(min_i, seg[min_i] if seg.size else float("nan"))
    return max_ext, min_ext, median_val


class ShiftXYZ(NamedTuple):
    """Result of :func:`shift_xyz`: origin, translated loop, originals, shift."""

    x_mid: float
    y_mid: float
    z_mid: float
    x: npt.NDArray[np.float64]
    y: npt.NDArray[np.float64]
    z: npt.NDArray[np.float64]
    x_orig: npt.NDArray[np.float64]
    y_orig: npt.NDArray[np.float64]
    z_orig: npt.NDArray[np.float64]
    x_shift: float
    y_shift: float
    z_shift: float


def shift_xyz(
    x: npt.ArrayLike, y: npt.ArrayLike, z: npt.ArrayLike, origin_flag: str
) -> ShiftXYZ:
    """Translate a VCG loop so a chosen midpoint sits at the origin (``shift_xyz.m``).

    ``origin_flag``: ``'Avg'`` (midpoint of first/last sample), ``'Tend'`` (last
    sample), or ``'zero_origin'`` ((0,0,0)).
    """
    xa = np.asarray(x, dtype=float).ravel()
    ya = np.asarray(y, dtype=float).ravel()
    za = np.asarray(z, dtype=float).ravel()

    if origin_flag == "Avg":
        x_mid = (xa[0] + xa[-1]) / 2.0
        y_mid = (ya[0] + ya[-1]) / 2.0
        z_mid = (za[0] + za[-1]) / 2.0
    elif origin_flag == "Tend":
        x_mid, y_mid, z_mid = xa[-1], ya[-1], za[-1]
    elif origin_flag == "zero_origin":
        x_mid = y_mid = z_mid = 0.0
    else:
        raise ValueError(f"Unknown origin_flag: {origin_flag}")

    x_shift, y_shift, z_shift = float(x_mid), float(y_mid), float(z_mid)
    return ShiftXYZ(
        x_mid=float(x_mid),
        y_mid=float(y_mid),
        z_mid=float(z_mid),
        x=xa - x_shift,
        y=ya - y_shift,
        z=za - z_shift,
        x_orig=xa.copy(),
        y_orig=ya.copy(),
        z_orig=za.copy(),
        x_shift=x_shift,
        y_shift=y_shift,
        z_shift=z_shift,
    )
