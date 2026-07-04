"""Golden parity: heuristic annotator (``automf_annotate``/``annomf`` + primitives).

Validated against ``func_goldens_stage4.mat`` (example1 Kors VM, 500 Hz, default
``Tendstr='Energy'``). The port works in 0-based indices; the MATLAB goldens are
1-based, so the tests bridge with ``+1``. Fiducials and every wave-boundary
primitive reproduce the MATLAB indices exactly (``tol = 0``).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.annotate.heuristic import (
    automf_annotate,
    energyoff,
    wave_end2,
    wave_end_pk,
    wave_start2,
    wave_start_pk,
)
from braveheart.math.derivatives import deriv2nd5, deriv5
from tests.golden import assert_close

EXACT = 0.0


@pytest.fixture(scope="module")
def g(func_goldens_stage4: dict[str, Any]) -> dict[str, Any]:
    return func_goldens_stage4


@pytest.fixture(scope="module")
def result(g: dict[str, Any]) -> Any:
    vm = np.asarray(g["VM"], dtype=float)
    qrs0 = np.asarray(g["qrs"], dtype=int) - 1  # golden is 1-based
    return automf_annotate(
        vm,
        qrs0,
        int(g["anno_qrsamp"]),
        None,
        int(g["anno_rssamp"]),
        int(g["anno_ststart"]),
        np.asarray(g["anno_stendsamp"], dtype=int),
        "Energy",
        auto_mf=True,
        filter_width=int(g["anno_mf_width"]),
        automf_thresh=float(g["anno_thresh"]),
        freq=int(g["hz"]),
    )


@pytest.mark.golden
@pytest.mark.parametrize(
    "field,attr",
    [("anno_q", "q"), ("anno_qrs", "qrs"), ("anno_s", "s"), ("anno_t", "t")],
)
def test_fiducials_exact(g: dict[str, Any], result: Any, field: str, attr: str) -> None:
    got = getattr(result, attr) + 1  # 0-based -> 1-based
    assert_close(got, np.atleast_1d(g[field]), EXACT, field)


@pytest.mark.golden
def test_tend_exact(g: dict[str, Any], result: Any) -> None:
    assert_close(result.tend + 1, np.atleast_1d(g["anno_tend"]), EXACT, "anno_tend")


# --- per-primitive unit goldens on the representative interior beat ---


@pytest.fixture(scope="module")
def derivs(g: dict[str, Any]) -> tuple[Any, Any, Any]:
    vm = np.asarray(g["VM"], dtype=float)
    return vm, deriv5(vm, "t"), deriv2nd5(vm, "t")


@pytest.mark.golden
def test_wave_start2(g: dict[str, Any], derivs: tuple[Any, Any, Any]) -> None:
    _, fsprime, _ = derivs
    on = wave_start2(
        fsprime, int(g["ws2_pk"]) - 1, int(g["ws2_startw"]) - 1, int(g["ws2_endw"]) - 1
    )
    assert on is not None and on + 1 == int(g["ws2_out"])


@pytest.mark.golden
def test_wave_start_pk(g: dict[str, Any], derivs: tuple[Any, Any, Any]) -> None:
    vm, _, fspp = derivs
    on = wave_start_pk(vm, fspp, int(g["wspk_startw"]) - 1, int(g["wspk_pk"]) - 1)
    assert on is not None and on + 1 == int(g["wspk_out"])


@pytest.mark.golden
def test_wave_end2(g: dict[str, Any], derivs: tuple[Any, Any, Any]) -> None:
    _, fsprime, _ = derivs
    off = wave_end2(
        fsprime, int(g["we2_pk"]) - 1, int(g["we2_startw"]) - 1, int(g["we2_endw"]) - 1
    )
    assert off is not None and off + 1 == int(g["we2_out"])


@pytest.mark.golden
def test_wave_end_pk(g: dict[str, Any], derivs: tuple[Any, Any, Any]) -> None:
    vm, _, _ = derivs
    off = wave_end_pk(vm, int(g["wepk_pk"]) - 1, int(g["wepk_endw"]) - 1)
    assert off is not None and off + 1 == int(g["wepk_out"])


@pytest.mark.golden
def test_energyoff(g: dict[str, Any], derivs: tuple[Any, Any, Any]) -> None:
    vm, fsprime, _ = derivs
    off = energyoff(
        vm,
        fsprime,
        int(g["eoff_T"]) - 1,
        int(g["eoff_endw"]) - 1,
        int(g["eoff_R"]) - 1,
        float(g["eoff_RR"]),
    )
    assert off is not None and off + 1 == int(g["eoff_out"])
