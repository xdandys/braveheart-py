"""5-point stencil derivatives for the Braveheart ECG project.

Ports:
  - original/deriv5.m:23   (first derivative, 5-point stencil)
  - original/deriv2nd5.m:24 (second derivative, 5-point stencil)

Both take (f, what) with what[0] in {'t' taylor, 'p' parabolic}.

deriv5:      a = 1/12 (t) or -1/5 (p);  b = -1/2 - a
             der[2:N-2] = a*(f[0:N-4] - f[4:N]) + b*(f[1:N-3] - f[3:N-1])
deriv2nd5:   a = -1/12 (t) or 2/7 (p);  b = 1 - 4a;  c = -2*(1 - 3a)
             der[2:N-2] = a*(f[0:N-4] + f[4:N]) + b*(f[1:N-3] + f[3:N-1]) + c*f[2:N-2]

First two and last two samples are NaN (edges).
"""

import numpy as np


def _coeffs_ok(what):
    return str(what)[0].lower()


def deriv5(f, what):
    """First derivative, 5-point stencil (deriv5.m:23)."""
    c = _coeffs_ok(what)
    if c == 't':
        a = 1.0 / 12.0
    elif c == 'p':
        a = -1.0 / 5.0
    else:
        raise ValueError('deriv5: expecting "t" or "p", got "%s"' % what)
    b = -0.5 - a
    f = np.asarray(f, dtype=float).ravel()
    N = f.size
    der = np.full(N, np.nan, dtype=float)
    der[2:N - 2] = a * (f[0:N - 4] - f[4:N]) + b * (f[1:N - 3] - f[3:N - 1])
    return der


def deriv2nd5(f, what):
    """Second derivative, 5-point stencil (deriv2nd5.m:24)."""
    c_ = _coeffs_ok(what)
    if c_ == 't':
        a = -1.0 / 12.0
    elif c_ == 'p':
        a = 2.0 / 7.0
    else:
        raise ValueError('deriv2nd5: expecting "t" or "p", got "%s"' % what)
    b = 1.0 - 4.0 * a
    c = -2.0 * (1.0 - 3.0 * a)
    f = np.asarray(f, dtype=float).ravel()
    N = f.size
    der = np.full(N, np.nan, dtype=float)
    der[2:N - 2] = a * (f[0:N - 4] + f[4:N]) + b * (f[1:N - 3] + f[3:N - 1]) + c * f[2:N - 2]
    return der


def _maxerr(got, want):
    got = np.asarray(got, dtype=float).ravel()
    want = np.asarray(want, dtype=float).ravel()
    # treat NaN==NaN as equal
    mask = ~(np.isnan(got) & np.isnan(want))
    if not np.any(mask):
        return 0.0
    return float(np.nanmax(np.abs(got[mask] - want[mask])))


def validate():
    from scipy.io import loadmat
    m = loadmat('/media/nas/projekty/biopokusy/utils/braveheart_python/port_feasibility/reference/func_goldens.mat',
                squeeze_me=True)
    f = m['deriv5_in']
    outs = {
        'deriv5_out_t': (deriv5(f, 't'), m['deriv5_out_t']),
        'deriv5_out_p': (deriv5(f, 'p'), m['deriv5_out_p']),
        'deriv2nd5_out_t': (deriv2nd5(f, 't'), m['deriv2nd5_out_t']),
        'deriv2nd5_out_p': (deriv2nd5(f, 'p'), m['deriv2nd5_out_p']),
    }
    for k, (got, want) in outs.items():
        print('max|Δ| %s = %.3e' % (k, _maxerr(got, want)))


if __name__ == '__main__':
    validate()
