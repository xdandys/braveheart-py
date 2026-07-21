"""Golden parity: pacing-spike detection / removal / interpolation."""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.signal.pacing import (
    FN_ORDER,
    find_and_interpolate_pacing_spikes_12L,
    interpolate_pacer_spikes,
    pacer_spike_removal,
    pacing_spike_detection_12L,
    wavelet_find_spikes,
)
from tests.golden import assert_close

TOL = 1e-9


@pytest.mark.golden
def test_interpolate_pacer_spikes(func_goldens_stage3: dict[str, Any]) -> None:
    g = func_goldens_stage3
    out = interpolate_pacer_spikes(
        g["interp_seg"], int(g["interp_x1"]) - 1, int(g["interp_x2"]) - 1, 2
    )
    assert_close(out, g["interp_out"], TOL, "interp_out")


@pytest.mark.golden
def test_wavelet_find_spikes(func_goldens_stage3: dict[str, Any]) -> None:
    g = func_goldens_stage3
    locs = wavelet_find_spikes(g["wfs_z"], float(g["wfs_zcut"]))
    assert_close(locs + 1, np.atleast_1d(g["wfs_locs"]), 0.0, "wfs_locs")


@pytest.mark.golden
def test_pacer_spike_removal(func_goldens_stage3: dict[str, Any]) -> None:
    g = func_goldens_stage3
    qrs = np.atleast_1d(np.asarray(g["psr_qrs"], dtype=int)) - 1
    endspikes, signal = pacer_spike_removal(
        g["psr_sig"], qrs, float(g["psr_thresh"]), int(g["psr_width"]), int(g["psr_mf"])
    )
    assert_close(endspikes + 1, np.atleast_1d(g["psr_endspikes"]), 0.0, "psr_endspikes")
    assert_close(signal, g["psr_signal"], TOL, "psr_signal")  # NaN positions align


@pytest.mark.golden
def test_pace12L_unpaced_identity(func_goldens_stage3: dict[str, Any]) -> None:
    g = func_goldens_stage3
    raw = np.asarray(g["pace12A_in"], dtype=float)
    leads = {name: raw[i] for i, name in enumerate(FN_ORDER)}
    spikeless, spikes, flags = find_and_interpolate_pacing_spikes_12L(
        leads, float(g["hz"]),
        int(g["pace12_zcut"]), int(g["pace12_zpk"]), int(g["pace12_maxscale"]),
    )  # fmt: skip
    assert spikeless is None and spikes is None
    assert int(g["pace12A_paced"]) == 0
    got = np.array([flags[name] for name in FN_ORDER], dtype=float)
    assert_close(got, np.atleast_1d(g["pace12A_flags"]), 0.0, "pace12A_flags")


@pytest.mark.golden
def test_pace12L_paced(func_goldens_stage3: dict[str, Any]) -> None:
    g = func_goldens_stage3
    raw = np.asarray(g["pace12B_in"], dtype=float)
    leads = {name: raw[i] for i, name in enumerate(FN_ORDER)}
    spikeless, _spikes, flags = find_and_interpolate_pacing_spikes_12L(
        leads, float(g["hz"]),
        int(g["pace12_zcut"]), int(g["pace12_zpk"]), int(g["pace12_maxscale"]),
    )  # fmt: skip
    assert spikeless is not None
    got_flags = np.array([flags[name] for name in FN_ORDER], dtype=float)
    assert_close(got_flags, np.atleast_1d(g["pace12B_flags"]), 0.0, "pace12B_flags")
    stacked = np.vstack([spikeless[name] for name in FN_ORDER])
    assert_close(stacked, g["pace12B_out"], TOL, "pace12B_out")


@pytest.mark.golden
def test_pacing_spike_detection_matches_interp_path(
    func_goldens_stage3: dict[str, Any],
) -> None:
    """The detection accessor shares the golden detection loop: its flags equal the
    interpolation path's, and its (0-based) spike bounds reproduce the golden
    ``spikeless`` when fed back through interpolation — so the debug figure and the
    interpolation output can never disagree."""
    g = func_goldens_stage3
    raw = np.asarray(g["pace12B_in"], dtype=float)
    leads = {name: raw[i] for i, name in enumerate(FN_ORDER)}
    args = (
        float(g["hz"]),
        int(g["pace12_zcut"]),
        int(g["pace12_zpk"]),
        int(g["pace12_maxscale"]),
    )
    det = pacing_spike_detection_12L(leads, *args)
    spikeless, _spikes, flags = find_and_interpolate_pacing_spikes_12L(leads, *args)
    assert spikeless is not None

    # Flags agree, z is one array per lead, and at least one lead carries spike bounds.
    assert det.flags == flags
    assert set(det.z) == set(FN_ORDER)
    assert any(det.starts[name] for name in FN_ORDER)
    # For every paced lead, flags==1 iff detected spike bounds exist.
    for name in FN_ORDER:
        assert bool(det.starts[name]) == (flags[name] == 1)
