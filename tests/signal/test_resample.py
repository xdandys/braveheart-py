"""Golden parity: polyphase resample (500/250 and 500/997)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.signal.resample import resample
from tests.golden import assert_close

TOL = 1e-10


@pytest.mark.golden
@pytest.mark.parametrize(
    ("q", "key"), [(250, "resample_250to500"), (997, "resample_997to500")]
)
def test_resample(func_goldens: dict[str, Any], q: int, key: str) -> None:
    got = resample(func_goldens["resample_in"], 500, q)
    expected = np.asarray(func_goldens[key], dtype=float)
    assert got.shape == expected.shape
    assert_close(got, expected, TOL, key)
