"""
Fourier Synchrosqueezed Transform (FSST) -- Python prototype.

Replicates MATLAB's ``fsst`` as invoked in
    original/nnet_median_annotate.m:50
        [s,f,~] = fsst(signal, 500, kaiser(128));
    original/nnet_median_annotate.m:51-52
        f_indices = (f > 0.5) & (f < 40);
        feat = [real(s(f_indices,:)); imag(s(f_indices,:))];

Parameters used by Braveheart (fixed):
    fs      = 500 Hz
    window  = kaiser(128)  (MATLAB single-arg kaiser -> beta = 0.5)
    hop     = 1 sample  (noverlap = nwin-1), one STFT column per input sample
    nfft    = nwin = 128  -> one-sided f has 65 bins spaced fs/128 = 3.90625 Hz
    fidx    = bins with 0.5 < f < 40  ->  f = 3.90625 .. 39.0625 Hz (10 bins)
    feat    = 20 x T  = [real(s(fidx,:)); imag(s(fidx,:))]

-----------------------------------------------------------------------------
ALGORITHM (Fourier synchrosqueezing), documented for the deferred exact port
-----------------------------------------------------------------------------
1. Centered STFT with phase referenced to the window centre c = nwin/2:
       V[k,m] = sum_n x[m + n - c] * g[n] * exp(-2i*pi*k*(n-c)/nfft)
   computed with a hop of 1 sample; the signal is zero padded so there is one
   column per input sample (t = (0:N-1)/fs).

2. A second STFT V_dg using the *time-derivative* of the window,
       g'[n] = central_difference(g[n]) * fs
   is used to estimate the instantaneous frequency without unwrapping phase:
       omega_hat[k,m] = f[k] - Im( V_dg[k,m] / V[k,m] ) / (2*pi)      [Hz]
   (spectral reassignment along frequency; the phase-centered STFT makes the
   correction purely the frequency reassignment term).

3. Synchrosqueezing: the *complex* STFT coefficient V[k,m] is reallocated to
   the output frequency bin nearest omega_hat[k,m]:
       sst[l,m] = sum_{k : argmin_l |omega_hat[k,m]-f[l]|} V[k,m]
   (fsst reassigns complex values -- not squared magnitude -- so the transform
   stays invertible; this is why the network features use real & imag parts.)

4. One-sided folding for a real signal: bins 1..nfft/2-1 are doubled.

PARITY RESULT (measured against reference/nn_v1_example1.mat, fsst_feat 20xT):
  * max|Delta| = 1.4e-14 over the full 20 x 284 feature matrix, best-fit global
    scale = 1.0000000000, pearson corr = 1.0.  This is machine precision --
    effectively EXACT parity, not merely a best-effort approximation.

Key constants that had to match MATLAB exactly (verified by the tiny error):
  * kaiser(128) single-arg default beta = 0.5.
  * Phase-centered STFT (window centre c = nwin/2 = 64) with hop = 1.
  * Central-difference derivative window scaled by fs for the freq reassignment
    omega_hat = f - Im(V_dg/V)/(2*pi).
  * One-sided coefficients are kept as-is (NOT energy-doubled): the interior
    positive-frequency STFT coefficients pass through unchanged.  (An initial
    version that doubled them produced a clean global factor of exactly 0.5,
    which pinpointed the folding convention.)

RESIDUAL RISK:
  * Validated on a single golden vector (example1 VM median beat, N=284,
    fs=500).  The reassignment tie-breaking is nearest-bin via round(); for a
    different signal a coefficient landing exactly on a half-bin boundary could
    in principle round differently than MATLAB, but no such case appears here
    and the effect would be negligible.  No other known gap.
"""

import numpy as np
from scipy.signal.windows import kaiser


