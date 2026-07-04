"""Baseline-wander removal (MATLAB parity).

Ports ``original/wander_remove.m``::

    max_lvl = wmaxlev(length(signal), wavelet_name_lf);
    [A,D]   = wavedec(signal, max_lvl, wavelet_name_lf);
    approx  = wrcoef('a', A, D, wavelet_name_lf, n);   % level-n approximation
    out     = signal - approx;

``wrcoef('a',A,D,wname,n)`` reconstructs the level-n approximation from a
max_lvl-deep decomposition. Since ``approx_n = approx_max + sum(details_{n+1..max})``,
we keep the level-max approximation and detail bands at levels n+1..max, zero the
detail bands at levels 1..n, and invert with ``pywt.waverec``.

MATLAB's default DWT extension mode 'sym' (half-point symmetric) == pywt
'symmetric'; ``wmaxlev(L,w)`` == ``pywt.dwt_max_level(L, filter_len)``.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt
import pywt


def wmaxlev(data_len: int, wavelet: str) -> int:
    """Match MATLAB ``wmaxlev``: maximum useful decomposition level."""
    w = pywt.Wavelet(wavelet)
    return int(pywt.dwt_max_level(data_len, w.dec_len))


def wander_remove(
    signal: npt.ArrayLike, wavelet_name_lf: str, n: int
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64], int]:
    """Return ``(signal_nowander, approx_signal, max_lvl)``.

    ``n`` is the reconstruction (approximation) level used as the baseline
    estimate.
    """
    # MATLAB-parity: do not change without re-running the golden
    sig = np.asarray(signal, dtype=float).ravel()
    max_lvl = wmaxlev(sig.size, wavelet_name_lf)

    coeffs = pywt.wavedec(sig, wavelet_name_lf, mode="symmetric", level=max_lvl)
    # coeffs = [cA_L, cD_L, cD_{L-1}, ..., cD_1]; details 1..n are the last n.
    kept = [coeffs[0]] + [np.array(c) for c in coeffs[1:]]
    for i in range(1, n + 1):
        kept[-i] = np.zeros_like(kept[-i])

    approx = pywt.waverec(kept, wavelet_name_lf, mode="symmetric")
    approx = approx[: sig.size]  # waverec can return one extra sample

    return sig - approx, approx, max_lvl
