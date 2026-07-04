"""findpeakswavelet.py -- Python port of BRAVEHEART original/findpeakswavelet.m

Replicates MATLAB `findpeakswavelet.m` (R-peak detector using MODWT wavelet
filtering).  Corresponding MATLAB source and lines being replicated:

  original/findpeakswavelet.m
    - line 25   : max_lvl = floor(log2(length(VM)))
    - lines 32-63: build per-level frequency bands, pick idxU (~40 Hz upper)
                   and idxL (~10 Hz lower)
    - line 66   : M = modwt(mirror(VM), max_lvl, wavelet)
    - lines 70-73: keep only rows idxU:idxL, imodwt, square, middlethird
    - line 78   : q = quantile(R, 100)
    - lines 80-81: findpeaks(R,'MinPeakHeight',q(pkthresh),
                            'MinPeakDistance',round(freq*60/maxbpm))
    - lines 88-108: refine each wavelet peak to the max of VM in a +/-100 ms window

Helper MATLAB files inlined here: mirror.m, middlethird.m, and the MODWT /
IMODWT / quantile / findpeaks routines that MATLAB provides as built-ins.

MODWT / IMODWT: implemented per Percival & Walden ("Wavelet Methods for Time
Series Analysis"), which is exactly the algorithm MATLAB's Wavelet Toolbox
`modwt`/`imodwt` use (periodic boundary, filters scaled by 1/sqrt(2)).  The
sym4 analysis filters come from pywt and match MATLAB `wfilters('sym4')`.

quantile: MATLAB `quantile(X,N)` with scalar N evaluates the empirical quantile
(Hazen / type-5, p_k=(k-0.5)/n interpolation) at the N probabilities
p_i = i/(N+1), i = 1..N.  So q(95) with N=100 is the quantile at p = 95/101.

findpeaks: local maxima strictly greater than both neighbours, filtered by
MinPeakHeight (value > threshold) then MinPeakDistance (greedy, tallest first).

Dependency-light: numpy + pywt only.
"""

import numpy as np
import pywt


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def mirror(a):
    """mirror.m -- [fliplr(A) A fliplr(A)] for a row vector."""
    a = np.asarray(a, dtype=float).ravel()
    return np.concatenate([a[::-1], a, a[::-1]])


