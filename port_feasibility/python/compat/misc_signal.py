"""Remaining Signal-Processing-Toolbox stragglers used by Braveheart.

- medfilt1  (qrs_width_est.m:37)         -> scipy.signal.medfilt
- sgolay    (baseline_shift_hfs.m:59, VCG.m:275) -> least-squares SG differentiation matrix
- polyfit   (findTGauss.m:47,77)         -> numpy.polyfit

Validated against reference/func_goldens_extra.mat.
"""
import os
import numpy as np
import scipy.io as sio
from scipy.signal import medfilt


def medfilt1(x, n):
    """MATLAB medfilt1(x,n), bit-exact for odd AND even n.

    MATLAB uses y[k] = median(x[k-floor(n/2) : k-floor(n/2)+n]) with ZERO-PADDING at
    the edges. For odd n this is identical to scipy.signal.medfilt; for even n the
    window is offset by n/2 and the median averages the two central samples. Verified
    max|Δ|=0 vs MATLAB for n=5,6,11."""
    x = np.asarray(x, float).ravel()
    if n % 2 == 1:
        return medfilt(x, n)
    N, a = x.size, n // 2
    xp = np.concatenate([np.zeros(a), x, np.zeros(n)])
    return np.array([np.median(xp[k:k + n]) for k in range(N)])


def matlab_sgolay(order, framelen):
    """Return MATLAB's sgolay differentiation matrix g (framelen x order+1).

    g[:,p] is the filter whose dot product with the window gives the p-th
    least-squares polynomial coefficient; the code uses conv(x, -g[:,1], 'same')
    for the 1st derivative (MATLAB's factorial(1)/(-dt)^1 * g(:,2) with dt=1)."""
    hf = (framelen - 1) / 2.0
    s = np.arange(-hf, hf + 1.0)
    S = np.vander(s, order + 1, increasing=True)   # columns s^0 .. s^order
    g = S @ np.linalg.inv(S.T @ S)
    return g


def sgolay_deriv1(x, order, framelen):
    """Replicate conv(signal, -g(:,2), 'same') — the 1st-derivative used in the code."""
    g = matlab_sgolay(order, framelen)
    return np.convolve(np.asarray(x, float).ravel(), -g[:, 1], mode="same")


def matlab_polyfit(x, y, deg):
    """MATLAB polyfit == numpy.polyfit (same high->low coefficient order)."""
    return np.polyfit(np.asarray(x, float).ravel(), np.asarray(y, float).ravel(), deg)


def _validate():
    ref = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                       "reference", "func_goldens_extra.mat")
    d = sio.loadmat(ref, squeeze_me=True)
    vm = np.asarray(d["vm"], float)

    def mx(a, b):
        a, b = np.asarray(a, float).ravel(), np.asarray(b, float).ravel()
        return np.max(np.abs(a - b))

    print("medfilt1(vm,5)   max|Δ| =", f"{mx(medfilt1(vm,5),  d['medfilt1_5']):.3e}")
    print("medfilt1(vm,11)  max|Δ| =", f"{mx(medfilt1(vm,11), d['medfilt1_11']):.3e}")
    print("medfilt1(vm,6)   max|Δ| =", f"{mx(medfilt1(vm,6),  d['medfilt1_6']):.3e}  (even window)")
    for fl in (11, 21):
        g = matlab_sgolay(4, fl)
        print(f"sgolay(4,{fl}) g matrix  max|Δ| =", f"{mx(g, d[f'sgolay_g_{fl}']):.3e}")
        print(f"sgolay(4,{fl}) deriv1     max|Δ| =",
              f"{mx(sgolay_deriv1(vm,4,fl), d[f'sgolay_deriv1_{fl}']):.3e}")
    print("polyfit deg1     max|Δ| =", f"{mx(matlab_polyfit(d['polyfit_x'],vm,1), d['polyfit_p1']):.3e}")
    print("polyfit deg3     max|Δ| =", f"{mx(matlab_polyfit(d['polyfit_x'],vm,3), d['polyfit_p3']):.3e}")


if __name__ == "__main__":
    _validate()
