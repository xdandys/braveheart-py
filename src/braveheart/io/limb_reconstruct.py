"""Reconstruct missing limb leads from any two present ones.

Faithful port of ``original/reconstruct_limb_leads.m``: a 60-rule table (10 ways to
derive each of the 6 limb leads from a pair of the other five) applied iteratively
to a fixed point (at most 5 passes). Used by the generic-CSV loader, whose lead set
may omit some limb leads.

The internal lead order here is **I, II, III, aVR, aVL, aVF** (matching the MATLAB
struct); note this differs from the ``ECG12`` canonical output order (aVR, aVF, aVL).

Only the standard-pair paths (e.g. I & II present) are exercised by the test
fixtures; the remaining alternate-pair rules are ported verbatim but untested.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import numpy.typing as npt

Lead = npt.NDArray[np.float64] | None
_LeadMap = dict[str, npt.NDArray[np.float64]]
_Rule = tuple[str, tuple[str, str], Callable[[_LeadMap], npt.NDArray[np.float64]]]

# MATLAB-parity: the 60 rules verbatim from reconstruct_limb_leads.m:43-115.
# Each entry is (target, (dep_a, dep_b), f(leads) -> target). Do not change without
# re-deriving against the MATLAB table.
_RULES: tuple[_Rule, ...] = (
    # Rules for I
    ("I", ("II", "III"), lambda L: L["II"] - L["III"]),
    ("I", ("II", "aVR"), lambda L: -L["II"] - 2 * L["aVR"]),
    ("I", ("II", "aVL"), lambda L: (L["II"] / 2) + L["aVL"]),
    ("I", ("II", "aVF"), lambda L: 2 * L["II"] - 2 * L["aVF"]),
    ("I", ("III", "aVR"), lambda L: -(L["III"] / 2) - L["aVR"]),
    ("I", ("III", "aVL"), lambda L: L["III"] + 2 * L["aVL"]),
    ("I", ("III", "aVF"), lambda L: 2 * L["aVF"] - 2 * L["III"]),
    ("I", ("aVR", "aVL"), lambda L: ((2 * L["aVL"]) / 3) - ((2 * L["aVR"]) / 3)),
    ("I", ("aVR", "aVF"), lambda L: -((2 * L["aVF"]) / 3) - ((4 * L["aVR"]) / 3)),
    ("I", ("aVL", "aVF"), lambda L: ((2 * L["aVF"]) / 3) + ((4 * L["aVL"]) / 3)),
    # Rules for II
    ("II", ("I", "III"), lambda L: L["III"] + L["I"]),
    ("II", ("I", "aVR"), lambda L: -L["I"] - 2 * L["aVR"]),
    ("II", ("I", "aVL"), lambda L: 2 * L["I"] - 2 * L["aVL"]),
    ("II", ("I", "aVF"), lambda L: (L["I"] / 2) + L["aVF"]),
    ("II", ("III", "aVR"), lambda L: (L["III"] / 2) - L["aVR"]),
    ("II", ("III", "aVL"), lambda L: 2 * L["III"] + 2 * L["aVL"]),
    ("II", ("III", "aVF"), lambda L: 2 * L["aVF"] - L["III"]),
    ("II", ("aVR", "aVL"), lambda L: -((2 * L["aVL"]) / 3) - ((4 * L["aVR"]) / 3)),
    ("II", ("aVR", "aVF"), lambda L: ((2 * L["aVF"]) / 3) - ((2 * L["aVR"]) / 3)),
    ("II", ("aVL", "aVF"), lambda L: ((4 * L["aVF"]) / 3) + ((2 * L["aVL"]) / 3)),
    # Rules for III
    ("III", ("I", "II"), lambda L: L["II"] - L["I"]),
    ("III", ("I", "aVR"), lambda L: -2 * L["I"] - 2 * L["aVR"]),
    ("III", ("I", "aVL"), lambda L: L["I"] - 2 * L["aVL"]),
    ("III", ("I", "aVF"), lambda L: L["aVF"] - (L["I"] / 2)),
    ("III", ("II", "aVR"), lambda L: 2 * L["II"] + 2 * L["aVR"]),
    ("III", ("II", "aVL"), lambda L: (L["II"] / 2) - L["aVL"]),
    ("III", ("II", "aVF"), lambda L: 2 * L["aVF"] - L["II"]),
    ("III", ("aVR", "aVL"), lambda L: -((4 * L["aVL"]) / 3) - ((2 * L["aVR"]) / 3)),
    ("III", ("aVR", "aVF"), lambda L: ((4 * L["aVF"]) / 3) + ((2 * L["aVR"]) / 3)),
    ("III", ("aVL", "aVF"), lambda L: ((2 * L["aVF"]) / 3) - ((2 * L["aVL"]) / 3)),
    # Rules for aVR
    ("aVR", ("I", "II"), lambda L: -L["II"] / 2 - L["I"] / 2),
    ("aVR", ("I", "III"), lambda L: -L["III"] / 2 - L["I"]),
    ("aVR", ("I", "aVL"), lambda L: L["aVL"] - (3 * L["I"]) / 2),
    ("aVR", ("I", "aVF"), lambda L: -((3 * L["I"]) / 4) - (L["aVF"] / 2)),
    ("aVR", ("II", "III"), lambda L: (L["III"] / 2) - L["II"]),
    ("aVR", ("II", "aVL"), lambda L: -((3 * L["II"]) / 4) - (L["aVL"] / 2)),
    ("aVR", ("II", "aVF"), lambda L: L["aVF"] - ((3 * L["II"]) / 2)),
    ("aVR", ("III", "aVL"), lambda L: -((3 * L["III"]) / 2) - 2 * L["aVL"]),
    ("aVR", ("III", "aVF"), lambda L: ((3 * L["III"]) / 2) - 2 * L["aVF"]),
    ("aVR", ("aVL", "aVF"), lambda L: -L["aVF"] - L["aVL"]),
    # Rules for aVL
    ("aVL", ("I", "II"), lambda L: L["I"] - L["II"] / 2),
    ("aVL", ("I", "III"), lambda L: L["I"] / 2 - L["III"] / 2),
    ("aVL", ("I", "aVR"), lambda L: (3 * L["I"]) / 2 + L["aVR"]),
    ("aVL", ("I", "aVF"), lambda L: (3 * L["I"]) / 4 - L["aVF"] / 2),
    ("aVL", ("II", "III"), lambda L: L["II"] / 2 - L["III"]),
    ("aVL", ("II", "aVR"), lambda L: -(3 * L["II"]) / 2 - 2 * L["aVR"]),
    ("aVL", ("II", "aVF"), lambda L: (3 * L["II"]) / 2 - 2 * L["aVF"]),
    ("aVL", ("III", "aVR"), lambda L: -(3 * L["III"]) / 4 - L["aVR"] / 2),
    ("aVL", ("III", "aVF"), lambda L: L["aVF"] - (3 * L["III"]) / 2),
    ("aVL", ("aVR", "aVF"), lambda L: -L["aVF"] - L["aVR"]),
    # Rules for aVF
    ("aVF", ("I", "II"), lambda L: L["II"] - L["I"] / 2),
    ("aVF", ("I", "III"), lambda L: L["III"] + L["I"] / 2),
    ("aVF", ("I", "aVR"), lambda L: -(3 * L["I"]) / 2 - 2 * L["aVR"]),
    ("aVF", ("I", "aVL"), lambda L: (3 * L["I"]) / 2 - 2 * L["aVL"]),
    ("aVF", ("II", "III"), lambda L: L["II"] / 2 + L["III"] / 2),
    ("aVF", ("II", "aVR"), lambda L: (3 * L["II"]) / 2 + L["aVR"]),
    ("aVF", ("II", "aVL"), lambda L: (3 * L["II"]) / 4 - L["aVL"] / 2),
    ("aVF", ("III", "aVR"), lambda L: (3 * L["III"]) / 4 - L["aVR"] / 2),
    ("aVF", ("III", "aVL"), lambda L: (3 * L["III"]) / 2 + L["aVL"]),
    ("aVF", ("aVR", "aVL"), lambda L: -L["aVL"] - L["aVR"]),
)

_EXPECTED = ("I", "II", "III", "aVR", "aVL", "aVF")
_MAX_ITERATIONS = 5


def reconstruct_limb_leads(
    I: Lead,  # noqa: E741 - MATLAB lead name
    II: Lead,
    III: Lead,
    aVR: Lead,
    aVL: Lead,
    aVF: Lead,
) -> tuple[npt.NDArray[np.float64], ...]:
    """Fill any missing limb leads from two present ones.

    Each argument is either the lead samples or ``None`` when absent. Returns the
    six leads in the order ``(I, II, III, aVR, aVL, aVF)``. Requires at least two
    present leads and raises if the missing ones cannot all be derived.
    """
    given = {"I": I, "II": II, "III": III, "aVR": aVR, "aVL": aVL, "aVF": aVF}
    if sum(v is not None for v in given.values()) < 2:
        raise ValueError(
            "need at least 2 non-empty limb leads to reconstruct the missing ones"
        )

    leads: _LeadMap = {
        k: np.asarray(v, dtype=float) for k, v in given.items() if v is not None
    }

    for _ in range(_MAX_ITERATIONS):
        added = 0
        for target, (dep_a, dep_b), func in _RULES:
            if target in leads:
                continue
            if dep_a in leads and dep_b in leads:
                leads[target] = func(leads)
                added += 1
        if added == 0:
            break

    missing = [name for name in _EXPECTED if name not in leads]
    if missing:
        raise ValueError(
            f"could not reconstruct all limb leads; still missing: {', '.join(missing)}"
        )

    return tuple(leads[name] for name in _EXPECTED)
