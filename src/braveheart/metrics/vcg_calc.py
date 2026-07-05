"""``VCGCalc`` -- the GEH metric container (``original/VCG_Calc.m``).

Wraps :func:`~braveheart.metrics.geh.geh_calculations` on a single median beat and
adds the loop lengths, QRST ratios, VM T-wave morphology, intervals, and the
post-Tend baseline voltage -- the 85 GEH fields the pipeline goldens carry under
their ``geh`` struct. :meth:`VCGCalc.labels` gives the exact golden field order.

Follows the Stage-5 discipline: value semantics (frozen dataclass), and the
0-based ``Beats`` fiducials are lifted to MATLAB's 1-based convention only where
the arithmetic is base-sensitive (:func:`tpeak_loc`). ``VCG.crop`` and
``Beats.qend`` are base-consistent and need no shift.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields

import numpy as np
import numpy.typing as npt

from braveheart.core.annoparams import Annoparams
from braveheart.core.beats import Beats
from braveheart.core.vcg import VCG
from braveheart.math import curve_length
from braveheart.metrics.geh import geh_calculations
from braveheart.signal.baseline import baseline_voltage


def tpeak_loc(
    q: float, s: float, t: float, tend: float
) -> tuple[float, float, float, float]:
    """T-wave timing metrics in samples (``original/tpeak_loc.m``).

    ``q/s/t/tend`` are **1-based** median-beat fiducials. ``sample_time`` is forced
    to 1 in the source, so outputs are in samples. Returns ``(tpeak_time,
    tpeak_tend_abs_diff, tpeak_tend_ratio, tpeak_tend_jt_ratio)``.

    ``jt_interval`` subtracts the absolute ``(S-1)`` from the Q-relative
    ``qt_interval`` -- a deliberate MATLAB mix of absolute/relative offsets.
    """
    # MATLAB-parity: (S-1) uses S as an absolute 1-based index against a
    # Q-relative qt_interval; do not change without re-running the golden.
    qrs_off = s
    qt_interval = tend - q
    tpeak_time = t - q
    tpeak_tend_abs_diff = qt_interval - tpeak_time
    tpeak_tend_ratio = tpeak_time / qt_interval
    jt_interval = qt_interval - (qrs_off - 1.0)
    tpeak_tend_jt_ratio = (tpeak_time - (qrs_off - 1.0)) / jt_interval
    return (
        float(tpeak_time),
        float(tpeak_tend_abs_diff),
        float(tpeak_tend_ratio),
        float(tpeak_tend_jt_ratio),
    )


@dataclass(frozen=True)
class VCGCalc:
    """The 85 GEH/VCG_Calc metrics of a median beat (fields in ``labels()`` order)."""

    # GEH fields (order matches VCG_Calc.m properties block, NOT the GEH signature)
    svg_x: float
    svg_y: float
    svg_z: float
    sai_x: float
    sai_y: float
    sai_z: float
    sai_vm: float
    sai_qrst: float
    q_peak_mag: float
    q_peak_az: float
    q_peak_el: float
    t_peak_mag: float
    t_peak_az: float
    t_peak_el: float
    svg_peak_mag: float
    svg_peak_az: float
    svg_peak_el: float
    q_area_mag: float
    q_area_az: float
    q_area_el: float
    t_area_mag: float
    t_area_az: float
    t_area_el: float
    svg_area_mag: float
    svg_area_az: float
    svg_area_el: float
    peak_qrst_ratio: float
    area_qrst_ratio: float
    svg_qrs_angle_area: float
    svg_qrs_angle_peak: float
    svg_t_angle_area: float
    svg_t_angle_peak: float
    svg_svg_angle: float
    svg_area_qrs_peak_angle: float
    qrst_angle_peak_frontal: float
    qrst_angle_area_frontal: float
    qrst_angle_area: float
    qrst_angle_peak: float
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
    qrst_distance_area: float
    qrst_distance_peak: float
    vcg_length_qrst: float
    vcg_length_qrs: float
    vcg_length_t: float
    vm_tpeak_time: float
    vm_tpeak_tend_abs_diff: float
    vm_tpeak_tend_ratio: float
    vm_tpeak_tend_jt_ratio: float
    VMQ_area: float
    VMT_area: float
    sti_qrst: float
    sti_qrs: float
    sti_t: float
    qrs_int: float
    qt_int: float
    baseline: float

    @classmethod
    def from_beat(cls, vcg: VCG, medianbeat: Beats, aps: Annoparams) -> VCGCalc:
        """Compute all 85 metrics for a median beat (``VCG_Calc`` constructor).

        ``vcg`` is the uncropped median VCG; ``medianbeat`` a single-beat
        :class:`Beats` (0-based fiducials). If any fiducial is NaN, returns
        :meth:`allnan` (mirrors the ``any(isnan(beatmatrix))`` guard).
        """
        if np.isnan(medianbeat.beatmatrix()).any():
            return cls.allnan()

        q0 = int(medianbeat.Q.item())
        s0 = int(medianbeat.S.item())
        t0 = int(medianbeat.T.item())
        tend0 = int(medianbeat.Tend.item())

        cropped = vcg.crop(q0, tend0)
        # MATLAB-parity: qend = S-(Q-1) into the cropped frame (1-based); qend()
        # returns S-Q+1, base-independent.
        qend = int(medianbeat.qend().item())
        sample_time = vcg.sample_time()
        hz = vcg.hz

        geh = geh_calculations(
            cropped.X, cropped.Y, cropped.Z, cropped.VM, sample_time, qend, aps
        )

        clen = cropped.length()
        vcg_length_qrs = curve_length(cropped.X, cropped.Y, cropped.Z, 1, qend)
        vcg_length_t = curve_length(cropped.X, cropped.Y, cropped.Z, qend, clen)
        vcg_length_qrst = curve_length(cropped.X, cropped.Y, cropped.Z, 1, clen)

        peak_qrst_ratio = geh.q_peak_mag / geh.t_peak_mag
        area_qrst_ratio = geh.q_area_mag / geh.t_area_mag

        baseline = baseline_voltage(vcg.VM, hz, tend0)

        # MATLAB-parity: tpeak_loc uses 1-based absolute fiducials (its (S-1) term
        # is base-sensitive), so lift the 0-based Beats values with +1 here.
        tp_time, tp_abs_diff, tp_ratio, tp_jt_ratio = tpeak_loc(
            q0 + 1.0, s0 + 1.0, t0 + 1.0, tend0 + 1.0
        )
        ms_per_samp = 1000.0 / hz
        vm_tpeak_time = tp_time * ms_per_samp
        vm_tpeak_tend_abs_diff = tp_abs_diff * ms_per_samp

        qrs_int = (qend - 1) * 1000.0 / hz
        qt_int = (tend0 - q0) * 1000.0 / hz

        return cls(
            **asdict(geh),
            peak_qrst_ratio=peak_qrst_ratio,
            area_qrst_ratio=area_qrst_ratio,
            vcg_length_qrst=vcg_length_qrst,
            vcg_length_qrs=vcg_length_qrs,
            vcg_length_t=vcg_length_t,
            vm_tpeak_time=vm_tpeak_time,
            vm_tpeak_tend_abs_diff=vm_tpeak_tend_abs_diff,
            vm_tpeak_tend_ratio=tp_ratio,
            vm_tpeak_tend_jt_ratio=tp_jt_ratio,
            qrs_int=qrs_int,
            qt_int=qt_int,
            baseline=baseline,
        )

    @classmethod
    def allnan(cls) -> VCGCalc:
        """A VCGCalc with every metric set to NaN (``VCG_Calc.allnan``)."""
        return cls(**dict.fromkeys(cls.labels(), float("nan")))

    @staticmethod
    def labels() -> list[str]:
        """The 85 metric field names in order (``VCG_Calc.labels``)."""
        return [f.name for f in fields(VCGCalc)]

    def values(self) -> npt.NDArray[np.float64]:
        """The 85 metrics as an array in :meth:`labels` order (``VCG_Calc.values``)."""
        return np.array([getattr(self, name) for name in self.labels()], dtype=float)

    def cells(self) -> list[float]:
        """The 85 metrics as raw numbers for CSV export (``VCG_Calc.cells``).

        ``VCG_Calc`` has no vector-valued fields (``vector_names`` is empty in
        MATLAB), so ``cells`` is just the scalar values in :meth:`labels` order.
        """
        return [float(getattr(self, name)) for name in self.labels()]
