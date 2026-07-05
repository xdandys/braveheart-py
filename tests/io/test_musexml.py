"""Golden tests for the GE MUSE XML loader (Stage 7a).

The linchpin parity check: decode ``example1.xml`` in pure Python and diff the 12
reconstructed leads against the MATLAB-decoded ``func_goldens_stage3.mat::raw_leads``
(12×5000, mV). Target ``max|Δ| = 0`` — the decode is integer-exact. Also confirms all
four ``Example ECGs/`` load into a sane :class:`ECG12`, unlocking the Stage-8/11
full-pipeline runs from real files.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.core import ECG12
from braveheart.core.ecg12 import LEAD_ORDER
from braveheart.io import load_musexml
from tests.golden import REPO_ROOT, assert_close

EXAMPLE_DIR = REPO_ROOT / "original" / "Example ECGs"
EXAMPLES = [EXAMPLE_DIR / f"example{i}.xml" for i in (1, 2, 3, 4)]


@pytest.mark.golden
def test_example1_raw_leads_exact(func_goldens_stage3: dict[str, Any]) -> None:
    """example1.xml decodes bit-exactly to the MATLAB raw_leads (12×5000)."""
    raw = np.asarray(func_goldens_stage3["raw_leads"], dtype=float)  # 12 × 5000
    ecg = ECG12.from_file(EXAMPLES[0])  # autodetect .xml -> muse_xml

    assert ecg.units == "mV"
    assert ecg.hz == 500
    for i, name in enumerate(LEAD_ORDER):
        assert_close(getattr(ecg, name), raw[i], 0.0, f"lead {name}")


def test_all_examples_load_sane() -> None:
    """All four example XMLs load into a well-formed 12-lead ECG."""
    for path in EXAMPLES:
        ecg = ECG12.from_file(path)
        assert ecg.units == "mV"
        assert ecg.hz == 500
        assert ecg.length() == 5000
        for name in LEAD_ORDER:
            lead = getattr(ecg, name)
            assert lead.shape == (5000,)
            assert lead.size > 0
            assert np.isfinite(lead).all()


def test_median_waveform_selectable() -> None:
    """The 'median' waveform is a distinct, shorter strip than 'rhythm'."""
    rhythm = load_musexml(EXAMPLES[0], "rhythm")
    median = load_musexml(EXAMPLES[0], "median")
    assert rhythm.length() == 5000
    assert median.length() == 600  # 1.2 s median beat at 500 Hz
    assert median.units == "mV"


def test_bad_waveform_flag_raises() -> None:
    with pytest.raises(ValueError, match="rhythm"):
        load_musexml(EXAMPLES[0], "bogus")
