"""``LeadMorphology`` -- per-lead morphology metrics (``original/Lead_Morphology.m``).

The 215 ``lead_morph`` properties of a median beat: for each of the 12 ECG leads
(``L1/L2/L3`` = I/II/III, then avF/avL/avR, V1..V6) a 14-metric block (R/S waves
+ locations, R+S height and ratios, T-max + location, QRS/T/QRST areas, J-point
and J+60 ms voltages); for each VCG lead (X/Y/Z/VM) an 11-metric block (no area
fields); then the three scalars ``cornell_lvh_mv``, ``sokolow_lvh_mv``,
``qrs_frontal_axis``.

Ported helpers:

- :func:`rs_values` -- R/S wave amplitudes + locations + J-point voltages
  (``original/rs_values.m``).
- :func:`twave_values` -- T-wave max amplitude + location, using the extended
  ``findpeaks`` width/prominence outputs (``original/twave_values.m``).
- Reuses :func:`braveheart.math.mean_vector_leadmorph` (QRS/T trapz areas) and
  :func:`braveheart.math.ecg_axis` (frontal-plane QRS axis).

Seam discipline: ``Beats`` fiducials are 0-based; :func:`rs_values` /
:func:`twave_values` are ported in MATLAB's 1-based convention internally (the
window/offset math is load-bearing), so :meth:`LeadMorphology.from_beat` lifts
``beatmatrix()`` to 1-based (``+1``) at the boundary. Locations returned by
:func:`rs_values` are already in ms; :func:`twave_values` returns a 1-based
absolute sample that the constructor converts to ms.

``labels()`` is faithful to MATLAB: it drops the 5 meaningless VM fields
(``VM_s_wave``, ``VM_s_wave_loc``, ``VM_rs_wave``, ``VM_rs_ratio``,
``VM_sr_ratio`` -- VM is a magnitude, always >= 0) so the **exported** metric
count is 210, while the object still computes/stores all **215** properties.
"""

from __future__ import annotations

from dataclasses import dataclass, fields

import numpy as np
import numpy.typing as npt

from braveheart.core.annoparams import Annoparams
from braveheart.core.beats import Beats
from braveheart.core.ecg12 import ECG12
from braveheart.core.vcg import VCG
from braveheart.math import ecg_axis, matlab_round, mean_vector_leadmorph
from braveheart.signal.peaks import findpeaks

# VM labels() drops these 5 (VM is a magnitude signal -- no S wave).
_VM_DROP = ("VM_s_wave", "VM_s_wave_loc", "VM_rs_wave", "VM_rs_ratio", "VM_sr_ratio")

# (property prefix, ECG12 lead name) for the 12-lead loop.
_ECG_LEADS = (
    ("L1", "I"), ("L2", "II"), ("L3", "III"),
    ("avF", "avF"), ("avL", "avL"), ("avR", "avR"),
    ("V1", "V1"), ("V2", "V2"), ("V3", "V3"),
    ("V4", "V4"), ("V5", "V5"), ("V6", "V6"),
)  # fmt: skip


def _mround(x: float) -> float:
    """Scalar MATLAB ``round`` (half away from zero); NaN-safe."""
    return float(matlab_round(x))


