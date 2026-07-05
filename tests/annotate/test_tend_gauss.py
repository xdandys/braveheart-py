"""Golden parity: Tangent/Baseline Tend path (``findTGauss``→``findT``→``waveEnd``).

Validated against ``func_goldens_stage10a.mat`` (example1 Kors VM, 500 Hz), the
Stage-10a capture of ``autoMFannotate`` under ``Tendstr='Tangent'`` and
``='Baseline'`` plus the ``findT``/``waveEnd``/``findTGauss`` primitives on one
representative interior beat. The port works in 0-based indices; the goldens are
1-based, bridged with ``+1``.

Parity: the Tend depends on a nonlinear Gaussian fit — MATLAB ``fminsearch`` vs the
port's :func:`scipy.optimize.fmin` (Nelder-Mead). These are *not* guaranteed
bit-identical, so the optimizer-dependent T-end is tolerated within ``TOL`` samples;
achieved residual on this golden is **0 (exact)**. Q/QRS/S/T are path-independent or
deterministic (findpeaks) and are asserted exact.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.annotate.heuristic import (
    automf_annotate,
    find_t,
    find_t_gauss,
    wave_end,
)
from braveheart.math.derivatives import deriv2nd5, deriv5
from tests.golden import assert_close

EXACT = 0.0
TOL = 1.0  # samples: optimizer (fmin vs fminsearch) headroom; achieved 0 here


@pytest.fixture(scope="module")
def g(func_goldens_stage10a: dict[str, Any]) -> dict[str, Any]:
    return func_goldens_stage10a


def _annotate(g: dict[str, Any], method: str) -> Any:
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
        method,
        auto_mf=True,
        filter_width=int(g["anno_mf_width"]),
        automf_thresh=float(g["anno_thresh"]),
        freq=int(g["hz"]),
    )


@pytest.fixture(scope="module")
def tangent(g: dict[str, Any]) -> Any:
    return _annotate(g, "Tangent")


@pytest.fixture(scope="module")
def baseline(g: dict[str, Any]) -> Any:
    return _annotate(g, "Baseline")


# --- end-to-end autoMFannotate under each Tend method (primary gate) ---


@pytest.mark.golden
@pytest.mark.parametrize("attr", ["q", "qrs", "s", "t"])
def test_tangent_fiducials_exact(g: dict[str, Any], tangent: Any, attr: str) -> None:
    # Q/QRS/S are path-independent; T (peak) is deterministic findpeaks -> exact.
    got = getattr(tangent, attr) + 1  # 0-based -> 1-based
    assert_close(got, np.atleast_1d(g[f"tan_{attr}"]), EXACT, f"tan_{attr}")


@pytest.mark.golden
def test_tangent_tend(g: dict[str, Any], tangent: Any) -> None:
    assert_close(tangent.tend + 1, np.atleast_1d(g["tan_tend"]), TOL, "tan_tend")


@pytest.mark.golden
@pytest.mark.parametrize("attr", ["q", "qrs", "s", "t"])
def test_baseline_fiducials_exact(g: dict[str, Any], baseline: Any, attr: str) -> None:
    got = getattr(baseline, attr) + 1
    assert_close(got, np.atleast_1d(g[f"bl_{attr}"]), EXACT, f"bl_{attr}")


@pytest.mark.golden
def test_baseline_tend(g: dict[str, Any], baseline: Any) -> None:
    assert_close(baseline.tend + 1, np.atleast_1d(g["bl_tend"]), TOL, "bl_tend")


# --- per-primitive unit goldens on the representative interior beat ---


@pytest.fixture(scope="module")
def derivs(g: dict[str, Any]) -> tuple[Any, Any, Any]:
    vm = np.asarray(g["VM"], dtype=float)
    return vm, deriv5(vm, "t"), deriv2nd5(vm, "t")


@pytest.mark.golden
def test_find_t(g: dict[str, Any], derivs: tuple[Any, Any, Any]) -> None:
    vm, fsprime, fspp = derivs
    base = np.zeros(vm.size)
    ts = int(g["beat_Tstartw"]) - 1
    te = int(g["beat_Tendw"]) - 1
    t, off = find_t(vm, fsprime, fspp, base, ts, te)
    assert t is not None and t + 1 == int(g["ft_T"])  # deterministic (findpeaks)
    assert off is not None and off + 1 == int(g["ft_off"])


@pytest.mark.golden
def test_wave_end(g: dict[str, Any], derivs: tuple[Any, Any, Any]) -> None:
    _, fsprime, _ = derivs
    off = wave_end(fsprime, int(g["we_pk"]) - 1, int(g["we_endw"]) - 1)
    assert off is not None and off + 1 == int(g["we_out"])  # deterministic


@pytest.mark.golden
@pytest.mark.parametrize(
    "method,tfield,offield",
    [("Tangent", "ftg_tan_T", "ftg_tan_off"), ("Baseline", "ftg_bl_T", "ftg_bl_off")],
)
def test_find_t_gauss(
    g: dict[str, Any],
    derivs: tuple[Any, Any, Any],
    method: str,
    tfield: str,
    offield: str,
) -> None:
    vm, fsprime, fspp = derivs
    base = np.zeros(vm.size)
    ts = int(g["beat_Tstartw"]) - 1
    te = int(g["beat_Tendw"]) - 1
    t, off = find_t_gauss(vm, fsprime, fspp, base, ts, te, method)
    assert t is not None and t + 1 == int(g[tfield])  # T-peak deterministic
    assert off is not None
    assert abs((off + 1) - int(g[offield])) <= TOL  # optimizer-dependent T-end


@pytest.mark.golden
def test_baseline_tend_ge_tangent(tangent: Any, baseline: Any) -> None:
    # Baseline walks forward from the tangent crossing, so its Tend is never earlier.
    assert np.all(baseline.tend >= tangent.tend)
