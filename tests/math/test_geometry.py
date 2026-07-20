"""Golden parity: geometry leaf functions."""

from __future__ import annotations

from typing import Any

import pytest

from braveheart.math.geometry import (
    azel2xyz,
    center_of_mass,
    dihedral,
    ecg_axis,
    loop_rotation_dir,
    spatial_angle,
    vector,
    xyz2azel,
)
from tests.golden import assert_close

TOL = 1e-9


@pytest.mark.golden
def test_azel2xyz(func_goldens_layer0: dict[str, Any]) -> None:
    g = func_goldens_layer0
    got = azel2xyz(float(g["azel_r"]), float(g["azel_az"]), float(g["azel_el"]))
    assert_close(got, g["azel2xyz"], TOL, "azel2xyz")


@pytest.mark.golden
def test_xyz2azel(func_goldens_layer0: dict[str, Any]) -> None:
    g = func_goldens_layer0
    x, y, z = (float(v) for v in g["xyz2azel_pt"])
    assert_close(xyz2azel(x, y, z), g["xyz2azel"], TOL, "xyz2azel")


@pytest.mark.golden
def test_xyz2azel_roundtrip(func_goldens_layer0: dict[str, Any]) -> None:
    g = func_goldens_layer0
    x, y, z = (float(v) for v in g["azel2xyz"])
    assert_close(xyz2azel(x, y, z), g["xyz2azel_roundtrip"], TOL, "xyz2azel_rt")


@pytest.mark.golden
def test_vector(func_goldens_layer0: dict[str, Any]) -> None:
    g = func_goldens_layer0
    x, y, z = (float(v) for v in g["xyz2azel_pt"])
    assert_close(vector(x, y, z), g["vector"], TOL, "vector")


@pytest.mark.golden
def test_dihedral(func_goldens_layer0: dict[str, Any]) -> None:
    g = func_goldens_layer0
    assert_close(
        dihedral(g["dihedral_n1"], g["dihedral_n2"]), g["dihedral"], TOL, "dihedral"
    )


@pytest.mark.golden
def test_spatial_angle(func_goldens_layer0: dict[str, Any]) -> None:
    g = func_goldens_layer0
    got = spatial_angle(g["spatial_angle_v1"], g["spatial_angle_v2"])
    assert_close(got, g["spatial_angle"], TOL, "spatial_angle")


@pytest.mark.golden
def test_center_of_mass(func_goldens_layer0: dict[str, Any]) -> None:
    g = func_goldens_layer0
    assert center_of_mass(g["VM"]) == int(g["center_of_mass"])


@pytest.mark.golden
def test_ecg_axis(func_goldens_layer0: dict[str, Any]) -> None:
    g = func_goldens_layer0
    r1, s1, rf, sf = (float(v) for v in g["ecg_axis_args"])
    assert_close(ecg_axis(r1, s1, rf, sf), g["ecg_axis"], TOL, "ecg_axis")


@pytest.mark.golden
def test_loop_rotation_dir(func_goldens_layer0: dict[str, Any]) -> None:
    g = func_goldens_layer0
    direction, signed_area = loop_rotation_dir(
        g["X"],
        g["Y"],
        g["Z"],
        g["lrd_normal"],
        g["lrd_horizontal"],
        g["lrd_vertical"],
        float(g["lrd_threshold"]),
    )
    assert direction == str(g["loop_rotation_dir_direction"])
    assert_close(signed_area, g["loop_rotation_dir_signed_area"], TOL, "signed_area")
