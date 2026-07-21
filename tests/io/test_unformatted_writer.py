"""Round-trip tests for the unformatted text writer (H5, Convert/Split).

``write_unformatted`` is the inverse of ``load_unformatted``; loading back what it
writes must return an identical ECG (``hz`` + all twelve leads). The written file
must also carry the sampling frequency in the first row of every column, exactly as
MATLAB ``ECG12.write(file, 'unformatted')`` (``ECG12.m:273-279``) does.
"""

from __future__ import annotations

import numpy as np

from braveheart.core.ecg12 import LEAD_ORDER
from braveheart.io import load_musexml, load_unformatted, write_unformatted
from tests.golden import MUSE_DIR

_FILE = MUSE_DIR / "example1.xml"


def test_write_then_load_roundtrip(tmp_path) -> None:  # noqa: ANN001
    ecg = load_musexml(_FILE)
    out = write_unformatted(ecg, tmp_path / "out.txt")
    assert out.exists()

    back = load_unformatted(out)
    assert back.hz == ecg.hz
    for name in LEAD_ORDER:
        # %.15g (MATLAB's format) keeps 15 sig figs, so the round-trip is exact to
        # within ~1 ULB (~2e-16) — the documented MATLAB-parity tolerance.
        np.testing.assert_allclose(
            np.asarray(getattr(back, name)).ravel(),
            np.asarray(getattr(ecg, name)).ravel(),
            rtol=1e-14,
            atol=1e-12,
            err_msg=f"lead {name} did not round-trip",
        )


def test_header_row_is_frequency(tmp_path) -> None:  # noqa: ANN001
    ecg = load_musexml(_FILE)
    out = write_unformatted(ecg, tmp_path / "out.txt")
    first = out.read_text().splitlines()[0].split()
    assert len(first) == len(LEAD_ORDER)
    assert all(float(v) == float(ecg.hz) for v in first)


def test_returns_path(tmp_path) -> None:  # noqa: ANN001
    ecg = load_musexml(_FILE)
    target = tmp_path / "sub" / "ecg.txt"
    target.parent.mkdir()
    assert write_unformatted(ecg, target) == target