def rs_values(
    signal: npt.ArrayLike,
    fidpts: npt.ArrayLike,
    hz: float,
    endspike: npt.ArrayLike | None,
) -> tuple[float, float, float, float, float, float, float, float, float]:
    """R/S waves + J-point voltages of one lead (``original/rs_values.m``).

    ``fidpts`` is 1-based ``[Q QRS S Tend]``; uses ``q=fidpts(1)``,
    ``s=fidpts(3)``. Returns ``(r_wave, r_wave_loc, s_wave, s_wave_loc, rs_wave,
    rs_ratio, sr_ratio, jpt, jpt60)`` with locations already in **ms**. Ported in
    MATLAB's 1-based convention; a missing R/S maps to amplitude 0 / location NaN.
    """
    # MATLAB-parity: do not change without re-running the golden
    fp = np.asarray(fidpts, dtype=float).ravel()
    if np.isnan(fp[0]) or np.isnan(fp[2]):
        nan = float("nan")
        return nan, nan, nan, nan, nan, nan, nan, nan, nan

    sig = np.asarray(signal, dtype=float).ravel().copy()

    # NaN-blank a leading pacing spike (signal(1:endspike) = NaN). Untested on the
    # unpaced example goldens.
    if endspike is not None:
        es = np.asarray(endspike, dtype=float).ravel()
        if es.size > 0 and not np.isnan(es).all():
            sig[: int(es.flat[0])] = np.nan

    qpt, spt = int(fp[0]), int(fp[2])  # 1-based Q, S

    pos_signal = sig.copy()
    neg_signal = sig.copy()
    pos_signal[pos_signal < 0] = np.nan
    neg_signal[neg_signal >= 0] = np.nan

    win_pos = pos_signal[qpt - 1 : spt]  # signal(qpt:spt)
    win_neg = neg_signal[qpt - 1 : spt]

    if np.isnan(win_pos).all():
        r_wave, r_wave_loc = 0.0, float("nan")
    else:
        r_wave = float(np.nanmax(win_pos))
        r_wave_loc = float(np.nanargmax(win_pos)) * _mround(1000.0 / hz)

    if np.isnan(win_neg).all():
        s_wave, s_wave_loc = 0.0, float("nan")
    else:
        s_wave = float(np.nanmin(win_neg))
        s_wave_loc = float(np.nanargmin(win_neg)) * _mround(1000.0 / hz)

    if r_wave != 0 and s_wave != 0:
        rs_wave = r_wave - s_wave
    elif s_wave == 0:
        rs_wave = r_wave
    else:
        rs_wave = abs(s_wave)

    # MATLAB-parity: r_wave/rs_wave in rs_values.m. When the QRS window has no
    # detectable wave both amplitudes are 0, so rs_wave == 0 and MATLAB yields
    # 0/0 = NaN (never an error). Python float division would raise
    # ZeroDivisionError, which the caller's except swallows -> the whole tuple
    # (incl. the finite r_wave/s_wave=0) becomes NaN. Use numpy so 0/0 -> NaN and
    # x/0 -> Inf, matching MATLAB and keeping the amplitudes finite.
    with np.errstate(divide="ignore", invalid="ignore"):
        rs_ratio = float(np.float64(r_wave) / np.float64(rs_wave))
        sr_ratio = float(np.float64(abs(s_wave)) / np.float64(rs_wave))

    jpt = float(sig[spt - 1])  # signal(spt)
    ms60 = int(_mround(60.0 * hz / 1000.0))
    jpt60 = float(sig[spt - 1 + ms60])  # signal(spt+ms60) -- may raise -> caught

    return (
        r_wave,
        r_wave_loc,
        s_wave,
        s_wave_loc,
        rs_wave,
        rs_ratio,
        sr_ratio,
        jpt,
        jpt60,
    )


