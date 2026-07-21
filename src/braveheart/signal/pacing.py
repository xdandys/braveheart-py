"""Pacing-spike detection, removal and interpolation (MATLAB parity).

Ports the pure-signal parts of ``find_and_interpolate_pacing_spikes_12L.m``,
``wavelet_find_spikes.m``, ``pacer_spike_removal.m`` and
``interpolate_pacer_spikes.m``. The ``VCG.remove_pacer_spikes`` / ``ECG12``
class glue lives in Stage 5.

Sample indices are 0-based. The 12-lead detector iterates leads in the ``ECG12``
*fieldnames* order (``I, II, III, avF, avL, avR, V1..V6``) — note that differs
from the ``ecgfilter`` / ``baseline_shift_hfs`` stacking order.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from braveheart.math.arrays import middlethird, mirror
from braveheart.math.rounding import matlab_round
from braveheart.signal.cwt import cwt_morse
from braveheart.signal.ecgpeaks import qrs_width_est
from braveheart.signal.noise import mod_z_score
from braveheart.signal.peaks import findpeaks

# ECG12 fieldnames order (property storage order: avF, avL, avR).
FN_ORDER: tuple[str, ...] = (
    "I", "II", "III", "avF", "avL", "avR",
    "V1", "V2", "V3", "V4", "V5", "V6",
)  # fmt: skip


def interpolate_pacer_spikes(
    signal: npt.ArrayLike, x1: int, x2: int, mf_length: int
) -> npt.NDArray[np.float64]:
    """Replace ``signal[x1..x2]`` (inclusive, 0-based) with a cosh curve.

    Cosh interpolation anchored at the endpoints (Harvey & Noheria). The MATLAB
    median-filter smoothing is commented out there, so ``mf_length`` only drives
    the (no-op) edge guards and never changes the output.
    """
    spikeless = np.asarray(signal, dtype=float).ravel().copy()
    n = spikeless.size
    tau = 0.1
    y1 = spikeless[x1]
    y2 = spikeless[x2]
    xx1 = 1
    xx2 = x2 - x1 + 1
    alpha = (y2 - y1) / (np.cosh(tau * xx2) - np.cosh(tau * xx1))
    beta = y1 - alpha * np.cosh(tau * xx1)
    gamma = np.arange(xx1, xx2 + 1)
    delta = alpha * np.cosh(tau * gamma) + beta

    # MATLAB-parity: MF_length only gated (now-commented-out) smoothing, so it
    # has no effect on the output; `n` is kept for signature fidelity.
    _ = (mf_length, n)
    spikeless[x1 : x2 + 1] = delta
    return spikeless


def wavelet_find_spikes(z: npt.ArrayLike, zthresh: float) -> npt.NDArray[np.intp]:
    """Return 0-based locations of mod-Z peaks at or above ``zthresh``.

    Mirrors ``wavelet_find_spikes.m``: empty when ``max(z) < zthresh`` (the
    widths output is unused by every caller, so it is dropped).
    """
    z = np.asarray(z, dtype=float).ravel()
    if z.max() < zthresh:
        return np.empty(0, dtype=np.intp)
    _pk, locs = findpeaks(z, min_peak_height=zthresh, one_based=False)
    return np.asarray(locs, dtype=np.intp)


def pacer_spike_removal(
    signal: npt.ArrayLike,
    qrs_peak: npt.ArrayLike,
    mfthresh: float,
    spike_width: int,
    mf_length: int,
) -> tuple[npt.NDArray[np.intp], npt.NDArray[np.float64]]:
    """Blank narrow (paced) QRS complexes; return ``(endspike_locs, signal)``.

    A beat is "paced" when its measured width is below ``spike_width``. Its
    spike region is set to NaN and the spike end is the argmin in the
    ``[qrs, qrs+spike_width]`` window. ``qrs_peak`` and the returned
    ``endspike_locs`` are 0-based.
    """
    signal = np.asarray(signal, dtype=float).ravel()
    qrs_peak = np.asarray(qrs_peak).astype(int).ravel()
    width, _qr, _rs, start_qrs, end_qrs, _removed = qrs_width_est(
        signal, qrs_peak, mfthresh, mf_length
    )
    paced = width < spike_width
    spikes_removed = signal.copy()

    endspike_locs: list[int] = []
    # MATLAB-parity: indexes qrs_peak[t] against the (post-NaN-removal) width
    # array; the two align only when no beats were dropped (as in every golden).
    for t in range(width.size):
        if not paced[t]:
            continue
        qp = int(qrs_peak[t])
        if qp + spike_width <= signal.size - 1:
            seg = signal[qp : qp + spike_width + 1]
        else:
            seg = signal[qp:]
        endspike_locs.append(int(np.argmin(seg)) + qp)
        spikes_removed[int(start_qrs[t]) : int(end_qrs[t]) + 1] = np.nan

    return np.asarray(endspike_locs, dtype=np.intp), spikes_removed


def _spike_bounds(
    z: npt.NDArray[np.float64], sp0: int, win: int, pkcut: float
) -> tuple[int, int]:
    """1-based (start, end) spike bounds for a peak at 0-based ``sp0``.

    Replicates ``find_and_interpolate_pacing_spikes_12L``'s window/offset
    arithmetic verbatim (including its ``+1`` / ``-2`` edge offsets). Returned
    values are MATLAB 1-based sample positions; callers subtract 1 to slice.
    """
    # MATLAB-parity: do not change the offset arithmetic without re-running the golden
    sp1 = sp0 + 1  # to MATLAB 1-based
    # --- start ---
    if sp1 - win <= 0:
        window = z[0:sp1]  # z(1:sp)
        s1 = int(np.flatnonzero(window > pkcut)[0]) + 1
        s_val = 1 + s1
    else:
        window = z[sp1 - win - 1 : sp1]  # z(sp-win:sp)
        s1 = int(np.flatnonzero(window > pkcut)[0]) + 1
        s_val = sp1 - (win - s1) - 2
    # --- end ---
    if sp1 + win > z.size:
        window = z[sp1 - 1 :]  # z(sp:end)
        e1 = int(np.flatnonzero(window > pkcut)[-1]) + 1
        e_val = sp1 + e1 - 1
    else:
        window = z[sp1 - 1 : sp1 + win]  # z(sp:sp+win)
        e1 = int(np.flatnonzero(window > pkcut)[-1]) + 1
        e_val = sp1 + e1
    return s_val, e_val


@dataclass(frozen=True)
class PacingDetection:
    """Per-lead pacing-spike detection internals (the ``debug`` path of
    ``find_and_interpolate_pacing_spikes_12L.m``).

    ``z`` is the |mod-Z-score| trace per lead (same length as the signal). ``starts`` /
    ``ends`` are the 0-based sample positions of each detected spike's on/off crossings
    (empty for an unpaced lead). ``flags`` maps each lead to its 0/1 paced flag.
    ``cutfreq`` is the frequency (Hz) at the ``pacer_maxscale`` CWT scale (title only).
    """

    z: dict[str, npt.NDArray[np.float64]]
    starts: dict[str, list[int]]
    ends: dict[str, list[int]]
    flags: dict[str, int]
    cutfreq: float


def _detect_spikes_per_lead(
    leads: dict[str, npt.ArrayLike],
    hz: float,
    pacer_zcut: float,
    pacer_zpk: float,
    pacer_maxscale: int,
) -> tuple[
    dict[str, npt.NDArray[np.float64]],
    dict[str, list[int]],
    dict[str, list[int]],
    dict[str, int],
    float,
]:
    """Shared spike-detection loop: per-lead |mod-Z| trace, 1-based spike start/end
    bounds, paced flags, and the max-scale cutoff frequency.

    The single source of truth for detection — both the interpolation driver and the
    debug-figure accessor call it, so their spike bounds can never diverge.
    """
    win = int(matlab_round(50 * hz / 1000.0))
    z_by_lead: dict[str, npt.NDArray[np.float64]] = {}
    starts: dict[str, list[int]] = {}
    ends: dict[str, list[int]] = {}
    flags: dict[str, int] = {}
    cutfreq = 0.0

    for name in FN_ORDER:
        signal = np.asarray(leads[name], dtype=float).ravel()
        coefs, freqs = cwt_morse(mirror(signal), hz)
        # freqs is identical across leads (same length/hz); MATLAB uses the last lead's.
        cutfreq = float(freqs[pacer_maxscale - 1])
        high = np.sum(np.abs(coefs[:pacer_maxscale, :]), axis=0)
        z = mod_z_score(middlethird(high))
        z_by_lead[name] = z
        sp_locs = wavelet_find_spikes(z, pacer_zcut)

        if sp_locs.size == 0:
            flags[name] = 0
            starts[name] = []
            ends[name] = []
            continue
        flags[name] = 1
        s_list: list[int] = []
        e_list: list[int] = []
        for sp0 in sp_locs:
            pkcut = (pacer_zpk / 100.0) * z[int(sp0)]
            s_val, e_val = _spike_bounds(z, int(sp0), win, pkcut)
            s_list.append(s_val)
            e_list.append(e_val)
        starts[name] = s_list
        ends[name] = e_list

    return z_by_lead, starts, ends, flags, cutfreq


def pacing_spike_detection_12L(
    leads: dict[str, npt.ArrayLike],
    hz: float,
    pacer_zcut: float = 65,
    pacer_zpk: float = 20,
    pacer_maxscale: int = 1,
) -> PacingDetection:
    """Detection internals for the Pacemaker Spike Detection (Z-cutoff) figure.

    Runs only the detection half of :func:`find_and_interpolate_pacing_spikes_12L`
    (the ``debug`` re-run in ``pacer_interpolation_button_Callback``): the per-lead
    |mod-Z| trace, the spike on/off bounds (returned **0-based** for direct plotting),
    the paced flags, and the max-scale cutoff frequency. No interpolation is performed.
    """
    z, starts, ends, flags, cutfreq = _detect_spikes_per_lead(
        leads, hz, pacer_zcut, pacer_zpk, pacer_maxscale
    )
    starts0 = {name: [v - 1 for v in vals] for name, vals in starts.items()}
    ends0 = {name: [v - 1 for v in vals] for name, vals in ends.items()}
    return PacingDetection(
        z=z, starts=starts0, ends=ends0, flags=flags, cutfreq=cutfreq
    )


def find_and_interpolate_pacing_spikes_12L(
    leads: dict[str, npt.ArrayLike],
    hz: float,
    pacer_zcut: float = 65,
    pacer_zpk: float = 20,
    pacer_maxscale: int = 1,
) -> tuple[
    dict[str, npt.NDArray[np.float64]] | None,
    dict[str, npt.NDArray[np.float64]] | None,
    dict[str, int],
]:
    """Find and cosh-interpolate pacing spikes across all 12 leads.

    Returns ``(spikeless_leads, spike_leads, lead_ispaced)``. When no lead is
    paced, ``spikeless_leads`` and ``spike_leads`` are ``None`` (MATLAB returns
    ``[]``) and the caller keeps the original signal.
    """
    _z, starts, ends, flags, _cutfreq = _detect_spikes_per_lead(
        leads, hz, pacer_zcut, pacer_zpk, pacer_maxscale
    )

    if not any(starts[name] for name in FN_ORDER):
        return None, None, flags

    # union of all 1-based spike ranges across leads
    all_idx: list[int] = []
    for name in FN_ORDER:
        for s_val, e_val in zip(starts[name], ends[name], strict=True):
            all_idx.extend(range(s_val, e_val + 1))
    interp_ind = np.unique(np.asarray(all_idx, dtype=int))  # sorted 1-based

    # split into contiguous runs
    d = np.diff(interp_ind)
    breaks = np.flatnonzero(d > 1)
    run_starts = np.concatenate(([0], breaks + 1))
    run_ends = np.concatenate((breaks, [interp_ind.size - 1]))
    seg_s = interp_ind[run_starts]  # 1-based sample values
    seg_e = interp_ind[run_ends]

    # MATLAB-parity: pacer_mf_samp is called with the literal 500 (not hz),
    # giving round(4*500/1000) == 2. The MF is a no-op anyway (see interpolate).
    mf = int(matlab_round(4 * 500 / 1000.0))

    spikeless: dict[str, npt.NDArray[np.float64]] = {}
    for name in FN_ORDER:
        sig_tmp = np.asarray(leads[name], dtype=float).ravel().copy()
        for s_val, e_val in zip(seg_s, seg_e, strict=True):
            sig_tmp = interpolate_pacer_spikes(
                sig_tmp, int(s_val) - 1, int(e_val) - 1, mf
            )
        spikeless[name] = sig_tmp

    # extract the removed spikes: NaN everywhere except where signals differ
    spikes: dict[str, npt.NDArray[np.float64]] = {}
    for name in FN_ORDER:
        sig = np.asarray(leads[name], dtype=float).ravel()
        out = np.full(sig.size, np.nan)
        moved = np.flatnonzero(sig - spikeless[name])
        out[moved] = sig[moved]
        spikes[name] = out

    return spikeless, spikes, flags
