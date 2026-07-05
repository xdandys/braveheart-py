"""5-point-stencil derivatives (MATLAB parity).

Ports ``original/deriv5.m`` (first derivative) and ``original/deriv2nd5.m``
(second derivative). Both take ``(f, what)`` where ``what`` selects the stencil
family: ``'t'`` (Taylor) or ``'p'`` (parabolic). The first two and last two
samples are returned as NaN (the stencil has no support at the edges), matching
MATLAB exactly.

Reference: LISA Pathfinder, Class. Quantum Grav. 26 (2009) 094013.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt


def _family(what: str) -> str:
    return str(what)[0].lower()


def deriv5(f: npt.ArrayLike, what: str) -> npt.NDArray[np.float64]:
    """First derivative via a 5-point stencil (``deriv5.m``).

    ``what='t'`` -> a = 1/12; ``what='p'`` -> a = -1/5; b = -1/2 - a. The
    coefficients are antisymmetric (a difference of mirrored samples).
    """
    fam = _family(what)
    if fam == "t":
        a = 1.0 / 12.0
    elif fam == "p":
        a = -1.0 / 5.0
    else:
        raise ValueError(f'deriv5: expecting "t" or "p", got "{what}"')
    b = -0.5 - a
    x = np.asarray(f, dtype=float).ravel()
    n = x.size
    der = np.full(n, np.nan, dtype=float)
    # MATLAB-parity: deriv5.m's interior `der(3:end-2)` is empty when N<5, so short
    # inputs come back all-NaN. Guard here to match (and avoid numpy's negative-index
    # slicing at n<4, which mis-slices `x[0:n-4]`).
    if n < 5:
        return der
    der[2 : n - 2] = a * (x[0 : n - 4] - x[4:n]) + b * (x[1 : n - 3] - x[3 : n - 1])
    return der


def deriv2nd5(f: npt.ArrayLike, what: str) -> npt.NDArray[np.float64]:
    """Second derivative via a 5-point stencil (``deriv2nd5.m``).

    ``what='t'`` -> a = -1/12; ``what='p'`` -> a = 2/7; b = 1 - 4a;
    c = -2(1 - 3a). The coefficients are symmetric (a sum of mirrored samples).
    """
    fam = _family(what)
    if fam == "t":
        a = -1.0 / 12.0
    elif fam == "p":
        a = 2.0 / 7.0
    else:
        raise ValueError(f'deriv2nd5: expecting "t" or "p", got "{what}"')
    b = 1.0 - 4.0 * a
    c = -2.0 * (1.0 - 3.0 * a)
    x = np.asarray(f, dtype=float).ravel()
    n = x.size
    der = np.full(n, np.nan, dtype=float)
    # MATLAB-parity: as in deriv5, the interior is empty for N<5 -> all-NaN.
    if n < 5:
        return der
    der[2 : n - 2] = (
        a * (x[0 : n - 4] + x[4:n])
        + b * (x[1 : n - 3] + x[3 : n - 1])
        + c * x[2 : n - 2]
    )
    return der