def middlethird(a):
    """middlethird.m -- return the central third of the vector."""
    a = np.asarray(a).ravel()
    n = a.size
    if n % 3 != 0:
        raise ValueError("middlethird on wrong size: %d" % n)
    return a[n // 3: 2 * n // 3].copy()


def _modwt_filters(wavelet):
    w = pywt.Wavelet(wavelet)
    g = np.asarray(w.dec_lo, dtype=float) / np.sqrt(2.0)   # scaling
    h = np.asarray(w.dec_hi, dtype=float) / np.sqrt(2.0)   # wavelet
    return g, h


def modwt(x, level, wavelet):
    """Maximal-overlap DWT.  Returns (level+1, N) array; rows 0..level-1 are
    wavelet coefficients W_1..W_level, row `level` is scaling coeffs V_level."""
    g, h = _modwt_filters(wavelet)
    x = np.asarray(x, dtype=float).ravel()
    N = x.size
    L = g.size
    W = np.zeros((level + 1, N))
    V = x.copy()
    for j in range(1, level + 1):
        shift = 1 << (j - 1)          # 2^(j-1)
        Wj = np.zeros(N)
        Vj = np.zeros(N)
        for l in range(L):
            r = (shift * l) % N
            vr = np.roll(V, r)        # V[(t - shift*l) mod N]
            Wj += h[l] * vr
            Vj += g[l] * vr
        W[j - 1] = Wj
        V = Vj
    W[level] = V
    return W


def imodwt(W, wavelet):
    """Inverse MODWT.  Linear, so zeroing rows before calling reconstructs the
    partial (MRA) signal from the retained levels."""
    g, h = _modwt_filters(wavelet)
    L = g.size
    level = W.shape[0] - 1
    N = W.shape[1]
    V = W[level].copy()
    for j in range(level, 0, -1):
        shift = 1 << (j - 1)
        Wj = W[j - 1]
        Vout = np.zeros(N)
        for l in range(L):
            r = (shift * l) % N
            Vout += g[l] * np.roll(V, -r) + h[l] * np.roll(Wj, -r)
        V = Vout
    return V


def matlab_quantile_N(x, N):
    """MATLAB quantile(x, N) with scalar N: Hazen interpolation evaluated at
    probabilities i/(N+1), i = 1..N."""
    x = np.sort(np.asarray(x, dtype=float).ravel())
    n = x.size
    p = np.arange(1, N + 1) / (N + 1.0)
    # Hazen plotting positions of the order statistics
    pos = (np.arange(1, n + 1) - 0.5) / n
    return np.interp(p, pos, x)   # np.interp clamps outside range (like MATLAB)


def findpeaks(x, min_peak_height=None, min_peak_distance=None):
    """MATLAB findpeaks: strictly-greater local maxima, then MinPeakHeight, then
    MinPeakDistance (greedy, keep tallest).  Returns 0-based peak indices."""
    x = np.asarray(x, dtype=float).ravel()
    # strict local maxima (interior points only)
    left = x[1:-1] > x[:-2]
    right = x[1:-1] > x[2:]
    idx = np.where(left & right)[0] + 1

    if min_peak_height is not None:
        idx = idx[x[idx] > min_peak_height]

    if min_peak_distance is not None and idx.size > 0:
        d = int(min_peak_distance)
        order = idx[np.argsort(x[idx])[::-1]]   # tallest first
        keep = []
        removed = np.zeros(x.size, dtype=bool)
        for p in order:
            if removed[p]:
                continue
            keep.append(p)
            lo = max(0, p - d)
            hi = min(x.size, p + d + 1)
            removed[lo:hi] = True
            removed[p] = False
        idx = np.array(sorted(keep), dtype=int)
    return idx


# ---------------------------------------------------------------------------
# main port
# ---------------------------------------------------------------------------
def findpeakswavelet(VM, maxbpm=150, freq=500, pkthresh=95, wavelet='sym4'):
    """Port of findpeakswavelet.m.  Returns (QRS, QRS_wavelet, R) with QRS and
    QRS_wavelet as 0-based sample indices and R the squared wavelet recon."""
    VM = np.asarray(VM, dtype=float).ravel()
    n = VM.size

    max_lvl = int(np.floor(np.log2(n)))

    # per-level frequency bands
    fc = np.zeros((max_lvl, 2))
    for i in range(1, max_lvl + 1):
        fc[i - 1, 1] = freq / (2.0 ** i)
        fc[i - 1, 0] = freq / (2.0 ** (i + 1))
    fc[max_lvl - 1, 0] = 0.0

    Fa, Fb = 40.0, 10.0
    U = fc[:, 1] - Fa
    U = np.where(U < 0, np.nan, U)
    idxU = int(np.nanargmin(U))          # 0-based
    L = fc[:, 0] - Fb
    L = np.where(L < 0, np.nan, L)
    idxL = int(np.nanargmin(L))          # 0-based

    # MODWT of mirrored signal, keep only detail rows idxU..idxL
    M = modwt(mirror(VM), max_lvl, wavelet)
    Mrecon = np.zeros_like(M)
    Mrecon[idxU:idxL + 1, :] = M[idxU:idxL + 1, :]
    R = imodwt(Mrecon, wavelet)
    R = np.abs(R) ** 2
    R = middlethird(R)

    # peak detection on reconstructed signal
    q = matlab_quantile_N(R, 100)
    thresh = q[pkthresh - 1]             # q(pkthresh), 1-based -> 0-based
    mpd = round(freq * 60.0 / maxbpm)
    QRS_wavelet = findpeaks(R, min_peak_height=thresh, min_peak_distance=mpd)

    # refine to VM maxima within +/-100 ms windows
    w = round(100.0 * freq / 1000.0)
    QRS = np.zeros(QRS_wavelet.size, dtype=int)
    for i, pk in enumerate(QRS_wavelet):
        ll = pk - w
        ul = pk + w
        if ll < 0:
            ll = 0
        if ul > n - 1:
            ul = n - 1
        QRS[i] = int(np.argmax(VM[ll:ul + 1])) + ll
    return QRS, QRS_wavelet, R


# ---------------------------------------------------------------------------
def validate():
    import os
    import scipy.io as sio
    ref = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       '..', '..', 'reference', 'func_goldens.mat')
    g = sio.loadmat(ref, squeeze_me=True)
    VM = np.asarray(g['raw_vm'], dtype=float).ravel()
    QRS_g = np.asarray(g['findpeakswavelet_QRS']).ravel().astype(int)
    QRSw_g = np.asarray(g['findpeakswavelet_QRSwav']).ravel().astype(int)
    R_g = np.asarray(g['findpeakswavelet_R'], dtype=float).ravel()

    QRS, QRSw, R = findpeakswavelet(VM)

    # MATLAB indices are 1-based; add 1 to compare
    QRS_1 = QRS + 1
    QRSw_1 = QRSw + 1

    r_corr = np.corrcoef(R, R_g)[0, 1]
    r_err = np.max(np.abs(R - R_g))
    print('R                 max|Δ| = %.3e   corr = %.10f' % (r_err, r_corr))

    def idx_report(name, a, b):
        same = (a.size == b.size) and np.all(a == b)
        if a.size == b.size:
            err = np.max(np.abs(a - b))
        else:
            err = np.nan
        print('%-17s max|Δ| = %s   match=%s  (py=%s gold=%s)'
              % (name, ('%d' % err) if a.size == b.size else 'SIZE',
                 same, list(a), list(b)))
        return same

    m1 = idx_report('QRS', QRS_1, QRS_g)
    m2 = idx_report('QRS_wavelet', QRSw_1, QRSw_g)
    return m1, m2, r_corr, r_err


if __name__ == '__main__':
    validate()
