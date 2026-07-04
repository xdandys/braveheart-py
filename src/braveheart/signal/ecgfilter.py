"""ECG wavelet filtering (MATLAB parity for ``ecgfilter.m``).

Two independent passes over the 12 leads:

* **Low-frequency (baseline-wander) pass** — ``mirror`` the lead, run
  :func:`~braveheart.signal.wander.wander_remove` (a high-pass wavelet filter),
  then undo the mirror with ``middlethird``.
* **High-frequency (denoise) pass** — MODWT wavelet denoising via
  :func:`~braveheart.signal.wden.wden` (``'modwtsqtwolog'/'s'/'mln'``).

Note the BraveHeart naming inversion vs DSP convention: in ``Annoparams`` the
``highpass`` flag/level/name drive the *baseline-wander* (LF) pass and the
``lowpass`` flag/level/name drive the *denoise* (HF) pass. This module takes the
already-resolved ``ecgfilter.m`` argument names (``wavelet_filt`` = HF denoise,
``wavelet_filt_lf`` = LF wander), so ``ECG12.filter`` maps
``aps.lowpass -> wavelet_filt`` and ``aps.highpass -> wavelet_filt_lf``.

Leads are passed and returned as a name-keyed dict (the three BraveHeart
functions that touch all 12 leads each use a *different* lead ordering, so
positional bundles are error-prone); the canonical order used here is the
``ECG12`` constructor order.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

from braveheart.math.arrays import middlethird, mirror
from braveheart.signal.wander import wander_remove
from braveheart.signal.wden import wden

# ECG12 constructor lead order (== baseline_shift_hfs stacking order).
LEAD_ORDER: tuple[str, ...] = (
    "I", "II", "III", "avR", "avF", "avL",
    "V1", "V2", "V3", "V4", "V5", "V6",
)  # fmt: skip


def _auto_lf_level(freq: float, hr: float) -> int:
    """Reconstruction level chosen by the ``wavelet_level_lf == 0`` auto path."""
    return int(np.ceil(np.log2((freq / 2.0) / (hr / 60.0))))


def ecgfilter(
    leads: dict[str, npt.ArrayLike],
    freq: float,
    maxRR_hr: float,
    wavelet_filt: int,
    wavelet_level: int,
    wavelet_name: str,
    wavelet_filt_lf: int,
    wavelet_level_lf: int,
    wavelet_name_lf: str,
) -> tuple[dict[str, npt.NDArray[np.float64]], int | str]:
    """Filter the 12 ECG leads; return ``(filtered_leads, final_lf_level)``.

    ``final_lf_level`` is the reconstruction level used by the LF pass (an int),
    or ``'N/A'`` when the LF pass is disabled — matching ``ecgfilter.m``'s
    ``final_lf_wavelet_lvl_min``.
    """
    out: dict[str, npt.NDArray[np.float64]] = {
        name: np.asarray(leads[name], dtype=float).ravel() for name in LEAD_ORDER
    }

    final_lf_level: int | str = "N/A"

    # --- low-frequency (baseline-wander) pass ---
    if wavelet_filt_lf == 1:
        # wander_remove's auto path needs freq/hr when wavelet_level_lf == 0.
        for name in LEAD_ORDER:
            nowander, _approx, _max_lvl = wander_remove(
                mirror(out[name]),
                wavelet_name_lf,
                wavelet_level_lf,
                freq=freq,
                hr=maxRR_hr,
            )
            out[name] = middlethird(nowander)
        # MATLAB reports lead I's chosen level; all leads share it.
        final_lf_level = (
            wavelet_level_lf if wavelet_level_lf > 0 else _auto_lf_level(freq, maxRR_hr)
        )

    # --- high-frequency (denoise) pass ---
    if wavelet_filt == 1:
        for name in LEAD_ORDER:
            out[name] = wden(
                out[name], "modwtsqtwolog", "s", "mln", wavelet_level, wavelet_name
            )

    return out, final_lf_level
