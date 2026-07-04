"""Golden parity: Kors/Dower matrices + ecgtransform."""

from __future__ import annotations

from typing import Any

import pytest

from braveheart.math.transforms import dowermatrix, ecgtransform, korsmatrix
from tests.golden import assert_close

TOL = 1e-12


def _leads(g: dict[str, Any]) -> tuple[Any, ...]:
    return (
        g["leads_I"],
        g["leads_II"],
        g["leads_V1"],
        g["leads_V2"],
        g["leads_V3"],
        g["leads_V4"],
        g["leads_V5"],
        g["leads_V6"],
    )


@pytest.mark.golden
def test_kors_matrix(func_goldens_layer0: dict[str, Any]) -> None:
    assert_close(korsmatrix(), func_goldens_layer0["kors"], 0.0, "kors")


@pytest.mark.golden
def test_dower_matrix(func_goldens_layer0: dict[str, Any]) -> None:
    assert_close(dowermatrix(), func_goldens_layer0["dower"], 0.0, "dower")


@pytest.mark.golden
@pytest.mark.parametrize("which", ["kors", "dower"])
def test_ecgtransform(func_goldens_layer0: dict[str, Any], which: str) -> None:
    g = func_goldens_layer0
    x, y, z, vm = ecgtransform(*_leads(g), which.capitalize())
    assert_close(x, g[f"ecgtransform_{which}_X"], TOL, f"{which}_X")
    assert_close(y, g[f"ecgtransform_{which}_Y"], TOL, f"{which}_Y")
    assert_close(z, g[f"ecgtransform_{which}_Z"], TOL, f"{which}_Z")
    assert_close(vm, g[f"ecgtransform_{which}_VM"], TOL, f"{which}_VM")


def test_ecgtransform_rejects_unknown_matrix(
    func_goldens_layer0: dict[str, Any],
) -> None:
    with pytest.raises(ValueError, match="Unknown transform_matrix"):
        ecgtransform(*_leads(func_goldens_layer0), "Frank")
