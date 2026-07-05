"""Round-trip + behavior tests for the EDF loader (Stage 7b).

EDF stores signals as 16-bit integers, so the round-trip is lossy — leads are
compared within the digital quantization step, not at ``max|Δ| = 0``. Fixtures are
written with :class:`pyedflib.EdfWriter` from the golden lead set; dedicated tests
cover the label normalization and the trailing flat-artifact trimmer.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pyedflib
import pytest

from braveheart.core.ecg12 import LEAD_ORDER
from braveheart.io import load_edf
from tests.golden import assert_close

_HZ = 500
_ALL_LABELS = list(LEAD_ORDER)  # I, II, III, avR, avF, avL, V1..V6


def _write_edf(
    path: Any,
    labels: list[str],
    signals: list[np.ndarray],
    dimension: str = "mV",
    hz: int = _HZ,
) -> float:
    """Write an EDF; return the per-lead physical quantization step (resolution)."""
    gmin = float(min(s.min() for s in signals)) - 1.0
    gmax = float(max(s.max() for s in signals)) + 1.0
    headers = [
        {
            "label": lab,
            "dimension": dimension,
            "sample_frequency": hz,
            "physical_min": gmin,
            "physical_max": gmax,
            "digital_min": -32768,
            "digital_max": 32767,
            "transducer": "",
            "prefilter": "",
        }
        for lab in labels
    ]
    writer = pyedflib.EdfWriter(str(path), len(labels), pyedflib.FILETYPE_EDFPLUS)
    try:
        writer.setSignalHeaders(headers)
        writer.writeSamples([np.asarray(s, dtype=float) for s in signals])
    finally:
        writer.close()
    return (gmax - gmin) / 65535.0


@pytest.mark.golden
def test_edf_roundtrip(func_goldens_stage3: dict[str, Any], tmp_path: Any) -> None:
    raw = np.asarray(func_goldens_stage3["raw_leads"], dtype=float)  # 12 × 5000
    path = tmp_path / "ecg.edf"
    res = _write_edf(path, _ALL_LABELS, [raw[i] for i in range(12)])

    ecg = load_edf(path)
    assert ecg.hz == 500
    assert ecg.units == "mV"
    assert ecg.length() == 5000
    for i, name in enumerate(LEAD_ORDER):
        assert_close(getattr(ecg, name), raw[i], 1.5 * res, f"lead {name}")


def test_edf_label_normalization(tmp_path: Any) -> None:
    """Descriptive labels (>3 chars) map to canonical lead names via substring match."""
    n = _HZ
    sig = 1.0 + 0.5 * np.sin(np.linspace(0, 8 * np.pi, n))
    labels = ["ECG I", "ECG II", "ECG III", "ECG aVR", "ECG aVF", "ECG aVL"] + [
        f"ECG V{k}" for k in range(1, 7)
    ]
    signals = [sig * (j + 1) for j in range(12)]
    path = tmp_path / "labeled.edf"
    _write_edf(path, labels, signals)

    ecg = load_edf(path)
    assert ecg.length() == n
    # I read from 'ECG I' == signals[0]; loose tol for EDF quantization.
    assert_close(ecg.I, signals[0], 1e-2, "lead I")


def test_edf_trims_trailing_artifact(tmp_path: Any) -> None:
    n_good, n_flat = 450, 50  # total 500 = one 1-second record at 500 Hz
    base = 1.0 + 0.5 * np.sin(np.linspace(0, 6 * np.pi, n_good))
    tail = np.zeros(n_flat)  # constant, distinct from base (>= 0.5)
    signals = [np.concatenate([base, tail]) for _ in range(8)]
    labels = ["I", "II", "V1", "V2", "V3", "V4", "V5", "V6"]
    path = tmp_path / "artifact.edf"
    _write_edf(path, labels, signals)

    ecg = load_edf(path)
    # 50 flat samples => artifact_length 49 => 98 ms in [50, 1000] => trimmed.
    assert ecg.length() == n_good


def test_edf_too_few_leads_raises(tmp_path: Any) -> None:
    sig = np.sin(np.linspace(0, 6 * np.pi, _HZ))
    path = tmp_path / "few.edf"
    _write_edf(path, ["I", "II", "III"], [sig, sig * 2, sig * 3])
    with pytest.raises(ValueError, match="not enough leads"):
        load_edf(path)