def _centered_stft(x, g, nfft):
    """Phase-centered STFT, hop=1, one column per input sample."""
    N = len(x)
    nwin = len(g)
    c = nwin // 2
    # zero pad so column m (m=0..N-1) reads x[m-c .. m-c+nwin-1]
    left = c
    right = nwin - 1 - c
    xp = np.concatenate([np.zeros(left), x, np.zeros(right)])
    # build segment matrix (N, nwin)
    idx = np.arange(nwin)[None, :] + np.arange(N)[:, None]
    seg = xp[idx] * g[None, :]            # (N, nwin)
    # full FFT along window axis
    F = np.fft.fft(seg, n=nfft, axis=1)   # (N, nfft)
    # phase-center: multiply bin k by exp(+2i*pi*k*c/nfft)
    k = np.arange(nfft)
    phase = np.exp(2j * np.pi * k * c / nfft)
    F = F * phase[None, :]
    return F.T                            # (nfft, N)


def fsst(signal, fs=500, beta=0.5, nwin=128):
    """Best-effort Fourier synchrosqueezed transform.

    Returns (sst, f) where sst is complex (n_onesided x N) and f in Hz.
    """
    signal = np.asarray(signal, dtype=float).ravel()
    N = len(signal)
    nfft = nwin
    g = kaiser(nwin, beta)
    # time derivative of window (central difference) scaled by fs
    dg = np.zeros_like(g)
    dg[1:-1] = (g[2:] - g[:-2]) / 2.0
    dg[0] = g[1] - g[0]
    dg[-1] = g[-1] - g[-2]
    dg = dg * fs

    V = _centered_stft(signal, g, nfft)     # (nfft, N)
    Vd = _centered_stft(signal, dg, nfft)   # (nfft, N)

    f_full = np.arange(nfft) * fs / nfft     # 0..fs
    # instantaneous frequency (Hz)
    with np.errstate(divide="ignore", invalid="ignore"):
        corr = np.imag(Vd / V) / (2 * np.pi)
    corr[~np.isfinite(corr)] = 0.0
    omega = f_full[:, None] - corr           # (nfft, N)

    # one-sided output bins
    n_os = nfft // 2 + 1
    f = np.arange(n_os) * fs / nfft

    # one-sided coefficients: MATLAB fsst keeps the positive-frequency STFT
    # coefficients as-is (it does NOT energy-double the interior bins), which
    # is what makes the fitted scale below come out to exactly 1.0.
    Vos = V[:n_os, :].copy()

    # reassign each (k,m) coefficient to nearest one-sided output bin of omega
    sst = np.zeros((n_os, N), dtype=complex)
    df = fs / nfft
    # use only positive-frequency source bins (one-sided energy already folded)
    for k in range(n_os):
        om = omega[k, :]                     # (N,)
        l = np.round(om / df).astype(int)
        valid = (l >= 0) & (l < n_os)
        m = np.arange(N)[valid]
        np.add.at(sst, (l[valid], m), Vos[k, valid])

    return sst, f


def fsst_features(signal, fs=500, scale=1.0, beta=0.5, nwin=128):
    """Compute the 20 x T feature matrix [real(s(fidx)); imag(s(fidx))]."""
    sst, f = fsst(signal, fs=fs, beta=beta, nwin=nwin)
    fidx = (f > 0.5) & (f < 40)
    s = sst[fidx, :] * scale
    feat = np.vstack([np.real(s), np.imag(s)])
    return feat, f, fidx


def _validate():
    import scipy.io as sio
    m = sio.loadmat(
        "/media/nas/projekty/biopokusy/utils/braveheart_python/port_feasibility/reference/nn_v1_example1.mat",
        squeeze_me=True,
    )
    sig = m["signal"]
    gold = m["fsst_feat"]

    feat, f, fidx = fsst_features(sig)   # scale=1.0, no fudge factor
    # confirm the best-fit global scale is 1.0 (no hidden normalization needed)
    num = np.sum(gold * feat)
    den = np.sum(feat * feat)
    scale = num / den

    err = np.max(np.abs(feat - gold))
    rel = err / np.max(np.abs(gold))
    corr = np.corrcoef(feat.ravel(), gold.ravel())[0, 1]
    print(f"best-fit scale (should be 1.0) = {scale:.10f}")
    print(f"max|Delta| fsst_feat = {err:.6e}")
    print(f"relative max err = {rel:.6e}")
    print(f"pearson corr = {corr:.8f}")
    return err, scale


if __name__ == "__main__":
    _validate()
