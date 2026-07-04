"""MODWT / inverse MODWT, MATLAB-compatible (single canonical implementation).

Replicates MATLAB's Wavelet-Toolbox ``modwt``/``imodwt`` (Maximal Overlap
Discrete Wavelet Transform) used by ``original/findpeakswavelet.m`` and, via
:mod:`braveheart.signal.wden`, by ``original/ecgfilter.m``. ``pywt`` has no
MODWT, so it is implemented directly here via the à-trous FFT pyramid
(Percival & Walden). The three duplicate feasibility implementations
(``compat/modwt.py``, ``compat/wden_modwt.py``, ``compat/findpeakswavelet.py``)
are consolidated into this one; it is validated against ``modwt_M``,
``imodwt_band234``, ``wden_out`` and the ``findpeakswavelet`` goldens.

MATLAB ``modwt`` returns ``(J+1) x N``: rows 0..J-1 are the wavelet (detail)
coefficients for levels 1..J, row J is the final scaling coefficients.

Filter convention (validated to ~4e-16 vs golden): MATLAB filters with the
orthonormal *reconstruction* filters ``rec_lo``/``rec_hi`` (for an orthogonal
wavelet, identical to the time-reversed decomposition filters), each rescaled by
``1/sqrt(2)`` so the scaling filter sums to 1 (a-trous normalization). Using
``dec_lo``/``dec_hi`` un-reversed gives max|Δ| ~ 0.35 — wrong. This differs from
``pywt.swt``, whose level-j coefficients carry an extra ``2^(j/2)`` factor.
"""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import numpy.typing as npt
import pywt


def _filters(wavelet: str) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """MODWT scaling/wavelet filters: pywt reconstruction filters scaled 1/sqrt(2)."""
    # MATLAB-parity: do not change without re-running the golden
    w = pywt.Wavelet(wavelet)
    lo = np.asarray(w.rec_lo, dtype=float) / np.sqrt(2.0)
    hi = np.asarray(w.rec_hi, dtype=float) / np.sqrt(2.0)
    return lo, hi


def modwt(
    x: npt.ArrayLike, level: int, wavelet: str = "sym4"
) -> npt.NDArray[np.float64]:
    """MATLAB-compatible MODWT.

    Returns an array of shape ``(level+1, N)``: rows 0..level-1 are the wavelet
    (detail) coefficients for levels 1..level, row ``level`` is the final scaling
    coefficients.
    """
    sig = np.asarray(x, dtype=float).ravel()
    n = sig.size
    lo, hi = _filters(wavelet)
    g = np.fft.fft(lo, n)
    h = np.fft.fft(hi, n)
    m = np.arange(n)

    v_hat = np.fft.fft(sig)
    w = np.zeros((level + 1, n))
    for j in range(1, level + 1):
        idx = (2 ** (j - 1) * m) % n
        g_up = g[idx]
        h_up = h[idx]
        w[j - 1] = np.real(np.fft.ifft(h_up * v_hat))
        v_hat = g_up * v_hat
    w[level] = np.real(np.fft.ifft(v_hat))
    return w


def imodwt(w: npt.ArrayLike, wavelet: str = "sym4") -> npt.NDArray[np.float64]:
    """MATLAB-compatible inverse MODWT.

    ``w`` has shape ``(J+1, N)`` as returned by :func:`modwt`. Returns the
    reconstructed length-N signal.
    """
    coeffs = np.asarray(w, dtype=float)
    j_max = coeffs.shape[0] - 1
    n = coeffs.shape[1]
    lo, hi = _filters(wavelet)
    g = np.fft.fft(lo, n)
    h = np.fft.fft(hi, n)
    m = np.arange(n)

    v_hat = np.fft.fft(coeffs[j_max])
    for j in range(j_max, 0, -1):
        idx = (2 ** (j - 1) * m) % n
        g_up = g[idx]
        h_up = h[idx]
        w_hat = np.fft.fft(coeffs[j - 1])
        v_hat = np.conj(g_up) * v_hat + np.conj(h_up) * w_hat
    return np.real(np.fft.ifft(v_hat))


def imodwt_bands(
    w: npt.ArrayLike, keep_rows_1indexed: Iterable[int], wavelet: str = "sym4"
) -> npt.NDArray[np.float64]:
    """Inverse MODWT keeping only the given MATLAB (1-indexed) rows of ``w``.

    Mirrors ``Mrecon = zeros(size(M)); Mrecon(rows,:) = M(rows,:); imodwt(Mrecon)``.
    """
    coeffs = np.asarray(w, dtype=float)
    reduced = np.zeros_like(coeffs)
    for r in keep_rows_1indexed:
        reduced[r - 1] = coeffs[r - 1]
    return imodwt(reduced, wavelet)
