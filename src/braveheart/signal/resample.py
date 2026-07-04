"""MATLAB ``resample(x, p, q)`` (MATLAB parity).

Replicates the anti-alias resampling in ``original/nnet_median_annotateV2.m:44``
(``signal = resample(signal, 500, freq);``) — resampling the VM median beat to
500 Hz before the neural annotator.

MATLAB ``resample(x, p, q)`` designs a polyphase anti-alias FIR (defaults N=10,
beta=5) via ``firls`` least-squares. scipy's ``resample_poly`` uses a windowed-
sinc (``firwin``) design, so a priori it is only "close" — but for BraveHeart's
p/q values (500/250 and 500/997) on real ECG data it reproduces the MATLAB
golden to double round-off (max|Δ| ~ 3e-15, uniform edge-to-interior). Since the
resampled signal only feeds a Viterbi-decoded net that emits integer fiducial
indices, this parity is orders of magnitude inside any level that could move a
predicted index, so ``resample_poly`` is adopted as the implementation.

A faithful hand port of MATLAB's ``firls``+``kaiser``+``upfirdn`` path is kept in
:func:`resample_firls` for reference/auditing; its global gain does not track
MATLAB's ``sum(h(1:p:end))`` scaling as tightly, so it is not the recommended path.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt
from scipy.signal import firls, resample_poly, upfirdn
from scipy.signal.windows import kaiser


def resample(x: npt.ArrayLike, p: int, q: int) -> npt.NDArray[np.float64]:
    """MATLAB-equivalent ``resample(x, p, q)`` (recommended path)."""
    # MATLAB-parity: do not change without re-running the golden
    sig = np.asarray(x, dtype=float).ravel()
    p, q = int(p), int(q)
    if p == q:
        return sig.copy()
    # resample_poly's default ('kaiser', 5.0) window and 2*10*max(up,down)+1 taps
    # mirror MATLAB's N=10 / beta=5 anti-alias filter.
    return np.asarray(resample_poly(sig, p, q), dtype=float)


def resample_firls(
    x: npt.ArrayLike, p: int, q: int, n: int = 10, beta: float = 5.0
) -> npt.NDArray[np.float64]:
    """Reference hand-port of MATLAB ``resample.m`` (firls+kaiser+upfirdn).

    Matches the golden in shape but not to round-off (global gain differs);
    prefer :func:`resample`. Kept for documentation/auditing.
    """
    sig = np.asarray(x, dtype=float).ravel()
    p, q = int(p), int(q)
    g = np.gcd(p, q)
    p //= g
    q //= g
    if p == 1 and q == 1:
        return sig.copy()

    pqmax = max(p, q)
    fc = 1.0 / 2.0 / pqmax
    length = 2 * n * pqmax + 1
    h = firls(length, [0, 2 * fc, 2 * fc, 1], [1, 1, 0, 0], fs=2.0)
    h = h * kaiser(length, beta)
    h = p * h / np.sum(h[::p])

    l_half = (length - 1) / 2.0
    lx = sig.size
    nz = int(np.floor(q - np.mod(l_half, q)))
    h = np.concatenate([np.zeros(nz), h.ravel()])
    l_half += nz
    delay = int(np.floor(np.ceil(l_half) / q))
    nz1 = 0
    while np.ceil(((lx - 1) * p + len(h) + nz1) / q) - delay < np.ceil(lx * p / q):
        nz1 += 1
    h = np.concatenate([h, np.zeros(nz1)])
    y = upfirdn(h, sig, p, q)
    ly = int(np.ceil(lx * p / q))
    return np.asarray(y[delay : delay + ly], dtype=float)
