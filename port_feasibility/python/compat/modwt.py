"""MODWT / iMODWT band reconstruction, MATLAB-compatible.

Replicates the Maximal Overlap Discrete Wavelet Transform usage in
original/findpeakswavelet.m:44-52 :

    M      = modwt(mirror(VM), max_lvl, 'sym4');   % (max_lvl+1) x N
    Mrecon = zeros(size(M)); Mrecon(idxU:idxL,:) = M(idxU:idxL,:);
    R      = imodwt(Mrecon, 'sym4');

MATLAB `modwt` returns (J+1) x N: rows 1..J are the wavelet (detail)
coefficients for levels 1..J, row J+1 is the final scaling coefficients.

Normalization / filter convention (validated to ~4e-16 vs golden):
  * MATLAB `modwt`/`imodwt` filter the signal with the *time-reversed*
    orthonormal decomposition filters, which are identically pywt's
    RECONSTRUCTION filters: Lo = wavelet.rec_lo, Hi = wavelet.rec_hi.
    (Using pywt dec_lo/dec_hi directly gives max|Δ|~0.35 -- wrong.)
  * MODWT rescales the orthonormal filters by 1/sqrt(2) so the scaling
    filter sums to 1 (the a-trous normalization). This differs from
    pywt.swt, whose level-j coefficients carry an extra 2^(j/2) factor
    relative to MODWT; that is why we implement MODWT directly rather
    than reusing swt.
  * The a-trous upsampling at level j is done in the frequency domain:
    the DFT of the base filter is subsampled at indices (2^(j-1)*k mod N).

Golden fields (reference/func_goldens.mat): modwt_in, modwt_wavelet='sym4',
modwt_maxlvl=12, modwt_M (13 x 15000), imodwt_band234 (imodwt keeping only
MATLAB sample-index rows 2:4 = wavelet levels 2,3,4).

Measured parity: modwt_M max|Δ| = 4.4e-16 ; imodwt_band234 max|Δ| = 3.3e-16.
"""

import numpy as np
import pywt


def _filters(wavelet):
    """MATLAB modwt scaling/wavelet filters, scaled by 1/sqrt(2)."""
    w = pywt.Wavelet(wavelet)
    lo = np.asarray(w.rec_lo, float) / np.sqrt(2.0)
    hi = np.asarray(w.rec_hi, float) / np.sqrt(2.0)
    return lo, hi


def modwt(x, level, wavelet="sym4"):
    """MATLAB-compatible MODWT.

    Returns an array of shape (level+1, N): rows 0..level-1 are the
    wavelet (detail) coefficients for levels 1..level, row `level` is
    the final scaling coefficients.
    """
    x = np.asarray(x, float).ravel()
    N = x.size
    lo, hi = _filters(wavelet)
    G = np.fft.fft(lo, N)
    H = np.fft.fft(hi, N)
    m = np.arange(N)

    Vhat = np.fft.fft(x)
    W = np.zeros((level + 1, N))
    for j in range(1, level + 1):
        idx = (2 ** (j - 1) * m) % N
        Gup = G[idx]
        Hup = H[idx]
        W[j - 1] = np.real(np.fft.ifft(Hup * Vhat))
        Vhat = Gup * Vhat
    W[level] = np.real(np.fft.ifft(Vhat))
    return W


def imodwt(W, wavelet="sym4"):
    """MATLAB-compatible inverse MODWT.

    W has shape (J+1, N); rows 0..J-1 are wavelet levels 1..J, row J is
    the scaling coefficients. Returns the reconstructed length-N signal.
    """
    W = np.asarray(W, float)
    J = W.shape[0] - 1
    N = W.shape[1]
    lo, hi = _filters(wavelet)
    G = np.fft.fft(lo, N)
    H = np.fft.fft(hi, N)
    m = np.arange(N)

    Vhat = np.fft.fft(W[J])
    for j in range(J, 0, -1):
        idx = (2 ** (j - 1) * m) % N
        Gup = G[idx]
        Hup = H[idx]
        What = np.fft.fft(W[j - 1])
        Vhat = np.conj(Gup) * Vhat + np.conj(Hup) * What
    return np.real(np.fft.ifft(Vhat))


def imodwt_bands(W, keep_rows_1indexed, wavelet="sym4"):
    """Reconstruct keeping only the given MATLAB (1-indexed) rows of W.

    Mirrors: Mrecon = zeros(size(M)); Mrecon(rows,:) = M(rows,:);
             R = imodwt(Mrecon, wavelet);
    """
    Wr = np.zeros_like(np.asarray(W, float))
    for r in keep_rows_1indexed:
        Wr[r - 1] = np.asarray(W, float)[r - 1]
    return imodwt(Wr, wavelet)


def validate():
    from scipy.io import loadmat

    d = loadmat(
        "/media/nas/projekty/biopokusy/utils/braveheart_python/port_feasibility/reference/func_goldens.mat",
        squeeze_me=True,
    )
    x = np.asarray(d["modwt_in"], float)
    Mg = np.asarray(d["modwt_M"], float)
    J = int(d["modwt_maxlvl"])
    wav = str(d["modwt_wavelet"])
    bandg = np.asarray(d["imodwt_band234"], float)

    M = modwt(x, J, wav)
    print("modwt_M            max|Δ| = %.3e" % np.max(np.abs(M - Mg)))

    band = imodwt_bands(Mg, [2, 3, 4], wav)
    print("imodwt_band234     max|Δ| = %.3e" % np.max(np.abs(band - bandg)))

    rec = imodwt(Mg, wav)
    print("imodwt full vs in  max|Δ| = %.3e" % np.max(np.abs(rec - x)))


if __name__ == "__main__":
    validate()
