"""JT / QTc Bazett / QTc Fridericia (``metrics/intervals.py``).

Oracle: MATLAB R2026a evaluating ``update_gui_values.m:126-135`` directly —
``qt - qrs``, ``qt/sqrt(60/hr)`` and ``qt/nthroot(60/hr, 3)`` — since upstream has no
standalone function to golden.
"""

from __future__ import annotations

import math

import pytest

from braveheart.metrics import DerivedIntervals, derived_intervals

#: MATLAB: qt=400, qrs=100, hr=75 -> jt=300, qtcb=447.21359549995793,
#: qtcf=430.88693800637674 (printed at %.17g).
_QT, _QRS, _HR = 400.0, 100.0, 75.0


def test_matches_matlab() -> None:
    got = derived_intervals(_QT, _QRS, _HR)
    assert got == DerivedIntervals(
        jt=300.0,
        qtc_bazett=447.21359549995793,
        qtc_fridericia=430.88693800637674,
    )


def test_hr_60_is_the_identity() -> None:
    """At 60 bpm RR is exactly 1 s, so both corrections return QT unchanged."""
    got = derived_intervals(400.0, 100.0, 60.0)
    assert got.qtc_bazett == 400.0
    assert got.qtc_fridericia == 400.0


def test_bazett_overcorrects_above_60() -> None:
    """The known clinical relationship; also a guard against swapping the formulas."""
    got = derived_intervals(_QT, _QRS, _HR)
    assert got.qtc_bazett > got.qtc_fridericia > _QT


def test_zero_hr_is_unguarded() -> None:
    """MATLAB-parity: 60/0 is Inf, so the QTc's collapse to 0 rather than raising."""
    got = derived_intervals(400.0, 100.0, 0.0)
    assert got.jt == 300.0
    assert got.qtc_bazett == 0.0
    assert got.qtc_fridericia == 0.0


@pytest.mark.parametrize("field", ["jt", "qtc_bazett", "qtc_fridericia"])
def test_nan_propagates(field: str) -> None:
    """A missing HR (Safe Mode) or GEH must surface as NaN, not a bogus number."""
    got = derived_intervals(math.nan, 100.0, _HR)
    assert math.isnan(getattr(got, field))


def test_nan_hr_leaves_jt_intact() -> None:
    got = derived_intervals(400.0, 100.0, math.nan)
    assert got.jt == 300.0  # JT does not depend on HR
    assert math.isnan(got.qtc_bazett)
    assert math.isnan(got.qtc_fridericia)
