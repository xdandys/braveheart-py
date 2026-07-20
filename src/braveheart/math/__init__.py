"""Leaf math utilities: geometry, vectors, transforms, derivatives (Stage 2).

Layer-0 numerical bedrock — MATLAB-compat primitives (derivatives, spline,
quantile, SVD, Savitzky-Golay, rounding) and the pure leaf math (geometry,
vectors/integration, ECG->VCG transforms, curve length, correlation, median
beat). All units are golden-tested against the MATLAB original.
"""

from __future__ import annotations

from braveheart.math.arrays import middlethird, mirror
from braveheart.math.curves import curve_length, medianbeat, norm_corr, resamp_loc
from braveheart.math.derivatives import deriv2nd5, deriv5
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
from braveheart.math.interpolate import interp1_spline, stretch_x_query
from braveheart.math.quantile import (
    matlab_median_omitnan,
    matlab_prctile,
    matlab_quantile,
)
from braveheart.math.rounding import matlab_round
from braveheart.math.sgolay import matlab_polyfit, matlab_sgolay, sgolay_deriv1
from braveheart.math.svd import canonicalize_signs, svd_canon
from braveheart.math.transforms import dowermatrix, ecgtransform, korsmatrix
from braveheart.math.vectors import (
    Extreme,
    ShiftXYZ,
    max_vector,
    mean_vector,
    mean_vector_leadmorph,
    min_max_locs,
    saiqrst,
    shift_xyz,
    vm_integral,
)

__all__ = [
    "Extreme",
    "ShiftXYZ",
    "azel2xyz",
    "canonicalize_signs",
    "center_of_mass",
    "curve_length",
    "deriv2nd5",
    "deriv5",
    "dihedral",
    "dowermatrix",
    "ecg_axis",
    "ecgtransform",
    "interp1_spline",
    "korsmatrix",
    "loop_rotation_dir",
    "matlab_median_omitnan",
    "matlab_polyfit",
    "matlab_prctile",
    "matlab_quantile",
    "matlab_round",
    "matlab_sgolay",
    "max_vector",
    "mean_vector",
    "mean_vector_leadmorph",
    "medianbeat",
    "middlethird",
    "min_max_locs",
    "mirror",
    "norm_corr",
    "resamp_loc",
    "saiqrst",
    "sgolay_deriv1",
    "shift_xyz",
    "spatial_angle",
    "stretch_x_query",
    "svd_canon",
    "vector",
    "vm_integral",
    "xyz2azel",
]
