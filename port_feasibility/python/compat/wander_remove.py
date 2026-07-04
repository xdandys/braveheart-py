"""Port of original/wander_remove.m (BRAVEHEART) baseline-wander removal.

Replicates original/wander_remove.m:31-59.

MATLAB:
    max_lvl = wmaxlev(length(signal), wavelet_name_lf);
    [A,D]   = wavedec(signal, max_lvl, wavelet_name_lf);
    approx  = wrcoef('a', A, D, wavelet_name_lf, n);   % level-n approximation
    out     = signal - approx;

wrcoef('a',A,D,wname,n) reconstructs the level-n APPROXIMATION from a
max_lvl-deep decomposition. Since
    approx_n = approx_max + sum(details_{n+1..max}),
we keep the level-max approximation and the detail bands at levels n+1..max,
zero the detail bands at levels 1..n, and invert with pywt.waverec.

MATLAB's default DWT extension mode 'sym' (half-point symmetric) == pywt
mode 'symmetric'. wmaxlev(L,w) == pywt.dwt_max_level(L, filter_len).
"""

import numpy as np
import pywt


def wmaxlev(data_len, wavelet):
    """Match MATLAB wmaxlev: max useful decomposition level."""
    w = pywt.Wavelet(wavelet)
    return pywt.dwt_max_level(data_len, w.dec_len)


def wander_remove(signal, wavelet_name_lf, n):
    """Return (signal_nowander, approx_signal, max_lvl).

    signal : 1-D array
    wavelet_name_lf : e.g. 'sym4'
    n : reconstruction (approximation) level used as the baseline estimate.
    """
    signal = np.asarray(signal, dtype=float).ravel()
    max_lvl = wmaxlev(signal.size, wavelet_name_lf)

    coeffs = pywt.wavedec(signal, wavelet_name_lf, mode='symmetric',
                          level=max_lvl)
    # coeffs = [cA_L, cD_L, cD_{L-1}, ..., cD_1]; details 1..n are the last n.
    kept = [coeffs[0]] + [np.array(c) for c in coeffs[1:]]
    for i in range(1, n + 1):
        kept[-i] = np.zeros_like(kept[-i])

    approx = pywt.waverec(kept, wavelet_name_lf, mode='symmetric')
    approx = approx[:signal.size]  # waverec can return one extra sample

    out = signal - approx
    return out, approx, max_lvl


def validate():
    import scipy.io as sio
    d = sio.loadmat(
        '/media/nas/projekty/biopokusy/utils/braveheart_python/port_feasibility/reference/func_goldens.mat',
        squeeze_me=True)
    sig = np.asarray(d['wander_in'], dtype=float).ravel()
    wname = str(d['wander_wavelet'])
    n = int(d['wander_n'])

    out, approx, max_lvl = wander_remove(sig, wname, n)

    print('wander_maxlvl: got', max_lvl, 'golden', int(d['wander_maxlvl']))
    print('max|Δ| approx =', np.max(np.abs(approx - np.asarray(d['wander_approx']).ravel())))
    print('max|Δ| out    =', np.max(np.abs(out - np.asarray(d['wander_out']).ravel())))


if __name__ == '__main__':
    validate()
