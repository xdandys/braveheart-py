"""Shared pytest fixtures for the golden regression suite.

The reusable helpers (`load_golden`, `assert_close`, `GOLDENS_DIR`) live in
`tests/golden.py` so they can be imported directly; the fixtures below wrap them
for convenience.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.golden import GOLDENS_DIR, load_golden


@pytest.fixture(scope="session")
def goldens_dir() -> Path:
    return GOLDENS_DIR


@pytest.fixture(scope="session")
def func_goldens() -> dict[str, Any]:
    return load_golden("func_goldens.mat")


@pytest.fixture(scope="session")
def func_goldens_extra() -> dict[str, Any]:
    return load_golden("func_goldens_extra.mat")


@pytest.fixture(scope="session")
def func_goldens_layer0() -> dict[str, Any]:
    return load_golden("func_goldens_layer0.mat")


@pytest.fixture(scope="session")
def func_goldens_stage3() -> dict[str, Any]:
    return load_golden("func_goldens_stage3.mat")


@pytest.fixture(scope="session")
def func_goldens_stage4() -> dict[str, Any]:
    return load_golden("func_goldens_stage4.mat")


@pytest.fixture(scope="session")
def func_goldens_stage4c() -> dict[str, Any]:
    return load_golden("func_goldens_stage4c.mat")


@pytest.fixture(scope="session")
def func_goldens_stage5() -> dict[str, Any]:
    return load_golden("func_goldens_stage5.mat")


@pytest.fixture(scope="session")
def func_goldens_stage6b() -> dict[str, Any]:
    return load_golden("func_goldens_stage6b.mat")


@pytest.fixture(scope="session")
def func_goldens_stage6c() -> dict[str, Any]:
    return load_golden("func_goldens_stage6c.mat")


@pytest.fixture(scope="session")
def func_goldens_stage6d() -> dict[str, Any]:
    return load_golden("func_goldens_stage6d.mat")


@pytest.fixture(scope="session")
def func_goldens_stage10a() -> dict[str, Any]:
    return load_golden("func_goldens_stage10a.mat")


@pytest.fixture(scope="session")
def func_goldens_stage10b() -> dict[str, Any]:
    return load_golden("func_goldens_stage10b.mat")


@pytest.fixture(scope="session")
def func_goldens_stage8() -> dict[str, Any]:
    return load_golden("func_goldens_stage8.mat")


@pytest.fixture(scope="session")
def func_goldens_stage11() -> dict[str, Any]:
    return load_golden("func_goldens_stage11.mat")


@pytest.fixture(scope="session")
def func_goldens_stage11_abnormal() -> dict[str, Any]:
    return load_golden("func_goldens_stage11_abnormal.mat")


@pytest.fixture(scope="session")
def nn_v2_golden() -> dict[str, Any]:
    return load_golden("nn_v2_example1.mat")


@pytest.fixture(scope="session")
def pipeline_goldens() -> dict[int, dict[str, Any]]:
    return {i: load_golden(f"pipeline_example{i}.mat") for i in range(1, 5)}
