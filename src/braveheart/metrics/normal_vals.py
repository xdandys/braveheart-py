"""Reference ranges: ``normal_ranges`` / ``NormalVals`` / ``AbnormalVals``.

Ports ``original/normal_ranges.m``, ``NormalVals.m``, ``AbnormalVals.m`` -- the
age/sex/BMI/HR/race-adjusted normal ranges for select GEH metrics and the
classification of a measured value as normal / above / below. GUI-facing (not in
the headless batch pipeline). The load-bearing regression constants live in
:mod:`braveheart.metrics._normal_ranges_data`.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Protocol

import numpy as np
import numpy.typing as npt

from braveheart.math.rounding import matlab_round
from braveheart.metrics import _normal_ranges_data as D

# The 10 range fields, in NormalVals property order (sai_vm before sai_qrst,
# which differs from normal_ranges' internal field order -- keyed by name, so the
# order mismatch is harmless).
_RANGE_FIELDS: tuple[str, ...] = (
    "svg_area_mag", "svg_area_az", "svg_area_el", "sai_vm", "sai_qrst",
    "svg_x", "svg_y", "svg_z", "qrst_angle_area", "qrst_angle_peak",
)  # fmt: skip


class _HasGEH(Protocol):
    """Anything exposing the 10 range-field GEH values (e.g. ``VCGCalc``).

    The fields are spelled out rather than covered by a catch-all ``__getattr__``: a
    plain dataclass has no ``__getattr__``, so the catch-all form matched nothing and
    every real caller (which passes a ``VCGCalc``) failed to type-check.
    """

    @property
    def svg_area_mag(self) -> float: ...
    @property
    def svg_area_az(self) -> float: ...
    @property
    def svg_area_el(self) -> float: ...
    @property
    def sai_vm(self) -> float: ...
    @property
    def sai_qrst(self) -> float: ...
    @property
    def svg_x(self) -> float: ...
    @property
    def svg_y(self) -> float: ...
    @property
    def svg_z(self) -> float: ...
    @property
    def qrst_angle_area(self) -> float: ...
    @property
    def qrst_angle_peak(self) -> float: ...


@dataclass(frozen=True)
class NormalRanges:
    """``normal_ranges`` output: ``low``/``high``/``est`` keyed by field name."""

    low: dict[str, float]
    high: dict[str, float]
    est: dict[str, float]


def _bin_age(age: float) -> int:
    a = matlab_round(age)
    for thr, val in ((29, 1), (39, 2), (49, 3), (59, 4), (69, 5)):
        if a <= thr:
            return val
    return 6


def _bin_bmi(bmi: float) -> int:
    b = matlab_round(bmi)
    for thr, val in ((20, 1), (30, 2), (40, 3), (50, 4)):
        if b <= thr:
            return val
    return 5


def _bin_hr(hr: float) -> int:
    h = matlab_round(hr)
    for thr, val in ((60, 1), (65, 2), (70, 3), (75, 4), (80, 5)):
        if h <= thr:
            return val
    return 6


def normal_ranges(
    c_age: float, male: float, c_bmi: float, c_hr: float, white: float
) -> NormalRanges:
    """Age/sex/BMI/HR/race-adjusted normal ranges (``normal_ranges.m``).

    Continuous covariates are binned to ordinal groups, then a sex-interaction
    design vector drives either linear regression (8 fields: estimate +/-
    ``TALPHA``*SE) or quantile regression (the 2 angle fields: direct low/high
    coefficients).
    """
    age = _bin_age(c_age)
    bmi = _bin_bmi(c_bmi)
    hr = _bin_hr(c_hr)

    x = np.array(
        [
            male,
            age * (1 - male),
            age * male,
            bmi * (1 - male),
            bmi * male,
            hr * (1 - male),
            hr * male,
            white,
            1,
        ],
        dtype=float,
    )

    low: dict[str, float] = {}
    high: dict[str, float] = {}
    est: dict[str, float] = {}
    for f in D.FIELD_NAMES:
        if f in D.COV:  # linear-regression path
            e = float(D.BETA[f] @ x)
            stderrp2 = float(x @ (D.COV[f] @ x))
            stderrf = float(np.sqrt(D.RMSE[f] ** 2 + stderrp2))
            est[f] = e
            low[f] = e - D.TALPHA * stderrf
            high[f] = e + D.TALPHA * stderrf
        else:  # quantile-regression path (angle fields)
            low[f] = float(D.BETA_LOW[f] @ x)
            high[f] = float(D.BETA_HIGH[f] @ x)

    return NormalRanges(low=low, high=high, est=est)


@dataclass(frozen=True)
class NormalVals:
    """Normal ranges of select GEH metrics for one patient (``NormalVals.m``).

    Demographics + 10 ``[LLN, ULN]`` range pairs. Built via
    :meth:`from_demographics` (note the arg order white-before-bmi).
    """

    age: float
    male: float
    bmi: float
    white: float
    hr: float
    svg_area_mag: npt.NDArray[np.float64]
    svg_area_az: npt.NDArray[np.float64]
    svg_area_el: npt.NDArray[np.float64]
    sai_vm: npt.NDArray[np.float64]
    sai_qrst: npt.NDArray[np.float64]
    svg_x: npt.NDArray[np.float64]
    svg_y: npt.NDArray[np.float64]
    svg_z: npt.NDArray[np.float64]
    qrst_angle_area: npt.NDArray[np.float64]
    qrst_angle_peak: npt.NDArray[np.float64]

    @classmethod
    def from_demographics(
        cls,
        age: float | None = None,
        male: float | None = None,
        white: float | None = None,
        bmi: float | None = None,
        hr: float | None = None,
    ) -> NormalVals:
        """Build from demographics (``NormalVals(Age, Male, White, BMI, HR)``).

        Empty (``None``) values fall back to population means (age 47.9, male
        0.38, bmi 28.4, hr 60, white 0.56). ``normal_ranges`` is then called with
        the reordered ``(age, male, bmi, hr, white)`` signature.
        """
        # MATLAB-parity: arg order is white(3rd)/bmi(4th); defaults are the
        # population means from NormalVals.m:80-98.
        age = 47.9 if age is None else age
        male = 0.38 if male is None else male
        bmi = 28.4 if bmi is None else bmi
        hr = 60 if hr is None else hr
        white = 0.56 if white is None else white

        nvals = normal_ranges(age, male, bmi, hr, white)
        ranges = {
            f: np.array([nvals.low[f], nvals.high[f]], dtype=float)
            for f in _RANGE_FIELDS
        }
        return cls(age=age, male=male, bmi=bmi, white=white, hr=hr, **ranges)

    @staticmethod
    def length() -> int:
        """Number of properties (15) (``NormalVals.length``)."""
        return len(fields(NormalVals))

    @staticmethod
    def labels() -> list[str]:
        """The 15 field names in order (``NormalVals.labels``)."""
        return [f.name for f in fields(NormalVals)]


@dataclass(frozen=True)
class AbnormalVals:
    """Per-metric normal/abnormal classification (``AbnormalVals.m``).

    ``0`` = within range, ``+1`` = above ULN, ``-1`` = below LLN. Demographics are
    copied from the :class:`NormalVals` used.
    """

    age: float
    male: float
    bmi: float
    white: float
    hr: float
    svg_area_mag: float
    svg_area_az: float
    svg_area_el: float
    sai_vm: float
    sai_qrst: float
    svg_x: float
    svg_y: float
    svg_z: float
    qrst_angle_area: float
    qrst_angle_peak: float

    @classmethod
    def from_vals(cls, geh: _HasGEH, nml: NormalVals) -> AbnormalVals:
        """Classify each GEH metric against a :class:`NormalVals` (``AbnormalVals``).

        ``geh`` is any object exposing the 10 range-field values (e.g.
        :class:`~braveheart.metrics.vcg_calc.VCGCalc`). A NaN GEH value compares
        false both ways and stays ``0``.
        """
        flags: dict[str, float] = {}
        for f in _RANGE_FIELDS:
            lln, uln = getattr(nml, f)
            val = float(getattr(geh, f))
            flag = 0.0
            if val < lln:  # two independent ifs, mirroring AbnormalVals.m
                flag = -1.0
            if val > uln:
                flag = 1.0
            flags[f] = flag
        return cls(
            age=nml.age, male=nml.male, bmi=nml.bmi, white=nml.white, hr=nml.hr, **flags
        )

    @staticmethod
    def length() -> int:
        """Number of properties (15) (``AbnormalVals.length``)."""
        return len(fields(AbnormalVals))

    @staticmethod
    def labels() -> list[str]:
        """The 15 field names in order (``AbnormalVals.labels``)."""
        return [f.name for f in fields(AbnormalVals)]
