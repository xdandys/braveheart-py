"""Golden parity: noise/quality helpers (snr, MAD, mod_z, noise_test, ...)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.signal.noise import (
    findhighpass_lvl,
    mean_abs_dev,
    median_abs_dev,
    missing_leads,
    mod_z_score,
    noise_test,
    snr,
)
from tests.golden import assert_close

TOL = 1e-9

# ECG12 constructor order for the raw_leads matrix.
_ORDER = (
    "I", "II", "III", "avR", "avF", "avL",
    "V1", "V2", "V3", "V4", "V5", "V6",
)  # fmt: skip


def _leads(g: dict[str, Any]) -> dict[str, np.ndarray]:
    raw = np.asarray(g["raw_leads"], dtype=float)
    return {name: raw[i] for i, name in enumerate(_ORDER)}


@pytest.mark.golden
def test_snr(func_goldens_stage3: dict[str, Any]) -> None:
    g = func_goldens_stage3
    assert_close(snr(g["snr_sig"], g["snr_noise"]), float(g["snr_val"]), TOL, "snr")


@pytest.mark.golden
def test_mod_z_score(func_goldens_stage3: dict[str, Any]) -> None:
    g = func_goldens_stage3
    assert_close(mod_z_score(g["modz_in"]), g["modz_out"], TOL, "modz_out")


@pytest.mark.golden
def test_mod_z_score_mad_zero(func_goldens_stage3: dict[str, Any]) -> None:
    g = func_goldens_stage3
    assert_close(
        mod_z_score(g["modz_madzero_in"]), g["modz_madzero_out"], TOL, "modz_madzero"
    )


@pytest.mark.golden
def test_abs_dev(func_goldens_stage3: dict[str, Any]) -> None:
    g = func_goldens_stage3
    assert_close(median_abs_dev(g["mad_in"]), float(g["mad_out"]), TOL, "mad")
    assert_close(mean_abs_dev(g["mad_in"]), float(g["meanad_out"]), TOL, "meanad")


@pytest.mark.golden
@pytest.mark.parametrize(
    "cut,fs,key",
    [(40, 500, "fhpl_500_40"), (40, 1000, "fhpl_1000_40"), (2, 500, "fhpl_500_2")],
)
def test_findhighpass_lvl(
    func_goldens_stage3: dict[str, Any], cut: float, fs: float, key: str
) -> None:
    assert findhighpass_lvl(cut, fs) == int(func_goldens_stage3[key])


@pytest.mark.golden
def test_missing_leads(func_goldens_stage3: dict[str, Any]) -> None:
    g = func_goldens_stage3
    leads = _leads(g)
    flag, which = missing_leads(leads)
    assert flag == int(g["missing_none_flag"])
    assert which.size == 0
    # zero V3 -> 0-based position 8 in fieldnames order (MATLAB 1-based 9)
    leads_z = dict(leads)
    leads_z["V3"] = np.zeros_like(leads["V3"])
    flag1, which1 = missing_leads(leads_z)
    assert flag1 == int(g["missing_one_flag"])
    assert_close(which1 + 1, np.atleast_1d(g["missing_one_which"]), 0.0, "missing_one")


@pytest.mark.golden
def test_noise_test(func_goldens_stage3: dict[str, Any]) -> None:
    g = func_goldens_stage3
    out = noise_test(
        _leads(g),
        float(g["hz"]),
        float(g["noise_hf_thresh"]),
        float(g["noise_lf_thresh"]),
    )
    assert_close(out["sig_noise_ratio"], g["noise_snr"], 1e-8, "noise_snr")
    assert_close(out["lf_noise_var"], g["noise_lf_var"], TOL, "noise_lf_var")
    assert_close(out["hf_noise_matrix"], g["noise_hf_matrix"], 0.0, "hf_matrix")
    assert_close(out["lf_noise_matrix"], g["noise_lf_matrix"], 0.0, "lf_matrix")
    assert out["hf_noise_flag"] == float(g["noise_hf_flag"])
    assert out["lf_noise_flag"] == float(g["noise_lf_flag"])
    assert_close(out["hf_noise_min"], float(g["noise_hf_min"]), 1e-8, "hf_min")
    assert_close(out["lf_noise_max"], float(g["noise_lf_max"]), TOL, "lf_max")
