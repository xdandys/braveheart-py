"""Shared fixtures for the Stage-5 core-class golden tests.

Builds the ``ECG12`` → ``VCG`` → ``Beats`` spine once from the ``func_goldens_stage5``
raw leads (example1), so each test module compares a class-method output against
its MATLAB golden. Indices are 0-based in the port and 1-based in the goldens; the
tests bridge with ``+1``.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.core import ECG12, VCG, Annoparams, Beats

LEAD_ORDER = (
    "I", "II", "III", "avR", "avF", "avL",
    "V1", "V2", "V3", "V4", "V5", "V6",
)  # fmt: skip


@pytest.fixture(scope="session")
def g(func_goldens_stage5: dict[str, Any]) -> dict[str, Any]:
    return func_goldens_stage5


@pytest.fixture(scope="session")
def aps() -> Annoparams:
    return Annoparams()


@pytest.fixture(scope="session")
def ecg(g: dict[str, Any]) -> ECG12:
    raw = np.asarray(g["raw_leads"], dtype=float)
    leads = {name: raw[i] for i, name in enumerate(LEAD_ORDER)}
    return ECG12.from_all(int(g["hz"]), str(g["units"]), **leads)


@pytest.fixture(scope="session")
def vcg(ecg: ECG12, aps: Annoparams) -> VCG:
    return VCG.from_ecg(ecg, aps)


@pytest.fixture(scope="session")
def beats(vcg: VCG, aps: Annoparams) -> Beats:
    return Beats.annotate(vcg, vcg.peaks(aps), aps)
