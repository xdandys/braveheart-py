"""Signal-processing primitives (Stage 2 compat layer; Stage 3 builds on it).

MATLAB-compat wavelet/filter/peak primitives ported from the feasibility study:
MODWT/iMODWT, MODWT wavelet denoising (``wden``), median filter, baseline-wander
removal, the ``findpeaks`` option-set replica, the wavelet R-peak detector,
polyphase ``resample`` and the analytic Morse-wavelet CWT. All golden-tested
against the MATLAB original.
"""

from __future__ import annotations

from braveheart.signal.cwt import cwt_morse, high_freq_coeff_magnitude
from braveheart.signal.findpeakswavelet import findpeakswavelet
from braveheart.signal.medfilt import medfilt1
from braveheart.signal.modwt import imodwt, imodwt_bands, modwt
from braveheart.signal.peaks import findpeaks
from braveheart.signal.resample import resample, resample_firls
from braveheart.signal.wander import wander_remove, wmaxlev
from braveheart.signal.wden import wden, wden_modwtsqtwolog_mln

__all__ = [
    "cwt_morse",
    "findpeaks",
    "findpeakswavelet",
    "high_freq_coeff_magnitude",
    "imodwt",
    "imodwt_bands",
    "medfilt1",
    "modwt",
    "resample",
    "resample_firls",
    "wander_remove",
    "wden",
    "wden_modwtsqtwolog_mln",
    "wmaxlev",
]
