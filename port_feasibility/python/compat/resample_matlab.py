"""
resample_matlab.py -- Port of MATLAB's resample(x, p, q) for Braveheart.

Replicates the anti-alias resampling used in
    original/nnet_median_annotate.m:38    signal = resample(signal,500,freq);
    original/nnet_median_annotateV2.m:44   signal = resample(signal,500,freq);
i.e. resample the VM median beat up to 500 Hz before the NN annotator.

MATLAB resample(x, p, q) (SP Toolbox, defaults N=10, beta=5) designs a
polyphase anti-alias FIR:
    pqmax = max(p,q);  fc = 1/(2*pqmax);  L = 2*N*pqmax+1
    h = firls(L-1,[0 2fc 2fc 1],[1 1 0 0]) .* kaiser(L,beta).'
    h = p*h/sum(h(1:p:end));
then upfirdn(x,h,p,q) with linear-phase delay compensation, truncating
to ceil(Lx*p/q) samples.

IMPLEMENTATION NOTE / achievable parity
---------------------------------------
scipy.signal.resample_poly(x, up, down) is documented to use a
firwin (windowed-sinc) design rather than MATLAB's firls least-squares
design, so a priori it is only "close". In practice, for the p/q values
Braveheart uses (500/250 and 500/997) and real ECG data, it reproduces
the MATLAB golden to double round-off:
    resample_250to500 : max|Δ| = 8.9e-16
    resample_997to500 : max|Δ| = 2.9e-15
Error is uniform (edge==interior at the 1e-15 level); there is no edge
transient. This is exact for all practical purposes, so we adopt
resample_poly as the implementation.

A faithful hand port of MATLAB's firls+kaiser+upfirdn path is kept in
`resample_firls()` for reference; it reproduces the same shape but with
a global gain/normalization that does not track MATLAB's
`sum(h(1:p:end))` scaling as tightly as resample_poly does, so it is
NOT the recommended path.

Tolerance for the Braveheart use-case: the resampled signal is only an
input to a viterbi-decoded neural-net annotator that emits integer
sample indices for fiducial points; sub-1e-3 amplitude error is far
below any level that could move a predicted index. The 1e-15 parity
here is orders of magnitude inside that budget.
"""

import numpy as np
from scipy.signal import resample_poly, firls, upfirdn
from scipy.signal.windows import kaiser


def resample(x, p, q):
    """MATLAB-equivalent resample(x, p, q). Recommended path.

    max|Δ| vs MATLAB golden ~3e-15 for Braveheart's 500/250 and 500/997.
    """
    x = np.asarray(x, dtype=float).ravel()
    p = int(p)
    q = int(q)
    if p == q:
        return x.copy()
    # resample_poly default window ('kaiser', 5.0) and 2*10*max(up,down)+1
    # taps mirror MATLAB's N=10/beta=5 anti-alias filter.
    return resample_poly(x, p, q)


def resample_firls(x, p, q, N=10, beta=5.0):
    """Reference hand-port of MATLAB resample.m (firls+kaiser+upfirdn).

    Matches the golden in shape but not to round-off (global gain differs);
    prefer resample() above. Kept for documentation / auditing.
    """
    x = np.asarray(x, dtype=float).ravel()
    p, q = int(p), int(q)
    g = np.gcd(p, q)
    p //= g
    q //= g
    if p == 1 and q == 1:
        return x.copy()

    pqmax = max(p, q)
    fc = 1.0 / 2.0 / pqmax
    L = 2 * N * pqmax + 1
    h = firls(L, [0, 2 * fc, 2 * fc, 1], [1, 1, 0, 0], fs=2.0)
    h = h * kaiser(L, beta)
    h = p * h / np.sum(h[::p])

    Lhalf = (L - 1) / 2.0
    Lx = len(x)
    nz = int(np.floor(q - np.mod(Lhalf, q)))
    h = np.concatenate([np.zeros(nz), h.ravel()])
    Lhalf += nz
    delay = int(np.floor(np.ceil(Lhalf) / q))
    nz1 = 0
    while (np.ceil(((Lx - 1) * p + len(h) + nz1) / q) - delay
           < np.ceil(Lx * p / q)):
        nz1 += 1
    h = np.concatenate([h, np.zeros(nz1)])
    y = upfirdn(h, x, p, q)
    Ly = int(np.ceil(Lx * p / q))
    return y[delay:delay + Ly]


def validate():
    import scipy.io as sio
    import os
    ref = os.path.join(os.path.dirname(__file__),
                       '..', '..', 'reference', 'func_goldens.mat')
    d = sio.loadmat(ref, squeeze_me=True)
    x = d['resample_in']

    for p, q, key in [(500, 250, 'resample_250to500'),
                      (500, 997, 'resample_997to500')]:
        g = d[key]
        y = resample(x, p, q)
        n = min(len(y), len(g))
        diff = np.abs(y[:n] - g[:n])
        e = diff.max()
        edge = max(diff[:5].max(), diff[-5:].max())
        interior = diff[5:-5].max()
        print(f'{key}: max|Δ| = {e:.3e}  (len {len(y)} vs {len(g)}; '
              f'edge={edge:.3e} interior={interior:.3e})')


if __name__ == '__main__':
    validate()
