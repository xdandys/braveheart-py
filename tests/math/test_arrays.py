"""mirror / middlethird array helpers (property + parity)."""

from __future__ import annotations

import numpy as np
import pytest

from braveheart.math.arrays import middlethird, mirror
from tests.golden import assert_close


def test_mirror_triples_length() -> None:
    a = np.array([1.0, 2.0, 3.0])
    m = mirror(a)
    assert_close(m, [3.0, 2.0, 1.0, 1.0, 2.0, 3.0, 3.0, 2.0, 1.0], 0.0, "mirror")


def test_middlethird_inverts_mirror() -> None:
    a = np.arange(1.0, 8.0)
    assert_close(middlethird(mirror(a)), a, 0.0, "middlethird(mirror)")


def test_middlethird_rejects_non_multiple_of_three() -> None:
    with pytest.raises(ValueError, match="wrong size"):
        middlethird([1.0, 2.0, 3.0, 4.0])
