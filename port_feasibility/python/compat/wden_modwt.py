"""
MODWT-based wavelet denoising -- Python port of MATLAB's

    wden(X, 'modwtsqtwolog', 's', 'mln', N, wname)

Replicates original/ecgfilter.m:82 (Braveheart high-frequency wavelet filter):

    L1 = wden(L1,'modwtsqtwolog','s','mln',wavelet_level,wavelet_name);

with wavelet_level = 10 and wavelet_name = 'db4'.

Algorithm (matches MATLAB exactly to ~1e-11):
  1. w = modwt(X, wname, level)          -- maximal-overlap DWT, (level+1) x N.
     Rows 0..level-1 are wavelet (detail) coefficients per level, row `level`
     is the final scaling (approximation) coefficients.
  2. Universal ('sqtwolog') threshold value  THR = sqrt(2*log(N)),
     N = number of samples of X.
  3. 'mln' = level-dependent noise rescaling.  For each detail level j
     (1-based) the noise sigma is estimated from the MAD of that level's
     MODWT coefficients and rescaled by the MODWT level factor:

         sigma_j = ( median(|w_j|) / 0.6745 ) * 2^(-(j-1)/2)

     The 2^(-(j-1)/2) factor converts the MODWT coefficient scale (whose
     energy grows by 2^(j-1) versus the orthonormal DWT) to the DWT-equivalent
     scale MATLAB estimates the noise on.  Per-level threshold  t_j = THR*sigma_j.
  4. Soft-threshold ('s') each detail level; the scaling row is left untouched.
  5. X_denoised = imodwt(w, wname).

MODWT / iMODWT are implemented via the FFT pyramid (Percival & Walden).  The
db4/symN scaling & wavelet filters are taken from pywt and TIME-REVERSED to
match MATLAB's filter orientation (verified against the modwt_M golden to 4e-16
and imodwt_band234 golden to 6e-16).

The 'mln' rescaling factor 2^(-(j-1)/2) is the one detail that is not obvious
from the MATLAB docs; it was confirmed empirically against the wden_out golden
(the implied per-level sigma/MAD ratio is exactly 1, 1/sqrt2, 1/2, ... = 2^-(j-1)/2).

Dependencies: numpy, pywt only.
"""

import numpy as np
import pywt

__all__ = ["modwt", "imodwt", "wden_modwtsqtwolog_mln", "wden"]


def _filters(wname):
    """MATLAB-oriented (time-reversed pywt) MODWT scaling/wavelet filters."""
    w = pywt.Wavelet(wname)
    g = np.asarray(w.dec_lo)[::-1] / np.sqrt(2.0)
    h = np.asarray(w.dec_hi)[::-1] / np.sqrt(2.0)
    return g, h


def modwt(x, wname, level):
    """Maximal-overlap DWT.  Returns (level+1) x N array matching MATLAB modwt."""
    x = np.asarray(x, dtype=float).ravel()
    N = x.size
    g, h = _filters(wname)
    G = np.fft.fft(g, N)
    H = np.fft.fft(h, N)
    k = np.arange(N)
    W = np.zeros((level + 1, N))
    Vhat = np.fft.fft(x)
    for j in range(1, level + 1):
        jf = (2 ** (j - 1) * k) % N
        W[j - 1] = np.real(np.fft.ifft(H[jf] * Vhat))
        Vhat = G[jf] * Vhat
    W[level] = np.real(np.fft.ifft(Vhat))
    return W


def imodwt(W, wname):
    """Inverse MODWT.  W is (level+1) x N (as returned by modwt)."""
    W = np.asarray(W, dtype=float)
    Jp1, N = W.shape
    J = Jp1 - 1
    g, h = _filters(wname)
    G = np.fft.fft(g, N)
    H = np.fft.fft(h, N)
    k = np.arange(N)
    Vhat = np.fft.fft(W[J])
    for j in range(J, 0, -1):
        jf = (2 ** (j - 1) * k) % N
        Vhat = np.conj(G[jf]) * Vhat + np.conj(H[jf]) * np.fft.fft(W[j - 1])
    return np.real(np.fft.ifft(Vhat))


def _soft(x, t):
    return np.sign(x) * np.maximum(np.abs(x) - t, 0.0)


def wden_modwtsqtwolog_mln(x, level, wname):
    """
    Replicate wden(x,'modwtsqtwolog','s','mln',level,wname).

    Parameters
    ----------
    x : 1-D array
    level : int (MATLAB wavelet_level, e.g. 10)
    wname : str  (e.g. 'db4')
    """
    x = np.asarray(x, dtype=float).ravel()
    N = x.size
    W = modwt(x, wname, level)
    thr = np.sqrt(2.0 * np.log(N))
    Wc = W.copy()
    for j in range(level):  # 0-based; MODWT level = j+1
        sigma = (np.median(np.abs(W[j])) / 0.6745) * 2.0 ** (-(j) / 2.0)
        Wc[j] = _soft(W[j], thr * sigma)
    # scaling row Wc[level] left untouched
    return imodwt(Wc, wname)


def wden(x, tptr='modwtsqtwolog', sorh='s', scal='mln', level=10, wname='db4'):
    """Thin wrapper mirroring the MATLAB signature for the parameters Braveheart uses."""
    if tptr != 'modwtsqtwolog' or sorh != 's' or scal != 'mln':
        raise NotImplementedError(
            "Only wden(x,'modwtsqtwolog','s','mln',level,wname) is ported.")
    return wden_modwtsqtwolog_mln(x, level, wname)


def validate():
    import scipy.io as sio
    ref = "/media/nas/projekty/biopokusy/utils/braveheart_python/port_feasibility/reference/func_goldens.mat"
    m = sio.loadmat(ref, squeeze_me=True)
    out = wden(m['wden_in'], level=10, wname='db4')
    err = np.max(np.abs(out - m['wden_out']))
    corr = np.corrcoef(out, m['wden_out'])[0, 1]
    print(f"wden_out: max|Δ| = {err:.3e}   corr = {corr:.12f}")
    return err


if __name__ == "__main__":
    validate()