def twave_values(
    signal: npt.ArrayLike, freq: float, fidpts: npt.ArrayLike, vm: float
) -> tuple[float, float]:
    """T-wave max amplitude + location of one lead (``original/twave_values.m``).

    ``vm`` is the VM-lead T-peak location (1-based sample) used to narrow the
    search window; pass ``0`` for the VM lead itself. Returns ``(twave_max,
    twave_max_loc)`` where ``twave_max_loc`` is a **1-based absolute sample**
    (the caller converts to ms). Ported in MATLAB's 1-based convention.
    """
    # MATLAB-parity: do not change without re-running the golden
    sig = np.asarray(signal, dtype=float).ravel()
    fp = np.asarray(fidpts, dtype=float).ravel()
    vm_r = _mround(vm)

    if np.isnan(fp[2]) or np.isnan(fp[3]):
        return float("nan"), float("nan")

    s, tend = int(fp[2]), int(fp[3])  # 1-based S (Qoff/J), Tend

    if vm_r == 0:
        win_pct = 0.3
        jt = tend - s
        win_st = s + int(_mround(win_pct * jt))
        win_end = tend
    else:
        vm_i = int(vm_r)
        blank = int(_mround(100.0 * freq / 1000.0))
        win_st = vm_i - blank
        win_end = vm_i + blank
        if win_end > tend:
            win_end = tend
        if win_st < s:
            win_st = s + 1

    shift_signal = sig - sig[s - 1]
    neg_signal = -sig
    neg_shift_signal = neg_signal - neg_signal[s - 1]

    # MATLAB-parity: findpeaks (parse_inputs) errors when its data set has <3
    # samples. On a degenerate median beat with a collapsed T-window (Tend <= S,
    # so the search window shrinks below 3 samples) MATLAB's twave_values raises
    # here. Replicate the raise so Lead_Morphology's unwrapped VM-lead seed
    # propagates it -> module_output falls back to the all-NaN lead-morph module,
    # matching MATLAB (which drops the whole module for such beats).
    if win_end - win_st + 1 < 3:
        raise ValueError("Data set must contain at least 3 samples.")

    mpd = win_end - win_st - 1
    _, pos_locs, w_pos, p_pos = findpeaks(
        shift_signal[win_st - 1 : win_end],
        min_peak_prominence=0.01,
        min_peak_distance=mpd,
        sort_str="descend",
        return_width_prominence=True,
    )
    _, neg_locs, w_neg, p_neg = findpeaks(
        neg_shift_signal[win_st - 1 : win_end],
        min_peak_prominence=0.01,
        min_peak_distance=mpd,
        sort_str="descend",
        return_width_prominence=True,
    )

    # shift window-local (1-based) locations back to the whole-beat frame
    pos_loc = int(pos_locs[0]) + win_st - 1 if pos_locs.size else None
    neg_loc = int(neg_locs[0]) + win_st - 1 if neg_locs.size else None

    if pos_loc is None and neg_loc is not None:
        return float(sig[neg_loc - 1]), float(neg_loc)
    if neg_loc is None and pos_loc is not None:
        return float(sig[pos_loc - 1]), float(pos_loc)
    if pos_loc is None or neg_loc is None:  # both None
        return float("nan"), float("nan")

    # both present: decide by width, then amplitude-from-J, then prominence
    amp_pos = abs(sig[pos_loc - 1] - sig[s - 1])
    amp_neg = abs(sig[neg_loc - 1] - sig[s - 1])
    wp, wn, pp, pn = float(w_pos[0]), float(w_neg[0]), float(p_pos[0]), float(p_neg[0])

    if wp >= wn and amp_pos >= amp_neg:
        return float(sig[pos_loc - 1]), float(pos_loc)
    if wp < wn and amp_pos < amp_neg:
        return float(sig[neg_loc - 1]), float(neg_loc)
    if (wp >= wn and amp_pos < amp_neg) or (wp < wn and amp_pos >= amp_neg):
        if pp >= pn:
            return float(sig[pos_loc - 1]), float(pos_loc)
        return float(sig[neg_loc - 1]), float(neg_loc)
    return float("nan"), float("nan")


