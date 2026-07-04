"""Replicate MATLAB interp1(V, Xq, 'spline') 2-argument not-a-knot cubic spline.

Ports original/VCG.m:151 'stretch_x':
    interp_t = 1:delta:length(obj.X);
    stretched_X = interp1(obj.X, interp_t, 'spline');

In the 2-argument form interp1(V, Xq, 'spline'), the sample points are
implicitly 1:length(V) and Xq are fractional 1-based indices. MATLAB 'spline'
is a not-a-knot cubic spline, which is exactly scipy CubicSpline with
bc_type='not-a-knot' (NOT 'natural').
"""
import numpy as np
from scipy.interpolate import CubicSpline


def interp1_spline(V, Xq):
    """MATLAB interp1(V, Xq, 'spline') 2-arg form.

    V   : sample values (sample points implicitly 1..len(V), 1-based).
    Xq  : query points as fractional 1-based indices.
    """
    V = np.asarray(V, dtype=float)
    Xq = np.asarray(Xq, dtype=float)
    N = V.shape[0]
    x = np.arange(1, N + 1, dtype=float)  # 1-based sample points
    cs = CubicSpline(x, V, bc_type='not-a-knot')
    return cs(Xq)


def stretch_x_query(N, stretch_factor):
    """Build interp_t = 1:1/stretch_factor:N (MATLAB colon semantics)."""
    delta = 1.0 / stretch_factor
    # MATLAB 1:delta:N -> inclusive endpoint governed by floating steps
    n = int(np.floor((N - 1) / delta + 1e-10))
    return 1.0 + delta * np.arange(n + 1)


def validate():
    import scipy.io as sio
    d = sio.loadmat(
        '/media/nas/projekty/biopokusy/utils/braveheart_python/port_feasibility/reference/func_goldens.mat',
        squeeze_me=True)
    Xq = d['interp_t']
    X = d['X']
    vm = d['vm']
    gX = d['interp1_spline_X']
    gVM = d['interp1_spline_VM']

    oX = interp1_spline(X, Xq)
    oVM = interp1_spline(vm, Xq)

    print('max|Δ| interp1_spline_X  =', np.max(np.abs(oX - gX)))
    print('max|Δ| interp1_spline_VM =', np.max(np.abs(oVM - gVM)))

    # verify query construction matches golden interp_t
    q = stretch_x_query(len(X), 2)
    print('max|Δ| interp_t query    =', np.max(np.abs(q - Xq)), 'len', len(q), len(Xq))


if __name__ == '__main__':
    validate()
