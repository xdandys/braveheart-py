"""Signal-processing primitives (Stage 2 compat layer; Stage 3 builds on it).

MATLAB-compat wavelet/filter/peak primitives ported from the feasibility study:
MODWT/iMODWT, MODWT wavelet denoising (``wden``), median filter, baseline-wander
removal, the ``findpeaks`` option-set replica, the wavelet R-peak detector,
polyphase ``resample`` and the analytic Morse-wavelet CWT. All golden-tested
against the MATLAB original.
"""

from __future__ import annotations

from braveheart.signal.baseline import baseline_shift_hfs, baseline_voltage
from braveheart.signal.cwt import cwt_morse, high_freq_coeff_magnitude
from braveheart.signal.ecgfilter import ecgfilter
from braveheart.signal.ecgpeaks import findpeaksecg, qrs_width_est
from braveheart.signal.findpeakswavelet import findpeakswavelet
from braveheart.signal.medfilt import medfilt1
from braveheart.signal.modwt import imodwt, imodwt_bands, modwt
from braveheart.signal.noise import (
    findhighpass_lvl,
    mean_abs_dev,
    median_abs_dev,
    missing_leads,
    mod_z_score,
    noise_test,
    snr,
)
from braveheart.signal.pacing import (
    PacingDetection,
    find_and_interpolate_pacing_spikes_12L,
    interpolate_pacer_spikes,
    pacer_spike_removal,
    pacing_spike_detection_12L,
    wavelet_find_spikes,
)
from braveheart.signal.peaks import findpeaks
from braveheart.signal.resample import resample, resample_firls
from braveheart.signal.wander import baseline_wander_trend, wander_remove, wmaxlev
from braveheart.signal.wden import wden, wden_modwtsqtwolog_mln

__all__ = [
    "baseline_shift_hfs",
    "baseline_voltage",
    "cwt_morse",
    "ecgfilter",
    "find_and_interpolate_pacing_spikes_12L",
    "findhighpass_lvl",
    "findpeaks",
    "findpeaksecg",
    "findpeakswavelet",
    "high_freq_coeff_magnitude",
    "imodwt",
    "imodwt_bands",
    "interpolate_pacer_spikes",
    "mean_abs_dev",
    "medfilt1",
    "median_abs_dev",
    "missing_leads",
    "mod_z_score",
    "modwt",
    "PacingDetection",
    "noise_test",
    "pacer_spike_removal",
    "pacing_spike_detection_12L",
    "qrs_width_est",
    "resample",
    "resample_firls",
    "snr",
    "baseline_wander_trend",
    "wander_remove",
    "wavelet_find_spikes",
    "wden",
    "wden_modwtsqtwolog_mln",
    "wmaxlev",
]