@dataclass(frozen=True)
class LeadMorphology:
    """The 215 lead-morphology metrics of a median beat (``Lead_Morphology.m``)."""

    L1_r_wave: float
    L1_r_wave_loc: float
    L1_s_wave: float
    L1_s_wave_loc: float
    L1_rs_wave: float
    L1_rs_ratio: float
    L1_sr_ratio: float
    L1_t_max: float
    L1_t_max_loc: float
    L1_qrs_area: float
    L1_t_area: float
    L1_qrst_area: float
    L1_jpt: float
    L1_jpt60: float

    L2_r_wave: float
    L2_r_wave_loc: float
    L2_s_wave: float
    L2_s_wave_loc: float
    L2_rs_wave: float
    L2_rs_ratio: float
    L2_sr_ratio: float
    L2_t_max: float
    L2_t_max_loc: float
    L2_qrs_area: float
    L2_t_area: float
    L2_qrst_area: float
    L2_jpt: float
    L2_jpt60: float

    L3_r_wave: float
    L3_r_wave_loc: float
    L3_s_wave: float
    L3_s_wave_loc: float
    L3_rs_wave: float
    L3_rs_ratio: float
    L3_sr_ratio: float
    L3_t_max: float
    L3_t_max_loc: float
    L3_qrs_area: float
    L3_t_area: float
    L3_qrst_area: float
    L3_jpt: float
    L3_jpt60: float

    avF_r_wave: float
    avF_r_wave_loc: float
    avF_s_wave: float
    avF_s_wave_loc: float
    avF_rs_wave: float
    avF_rs_ratio: float
    avF_sr_ratio: float
    avF_t_max: float
    avF_t_max_loc: float
    avF_qrs_area: float
    avF_t_area: float
    avF_qrst_area: float
    avF_jpt: float
    avF_jpt60: float

    avL_r_wave: float
    avL_r_wave_loc: float
    avL_s_wave: float
    avL_s_wave_loc: float
    avL_rs_wave: float
    avL_rs_ratio: float
    avL_sr_ratio: float
    avL_t_max: float
    avL_t_max_loc: float
    avL_qrs_area: float
    avL_t_area: float
    avL_qrst_area: float
    avL_jpt: float
    avL_jpt60: float

    avR_r_wave: float
    avR_r_wave_loc: float
    avR_s_wave: float
    avR_s_wave_loc: float
    avR_rs_wave: float
    avR_rs_ratio: float
    avR_sr_ratio: float
    avR_t_max: float
    avR_t_max_loc: float
    avR_qrs_area: float
    avR_t_area: float
    avR_qrst_area: float
    avR_jpt: float
    avR_jpt60: float

    V1_r_wave: float
    V1_r_wave_loc: float
    V1_s_wave: float
    V1_s_wave_loc: float
    V1_rs_wave: float
    V1_rs_ratio: float
    V1_sr_ratio: float
    V1_t_max: float
    V1_t_max_loc: float
    V1_qrs_area: float
    V1_t_area: float
    V1_qrst_area: float
    V1_jpt: float
    V1_jpt60: float

    V2_r_wave: float
    V2_r_wave_loc: float
    V2_s_wave: float
    V2_s_wave_loc: float
    V2_rs_wave: float
    V2_rs_ratio: float
    V2_sr_ratio: float
    V2_t_max: float
    V2_t_max_loc: float
    V2_qrs_area: float
    V2_t_area: float
    V2_qrst_area: float
    V2_jpt: float
    V2_jpt60: float

    V3_r_wave: float
    V3_r_wave_loc: float
    V3_s_wave: float
    V3_s_wave_loc: float
    V3_rs_wave: float
    V3_rs_ratio: float
    V3_sr_ratio: float
    V3_t_max: float
    V3_t_max_loc: float
    V3_qrs_area: float
    V3_t_area: float
    V3_qrst_area: float
    V3_jpt: float
    V3_jpt60: float

    V4_r_wave: float
    V4_r_wave_loc: float
    V4_s_wave: float
    V4_s_wave_loc: float
    V4_rs_wave: float
    V4_rs_ratio: float
    V4_sr_ratio: float
    V4_t_max: float
    V4_t_max_loc: float
    V4_qrs_area: float
    V4_t_area: float
    V4_qrst_area: float
    V4_jpt: float
    V4_jpt60: float

    V5_r_wave: float
    V5_r_wave_loc: float
    V5_s_wave: float
    V5_s_wave_loc: float
    V5_rs_wave: float
    V5_rs_ratio: float
    V5_sr_ratio: float
    V5_t_max: float
    V5_t_max_loc: float
    V5_qrs_area: float
    V5_t_area: float
    V5_qrst_area: float
    V5_jpt: float
    V5_jpt60: float

    V6_r_wave: float
    V6_r_wave_loc: float
    V6_s_wave: float
    V6_s_wave_loc: float
    V6_rs_wave: float
    V6_rs_ratio: float
    V6_sr_ratio: float
    V6_t_max: float
    V6_t_max_loc: float
    V6_qrs_area: float
    V6_t_area: float
    V6_qrst_area: float
    V6_jpt: float
    V6_jpt60: float

    X_r_wave: float
    X_r_wave_loc: float
    X_s_wave: float
    X_s_wave_loc: float
    X_rs_wave: float
    X_rs_ratio: float
    X_sr_ratio: float
    X_t_max: float
    X_t_max_loc: float
    X_jpt: float
    X_jpt60: float

    Y_r_wave: float
    Y_r_wave_loc: float
    Y_s_wave: float
    Y_s_wave_loc: float
    Y_rs_wave: float
    Y_rs_ratio: float
    Y_sr_ratio: float
    Y_t_max: float
    Y_t_max_loc: float
    Y_jpt: float
    Y_jpt60: float

    Z_r_wave: float
    Z_r_wave_loc: float
    Z_s_wave: float
    Z_s_wave_loc: float
    Z_rs_wave: float
    Z_rs_ratio: float
    Z_sr_ratio: float
    Z_t_max: float
    Z_t_max_loc: float
    Z_jpt: float
    Z_jpt60: float

    VM_r_wave: float
    VM_r_wave_loc: float
    VM_s_wave: float
    VM_s_wave_loc: float
    VM_rs_wave: float
    VM_rs_ratio: float
    VM_sr_ratio: float
    VM_t_max: float
    VM_t_max_loc: float
    VM_jpt: float
    VM_jpt60: float

    cornell_lvh_mv: float
    sokolow_lvh_mv: float
    qrs_frontal_axis: float

    @classmethod
    def from_beat(
        cls, ecg: ECG12, vcg: VCG, beats: Beats, aps: Annoparams
    ) -> LeadMorphology:
        """Compute all 215 metrics (``Lead_Morphology`` constructor).

        ``ecg``/``vcg`` are the median 12-lead ECG and median VCG; ``beats`` a
        single-beat :class:`Beats` (0-based fiducials); ``aps`` supplies
        ``baseline_flag``. If any fiducial is NaN, returns :meth:`allnan`.
        """
        if np.isnan(beats.beatmatrix()).any():
            return cls.allnan()

        # MATLAB-parity: lift 0-based beatmatrix() [Q QRS S Tend] to 1-based;
        # rs_values/twave_values/mean_vector_leadmorph are all 1-based internally.
        fidpts = beats.beatmatrix()[0] + 1.0
        q1 = fidpts[0]
        # MATLAB-parity: VCG.endspikes is 0-based (Stage-5 remove_pacer_spikes
        # convention); rs_values blanks signal(1:endspike) in MATLAB 1-based, so
        # lift with the same +1 as the fidpts above. Do not change without golden.
        endspike = None if vcg.endspikes is None else np.asarray(vcg.endspikes) + 1
        baseline_flag = aps.baseline_flag
        nan = float("nan")

        out: dict[str, float] = {}

        # VM lead first, to seed the T-search window of every other lead (vm=0).
        _, twave_max_loc_vm = twave_values(vcg.VM, ecg.hz, fidpts, 0.0)

        # --- 12-lead ECG block (14 metrics each) ---
        for prefix, lead in _ECG_LEADS:
            signal = getattr(ecg, lead)
            freq = ecg.hz
            try:
                rs = rs_values(signal, fidpts, ecg.hz, endspike)
            except Exception:
                rs = (nan, nan, nan, nan, nan, nan, nan, nan, nan)
            try:
                twave_max, twave_max_loc = twave_values(
                    signal, freq, fidpts, twave_max_loc_vm
                )
            except Exception:
                twave_max, twave_max_loc = nan, nan
            # ms conversion applied unconditionally (Lead_Morphology.m:388, outside try)
            twave_max_loc = _mround((1000.0 / freq) * (twave_max_loc - q1))
            try:
                qrs_area, t_area = mean_vector_leadmorph(
                    signal, 1000.0 / freq, fidpts, baseline_flag
                )
            except Exception:
                qrs_area, t_area = nan, nan

            (
                r_wave,
                r_wave_loc,
                s_wave,
                s_wave_loc,
                rs_wave,
                rs_ratio,
                sr_ratio,
                jpt,
                jpt60,
            ) = rs
            out[f"{prefix}_r_wave"] = r_wave
            out[f"{prefix}_r_wave_loc"] = r_wave_loc
            out[f"{prefix}_s_wave"] = s_wave
            out[f"{prefix}_s_wave_loc"] = s_wave_loc
            out[f"{prefix}_rs_wave"] = rs_wave
            out[f"{prefix}_rs_ratio"] = rs_ratio
            out[f"{prefix}_sr_ratio"] = sr_ratio
            out[f"{prefix}_t_max"] = twave_max
            out[f"{prefix}_t_max_loc"] = twave_max_loc
            out[f"{prefix}_qrs_area"] = qrs_area
            out[f"{prefix}_t_area"] = t_area
            out[f"{prefix}_qrst_area"] = qrs_area + t_area
            out[f"{prefix}_jpt"] = jpt
            out[f"{prefix}_jpt60"] = jpt60

        # --- VCG block (11 metrics each; no area fields) ---
        for prefix, signal in (
            ("X", vcg.X),
            ("Y", vcg.Y),
            ("Z", vcg.Z),
            ("VM", vcg.VM),
        ):
            freq = vcg.hz
            try:
                rs = rs_values(signal, fidpts, ecg.hz, endspike)
            except Exception:
                rs = (nan, nan, nan, nan, nan, nan, nan, nan, nan)
            try:
                twave_max, twave_max_loc = twave_values(
                    signal, freq, fidpts, twave_max_loc_vm
                )
                # MATLAB-parity: round binds only to 1000/freq here (:442, inside try)
                twave_max_loc = _mround(1000.0 / freq) * (twave_max_loc - q1)
            except Exception:
                twave_max, twave_max_loc = nan, nan

            (
                r_wave,
                r_wave_loc,
                s_wave,
                s_wave_loc,
                rs_wave,
                rs_ratio,
                sr_ratio,
                jpt,
                jpt60,
            ) = rs
            out[f"{prefix}_r_wave"] = r_wave
            out[f"{prefix}_r_wave_loc"] = r_wave_loc
            out[f"{prefix}_s_wave"] = s_wave
            out[f"{prefix}_s_wave_loc"] = s_wave_loc
            out[f"{prefix}_rs_wave"] = rs_wave
            out[f"{prefix}_rs_ratio"] = rs_ratio
            out[f"{prefix}_sr_ratio"] = sr_ratio
            out[f"{prefix}_t_max"] = twave_max
            out[f"{prefix}_t_max_loc"] = twave_max_loc
            out[f"{prefix}_jpt"] = jpt
            out[f"{prefix}_jpt60"] = jpt60

        # --- LVH voltages + frontal-plane axis (from the stored fields) ---
        out["cornell_lvh_mv"] = abs(out["V3_s_wave"]) + out["avL_r_wave"]
        out["sokolow_lvh_mv"] = abs(out["V1_s_wave"]) + max(
            out["V5_r_wave"], out["V6_r_wave"]
        )
        out["qrs_frontal_axis"] = ecg_axis(
            out["L1_r_wave"], out["L1_s_wave"], out["avF_r_wave"], out["avF_s_wave"]
        )

        return cls(**out)

    @classmethod
    def allnan(cls) -> LeadMorphology:
        """A LeadMorphology with all 215 properties NaN (``Lead_Morphology.allnan``)."""
        return cls(**dict.fromkeys((f.name for f in fields(cls)), float("nan")))

    @staticmethod
    def labels() -> list[str]:
        """The **210** exported metric names (``Lead_Morphology.labels``).

        Faithful to MATLAB: the 5 meaningless VM fields (:data:`_VM_DROP`) are
        dropped from the 215 stored properties for CSV export.
        """
        return [f.name for f in fields(LeadMorphology) if f.name not in _VM_DROP]

    def values(self) -> npt.NDArray[np.float64]:
        """All 215 metric values in property order."""
        return np.array([getattr(self, f.name) for f in fields(self)], dtype=float)

    def cells(self) -> list[float]:
        """CSV cells (``Lead_Morphology.cells``): the 210 :meth:`labels` scalars.

        MATLAB's ``cells`` would ``num2str`` the 7 per-beat ``*_individual``
        vectors, but those properties are commented out in this BRAVEHEART version
        (``Lead_Morphology.m:264+``), so every exported field is a raw scalar.
        """
        return [float(getattr(self, n)) for n in self.labels()]
