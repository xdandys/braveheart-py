"""Golden parity + unit tests for :class:`~braveheart.core.VCG`.

Validated against ``func_goldens_stage5.mat`` (MATLAB ``VCG`` on example1):
the Kors transform + VM, R peaks, baseline shift (sgolay ``shift_onelead``), the
``pinv`` inverse transform, ``stretch_x``, ``medianbeat``, and the pacing-spike
removal + ``fillmissing`` path.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
import pytest

from braveheart.core import Annoparams, Beats
from braveheart.core.ecg12 import ECG12
from braveheart.core.vcg import VCG
from tests.golden import assert_close

EXACT = 0.0


@pytest.mark.golden
def test_transform_vm(g: dict[str, Any], vcg: VCG) -> None:
    assert_close(vcg.X, np.asarray(g["vcg_X"], dtype=float), 1e-12, "X")
    assert_close(vcg.Y, np.asarray(g["vcg_Y"], dtype=float), 1e-12, "Y")
    assert_close(vcg.Z, np.asarray(g["vcg_Z"], dtype=float), 1e-12, "Z")
    assert_close(vcg.VM, np.asarray(g["vcg_VM"], dtype=float), 1e-12, "VM")


@pytest.mark.golden
def test_peaks(g: dict[str, Any], vcg: VCG, aps: Annoparams) -> None:
    peaks = vcg.peaks(aps)
    assert_close(peaks + 1, np.asarray(g["peaks"], dtype=int), EXACT, "peaks")


@pytest.mark.golden
def test_baseline_shift(g: dict[str, Any], vcg: VCG, aps: Annoparams) -> None:
    shifted = vcg.baseline_shift(aps)
    assert_close(shifted.X, np.asarray(g["bshift_X"], dtype=float), 1e-9, "bshift_X")
    assert_close(shifted.Y, np.asarray(g["bshift_Y"], dtype=float), 1e-9, "bshift_Y")
    assert_close(shifted.Z, np.asarray(g["bshift_Z"], dtype=float), 1e-9, "bshift_Z")


@pytest.mark.golden
def test_ecg_inverse(g: dict[str, Any], vcg: VCG) -> None:
    e = vcg.ecg("Kors")
    expected = np.asarray(g["inv_leads"], dtype=float)  # rows I,II,V1..V6
    got = np.vstack([e.I, e.II, e.V1, e.V2, e.V3, e.V4, e.V5, e.V6])
    assert_close(got, expected, 1e-11, "inv_leads")


@pytest.mark.golden
def test_stretch_x(g: dict[str, Any], vcg: VCG) -> None:
    stretched = vcg.stretch_x(float(g["stretch_factor"]))
    assert_close(
        stretched.X, np.asarray(g["stretch_X"], dtype=float), 1e-9, "stretch_X"
    )


@pytest.mark.golden
def test_medianbeat(g: dict[str, Any], vcg: VCG, beats: Beats, aps: Annoparams) -> None:
    startb, endb, *_ = beats.medianloc(vcg, aps)
    med, sig = vcg.medianbeat(startb, endb)
    assert_close(med.X, np.asarray(g["med_X"], dtype=float), 1e-9, "med_X")
    assert_close(med.VM, np.asarray(g["med_VM"], dtype=float), 1e-9, "med_VM")
    assert_close(sig.X, np.asarray(g["mbeatsig_X"], dtype=float), 1e-9, "mbeatsig_X")


@pytest.mark.golden
def test_remove_pacer_spikes(g: dict[str, Any], vcg: VCG, aps: Annoparams) -> None:
    ap2 = replace(aps, pacer_spike_width=float(g["pac_width_ms"]))
    spikeless, marked = vcg.remove_pacer_spikes(vcg.peaks(aps), ap2)
    assert_close(spikeless.X, np.asarray(g["pac_X"], dtype=float), 1e-9, "pac_X")
    assert_close(spikeless.Y, np.asarray(g["pac_Y"], dtype=float), 1e-9, "pac_Y")
    assert_close(spikeless.Z, np.asarray(g["pac_Z"], dtype=float), 1e-9, "pac_Z")
    assert_close(spikeless.VM, np.asarray(g["pac_VM"], dtype=float), 1e-9, "pac_VM")
    assert spikeless.endspikes is not None
    assert_close(
        spikeless.endspikes + 1, np.asarray(g["pac_endspikes"], dtype=int),
        EXACT, "pac_endspikes",
    )  # fmt: skip
    assert not np.isnan(spikeless.X).any()  # fully gap-filled
    assert marked.endspikes is not None


def test_vm_recomputed(vcg: VCG) -> None:
    assert vcg.VM is not None
    np.testing.assert_allclose(vcg.VM, np.sqrt(vcg.X**2 + vcg.Y**2 + vcg.Z**2))


def test_stretch_y(vcg: VCG) -> None:
    scaled = vcg.stretch_y(2.0)
    np.testing.assert_allclose(scaled.X, vcg.X * 2.0)
    np.testing.assert_allclose(scaled.VM, vcg.VM * 2.0)


def test_crop(vcg: VCG) -> None:
    cropped = vcg.crop(100, 199)
    assert cropped.length() == 100
    np.testing.assert_array_equal(cropped.X, vcg.X[100:200])


def test_from_ecg_units(ecg: ECG12, aps: Annoparams) -> None:
    v = VCG.from_ecg(ecg, aps)
    assert v.hz == ecg.hz
    assert v.units == ecg.units
