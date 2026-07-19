"""E2: the pure ruler-geometry helper of ``GLAxesBox`` (``gui/plots/gl_axes.py``).

``GLAxesBox`` itself needs a live GL context (unavailable offscreen), but
:func:`ruler_endpoints` — the Axes-at-Origin ↔ box-edge switch E2 adds — is plain numpy
and is pinned here. Importing ``gl_axes`` succeeds offscreen (only GL *context* creation
fails), so this runs in the ordinary suite.
"""

from __future__ import annotations

import numpy as np
import pytest

from braveheart.gui.plots.gl_axes import ruler_endpoints

_LO = np.array([-1.0, -2.0, -3.0])
_HI = np.array([4.0, 5.0, 6.0])


@pytest.mark.parametrize("axis", [0, 1, 2])
def test_origin_ruler_runs_along_its_axis_through_zero(axis: int) -> None:
    line = ruler_endpoints(axis, _LO, _HI, (0.0, 0.0))
    # It spans lo->hi on `axis`...
    assert line[0, axis] == _LO[axis]
    assert line[1, axis] == _HI[axis]
    # ...and sits at 0 on the other two (crossing the origin).
    others = [i for i in range(3) if i != axis]
    assert np.all(line[:, others] == 0.0)


@pytest.mark.parametrize("axis", [0, 1, 2])
def test_edge_ruler_rides_the_given_corner_not_the_origin(axis: int) -> None:
    u, v = (i for i in range(3) if i != axis)
    cross = (float(_HI[u]), float(_LO[v]))  # a box corner, not (0,0)
    line = ruler_endpoints(axis, _LO, _HI, cross)
    assert line[0, axis] == _LO[axis]
    assert line[1, axis] == _HI[axis]
    assert np.all(line[:, u] == cross[0])
    assert np.all(line[:, v] == cross[1])
    # The edge ruler does not pass through the origin (its u,v are off-zero here).
    assert not np.all(line[0, [u, v]] == 0.0)
