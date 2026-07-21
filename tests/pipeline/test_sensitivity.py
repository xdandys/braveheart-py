"""Golden test for the fiducial sensitivity analysis (``geh_sensitivity.m``).

Reconstructs the median VCG + median beat from ``pipeline_example{1..4}.mat`` (the
exact arrays ``tests/metrics/test_geh.py`` validates to 1e-11), runs
:func:`build_sensitivity_table` at the same fixed ``step=5`` used by the MATLAB
capture (``tests/data/goldens/matlab/gen_goldens_sensitivity.m``), and diffs every
numeric cell of the ``full_data`` matrix against the golden CSVs. Blank cells
(MATLAB ``'.'`` spacer / NaN stat cells) are asserted to line up as blanks; the
label/note column (col 0) is cosmetic and not compared.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.core import VCG, Annoparams, Beats
from braveheart.pipeline.sensitivity import build_sensitivity_table
from tests.golden import GOLDENS_DIR

# CSV round-trips MATLAB's %.15g (~1e-10 abs at the 1e4-magnitude cells); the
# underlying VCG_Calc parity is ~1e-11 (see test_geh). This gate is comfortable.
ATOL = 1e-7
RTOL = 1e-10
STEP = 5  # must match gen_goldens_sensitivity.m


def _median_from_golden(g: dict[str, Any]) -> tuple[VCG, Beats]:
    """Rebuild the median VCG + single-beat fiducials (mirrors test_geh)."""
    hz = float(g["hz"])
    vcg = VCG(
        hz=hz,
        units="mV",
        X=np.asarray(g["median_X"], dtype=float),
        Y=np.asarray(g["median_Y"], dtype=float),
        Z=np.asarray(g["median_Z"], dtype=float),
        VM=np.asarray(g["median_VM"], dtype=float),
    )
    beat = Beats.from_fiducials(
        Q=[float(g["fid_Q"]) - 1.0],
        QRS=[float(g["fid_QRS"]) - 1.0],
        S=[float(g["fid_S"]) - 1.0],
        T=[float(g["fid_T"]) - 1.0],
        Tend=[float(g["fid_Tend"]) - 1.0],
    )
    return vcg, beat


def _load_golden_csv(example: int) -> list[list[str]]:
    path = GOLDENS_DIR / f"sensitivity_example{example}.csv"
    text = path.read_text(encoding="utf-8").rstrip("\n")
    return [line.split(",") for line in text.split("\n")]


@pytest.mark.golden
@pytest.mark.parametrize("example", [1, 2, 3, 4])
def test_sensitivity_pipeline(
    pipeline_goldens: dict[int, dict[str, Any]], example: int
) -> None:
    vcg, beat = _median_from_golden(pipeline_goldens[example])
    table = build_sensitivity_table(vcg, beat, Annoparams(), STEP)
    golden = _load_golden_csv(example)

    assert len(table) == len(golden), (
        f"ex{example}: row count {len(table)} vs {len(golden)}"
    )

    worst = 0.0
    for r, (mine, exp) in enumerate(zip(table, golden, strict=True)):
        assert len(mine) == len(exp), f"ex{example} row {r}: col count"
        if r == 0:
            # Header: the 85 metric labels must line up (guards column order).
            assert mine[1:] == exp[1:], f"ex{example}: header label mismatch"
            continue
        # Skip col 0 (note/label — cosmetic); compare the 85 value columns.
        for c in range(1, len(exp)):
            g = exp[c]
            m = mine[c]
            if g == ".":
                assert m == ".", (
                    f"ex{example} row {r} col {c}: expected blank, got {m!r}"
                )
                continue
            assert isinstance(m, float), (
                f"ex{example} row {r} col {c}: expected value, got {m!r}"
            )
            gv = float(g)
            if np.isnan(gv):
                assert np.isnan(m)
                continue
            d = abs(m - gv)
            assert d <= ATOL + RTOL * abs(gv), (
                f"ex{example} row {r} col {c}: |Δ|={d:.3e} (got {m!r}, want {gv!r})"
            )
            worst = max(worst, d)
    assert worst < ATOL, f"ex{example}: worst |Δ| = {worst:.3e}"
