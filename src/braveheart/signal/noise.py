"""Noise / quality helpers (MATLAB parity).

Ports ``noise_test.m``, ``findHighpassLvl.m``, ``missing_leads.m``,
``mod_z_score.m``, ``median_abs_dev.m`` and ``mean_abs_dev.m`` as pure-array
functions. ``noise_test`` and ``missing_leads`` are the numeric cores of their
class-coupled MATLAB counterparts; the Stage-5 ``ECG12`` wrappers pass the lead
dict and ``Annoparams`` fields.

All variances use MATLAB's sample normalization (``ddof=1``).
"""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np
import numpy.typing as npt

from braveheart.math.arrays import mirror
from braveheart.math.quantile import matlab_median_omitnan
from braveheart.signal.ecgfilter import ecgfilter
from braveheart.signal.wander import wander_remove

# ECG12 fieldnames order (var iteration in missing_leads).
_FN_ORDER: tuple[str, ...] = (
    "I", "II", "III", "avF", "avL", "avR",
    "V1", "V2", "V3", "V4", "V5", "V6",
)  # fmt: skip

# noise_test builds its per-lead arrays in this order (avR, avL, avF).
_NOISE_ORDER: tuple[str, ...] = (
    "I", "II", "III", "avR", "avL", "avF",
    "V1", "V2", "V3", "V4", "V5", "V6",
)  # fmt: skip


def snr(sig: npt.ArrayLike, noise: npt.ArrayLike) -> float:
    """MATLAB ``snr(signal, noise)`` in dB: ``10*log10(Σsig² / Σnoise²)``."""
    sig = np.asarray(sig, dtype=float).ravel()
    noise = np.asarray(noise, dtype=float).ravel()
    return float(10.0 * np.log10(np.sum(sig**2) / np.sum(noise**2)))


def median_abs_dev(x: npt.ArrayLike) -> float:
    """Median absolute deviation: ``median(|x - median(x)|)`` (NaNs propagate)."""
    x = np.asarray(x, dtype=float).ravel()
    return float(np.median(np.abs(x - np.median(x))))


def mean_abs_dev(x: npt.ArrayLike) -> float:
    """Mean absolute deviation: ``mean(|x - mean(x)|)``."""
    x = np.asarray(x, dtype=float).ravel()
    return float(np.mean(np.abs(x - np.mean(x))))


def mod_z_score(x: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """Absolute modified Z score (``mod_z_score.m``).

    ``0.6745 * (x - median) / MAD``; when MAD is 0, fall back to
    ``0.7979 * (x - median) / meanAD``. The median omits NaN; the MAD/meanAD do
    not (matching the MATLAB helpers).
    """
    x = np.asarray(x, dtype=float).ravel()
    x_median = matlab_median_omitnan(x)
    x_mad = median_abs_dev(x)
    if x_mad != 0:
        return np.abs(0.6745 * (x - x_median) / x_mad)
    x_mad = mean_abs_dev(x)
    return np.abs(0.7979 * (x - x_median) / x_mad)


def findhighpass_lvl(cut: float, fs: float) -> int:
    """First wavelet level whose cutoff ``fs/2^(L+1)`` drops below ``cut`` Hz."""
    levels = np.arange(1, 21)
    cutoffs = fs / (2.0 ** (levels + 1))
    ind = np.flatnonzero(cutoffs < cut)
    return int(levels[ind[0]])


def missing_leads(
    leads: Mapping[str, npt.ArrayLike], thresh: float = 1e-5
) -> tuple[int, npt.NDArray[np.intp]]:
    """Detect flat/off leads by near-zero variance.

    Returns ``(missing_flag, which)`` where ``which`` is the 0-based positions
    (in :data:`_FN_ORDER`) of leads with ``var < thresh``.
    """
    v = np.array([np.var(np.asarray(leads[n], dtype=float), ddof=1) for n in _FN_ORDER])
    which = np.flatnonzero(v < thresh).astype(np.intp)
    return (1 if which.size else 0), which


def noise_test(
    leads: dict[str, npt.ArrayLike],
    hz: float,
    hf_thresh: float,
    lf_thresh: float,
    *,
    wavelet_name_lowpass: str = "sym4",
    wavelet_name_highpass: str = "db4",
) -> dict[str, object]:
    """Estimate HF (SNR) and LF (wander-variance) noise (``noise_test.m``).

    Returns a dict with keys ``sig_noise_ratio, hf_noise_flag, hf_noise_matrix,
    hf_noise_min, lf_noise_var, lf_noise_flag, lf_noise_matrix, lf_noise_max``.
    Per-lead arrays are ordered ``I, II, III, avR, avL, avF, V1..V6``.
    """
    # --- HF noise: raw - level-Ln low-pass (denoise) ---
    ln = int(np.ceil(np.log2(hz / (2 * 40))))
    filtered, _lvl = ecgfilter(
        leads, hz, 0, 1, ln, wavelet_name_lowpass, 0, 0, wavelet_name_highpass
    )
    raw = {n: np.asarray(leads[n], dtype=float).ravel() for n in _NOISE_ORDER}
    sig_noise_ratio = np.array(
        [snr(raw[n], raw[n] - filtered[n]) for n in _NOISE_ORDER]
    )
    hf_matrix = (sig_noise_ratio < hf_thresh).astype(float)
    hf_flag = float(hf_matrix.sum())
    hf_min = float(sig_noise_ratio.min())

    # --- LF noise: variance of the auto-level wander component ---
    try:
        lf_noise_var = np.array(
            [
                np.var(
                    wander_remove(
                        mirror(np.asarray(leads[n], dtype=float).ravel()),
                        wavelet_name_highpass,
                        0,
                        freq=hz,
                        hr=30,
                    )[1],
                    ddof=1,
                )
                for n in _NOISE_ORDER
            ]
        )
    except Exception:  # noqa: BLE001 - MATLAB catches all (short-signal level overflow)
        lf_noise_var = np.full(12, np.nan)
    lf_matrix = (lf_noise_var >= lf_thresh).astype(float)
    lf_flag = float(lf_matrix.sum())
    lf_max = float(np.max(lf_noise_var))

    return {
        "sig_noise_ratio": sig_noise_ratio,
        "hf_noise_flag": hf_flag,
        "hf_noise_matrix": hf_matrix,
        "hf_noise_min": hf_min,
        "lf_noise_var": lf_noise_var,
        "lf_noise_flag": lf_flag,
        "lf_noise_matrix": lf_matrix,
        "lf_noise_max": lf_max,
    }
