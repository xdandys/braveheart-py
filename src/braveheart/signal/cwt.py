"""Analytic Generalized Morse Wavelet CWT — MATLAB ``cwt`` parity.

Replicates MATLAB's ``[coefs, freqs] = cwt(sig, hz)`` with its default analytic
Generalized Morse Wavelet (gamma=3, beta=20, 10 voices/octave, 'reflection'
boundary) as used by ``original/find_and_interpolate_pacing_spikes_12L.m:74``.
Only numpy/scipy are used. MATLAB's analytic Morse wavelet has a closed form in
the frequency domain, so the whole CWT is reproduced exactly via FFT-domain
filtering (validated to ~2.6e-16 on the complex coefficients and freqs).

Algorithm (matches ``cwtfilterbank``):
  * Peak-normalized ("bandpass"/L1) analytic Morse wavelet in frequency:
    ``psi(w) = c * w^beta * exp(-w^gamma)`` for ``w > 0`` (else 0), with
    ``c = 2 / (w_peak^beta * exp(-w_peak^gamma))`` so the peak value is 2 and
    ``w_peak = (beta/gamma)^(1/gamma)``.
  * Scales from frequencies: ``a = w_peak * Fs / (2*pi*f)``.
  * 'reflection' boundary: extend by ``N//2`` reflected samples each side,
    filter, return the central N.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt
from scipy.optimize import brentq
from scipy.special import gamma as _gammafn

# MATLAB default Morse wavelet parameters (symmetry gamma, time-bandwidth beta).
DEFAULT_GAMMA = 3.0
DEFAULT_BETA = 20.0
DEFAULT_VOICES_PER_OCTAVE = 10


def cwt_morse(
    sig: npt.ArrayLike,
    hz: float,
    freqs: npt.ArrayLike | None = None,
    gamma: float = DEFAULT_GAMMA,
    beta: float = DEFAULT_BETA,
    voices_per_octave: int = DEFAULT_VOICES_PER_OCTAVE,
    boundary: str = "reflection",
) -> tuple[npt.NDArray[np.complex128], npt.NDArray[np.float64]]:
    """Analytic Morse-wavelet CWT matching MATLAB ``cwt(sig, hz)``.

    ``freqs`` (Hz, highest first) may be supplied for bit-exact parity with
    MATLAB's ``freqs`` output; if None, a geometric grid is built from the signal
    length (endpoints approximate — see :func:`_default_freqs`). Returns
    ``(coefs, freqs)`` with ``coefs`` of shape ``(len(freqs), len(sig))``.
    """
    # MATLAB-parity: do not change without re-running the golden
    x = np.asarray(sig, dtype=float).ravel()
    n = x.size
    w_peak = (beta / gamma) ** (1.0 / gamma)

    if freqs is None:
        freq_grid = _default_freqs(n, hz, w_peak, voices_per_octave, gamma, beta)
    else:
        freq_grid = np.asarray(freqs, dtype=float).ravel()

    scales = w_peak * hz / (2.0 * np.pi * freq_grid)

    if boundary == "reflection":
        h = n // 2
        left = x[:h][::-1]
        right = x[n - h :][::-1]
        xe = np.concatenate([left, x, right])
        off = h
    elif boundary == "none":
        xe = x
        off = 0
    else:
        raise ValueError("boundary must be 'reflection' or 'none'")

    ne = xe.size
    omega = np.fft.fftfreq(ne) * 2.0 * np.pi  # rad/sample, incl. negatives
    xf = np.fft.fft(xe)

    c = 2.0 / ((w_peak**beta) * np.exp(-(w_peak**gamma)))
    coefs = np.empty((scales.size, n), dtype=complex)
    for i, s in enumerate(scales):
        so = s * omega
        psi = np.zeros(ne)
        pos = so > 0
        psi[pos] = c * (so[pos] ** beta) * np.exp(-(so[pos] ** gamma))
        w = np.fft.ifft(xf * psi)
        coefs[i] = w[off : off + n]

    return coefs, freq_grid


def _morse_time_std(gamma: float, beta: float) -> float:
    """Exact time-domain standard deviation of the analytic Morse wavelet."""

    def integ(p: float) -> float:  # int_0^inf w^p exp(-2 w^gamma) dw
        return float(2.0 ** (-(p + 1) / gamma) * _gammafn((p + 1) / gamma))

    num = (
        beta**2 * integ(2 * beta - 2)
        - 2 * beta * gamma * integ(2 * beta + gamma - 2)
        + gamma**2 * integ(2 * beta + 2 * gamma - 2)
    )
    return float(np.sqrt(num / integ(2 * beta)))


def _default_freqs(
    n: int,
    hz: float,
    w_peak: float,
    voices_per_octave: int,
    gamma: float = DEFAULT_GAMMA,
    beta: float = DEFAULT_BETA,
) -> npt.NDArray[np.float64]:
    """Reproduce MATLAB ``cwtfreqbounds``' default frequency grid (Hz, high first).

    High bound: smallest scale at which the peak-normalized Morse wavelet has
    dropped to 50% of its peak at Nyquist (MATLAB's default 'cutoff'). Low bound:
    4 wavelet time-domain std span the signal length. Geometric grid with
    ``2^(1/voices)`` spacing. Reproduces the golden ``cwt_freqs`` to ~9e-14; pass
    the MATLAB ``freqs`` for bit-exactness.
    """

    def morse_norm(w: float) -> float:
        return float((w / w_peak) ** beta * np.exp(-(w**gamma - w_peak**gamma)))

    x_hi = brentq(lambda w: morse_norm(w) - 0.5, w_peak, w_peak * 10.0)
    min_scale = x_hi / np.pi

    sig_t = _morse_time_std(gamma, beta)
    max_scale = n / (4.0 * sig_t)

    n_octaves = np.log2(max_scale / min_scale)
    n_freqs = int(np.round(voices_per_octave * n_octaves)) + 1
    a0 = 2.0 ** (1.0 / voices_per_octave)
    scales = min_scale * a0 ** np.arange(n_freqs)
    return np.asarray(w_peak * hz / (2.0 * np.pi * scales), dtype=float)


def high_freq_coeff_magnitude(
    sig: npt.ArrayLike,
    hz: float,
    pacer_maxscale: int,
    freqs: npt.ArrayLike | None = None,
) -> npt.NDArray[np.float64]:
    """Spike-detection feature: ``sum(abs(coefs[:pacer_maxscale]), axis=0)``.

    Mirrors ``high_freq_coeffs = sum(abs(coefficients(1:maxrow, :)), 1);`` in
    ``find_and_interpolate_pacing_spikes_12L.m``.
    """
    coefs, _ = cwt_morse(sig, hz, freqs=freqs)
    return np.sum(np.abs(coefs[:pacer_maxscale, :]), axis=0)
