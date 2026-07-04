"""Golden parity: analytic Morse-wavelet CWT (coefficients + frequency grid)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.signal.cwt import cwt_morse
from tests.golden import assert_close

TOL = 1e-10


@pytest.mark.golden
def test_cwt_morse_with_matlab_freqs(func_goldens: dict[str, Any]) -> None:
    # Passing the MATLAB freqs vector gives bit-exact coefficient parity.
    coefs, freqs = cwt_morse(
        func_goldens["cwt_in"], 500.0, freqs=func_goldens["cwt_freqs"]
    )
    gold = np.asarray(func_goldens["cwt_coefs_real"], dtype=float) + 1j * np.asarray(
        func_goldens["cwt_coefs_imag"], dtype=float
    )
    assert_close(freqs, func_goldens["cwt_freqs"], TOL, "cwt_freqs")
    assert_close(coefs.real, gold.real, TOL, "cwt_coefs_real")
    assert_close(coefs.imag, gold.imag, TOL, "cwt_coefs_imag")


@pytest.mark.golden
def test_cwt_default_freqs_grid(func_goldens: dict[str, Any]) -> None:
    # Self-contained freq derivation reproduces the MATLAB grid to ~1e-13.
    _, freqs = cwt_morse(func_goldens["cwt_in"], 500.0)
    assert_close(freqs, func_goldens["cwt_freqs"], 1e-10, "cwt_freqs_auto")
