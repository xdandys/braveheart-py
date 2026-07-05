"""``Qualparams`` -- quality-assessment cutoffs (``original/Qualparams.m``).

Stores, for each of 13 quality metrics, a ``(min, max)`` range. A measured value
is flagged by :class:`~braveheart.metrics.quality.Quality` when it falls
**outside** the range; a value equal to a bound is NOT flagged. ``+/-inf`` bounds
disable one side of a check; ``(-inf, inf)`` disables a flag entirely.

Parallels :class:`~braveheart.core.annoparams.Annoparams` (a params dataclass +
:meth:`from_csv`). The default constructor reproduces the MATLAB hard-coded
defaults, which are the ones the goldens were generated with -- notably
``qt=(250, 700)``. The packaged ``data/Qualparams.csv`` ships ``qt=(200, 700)``
(a real discrepancy in the upstream project), so ``from_csv`` and the default
constructor deliberately differ on that field.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, fields
from pathlib import Path

from braveheart.data import preset_path

_INF = float("inf")

# The 5 Quality-only flags that have no Qualparams range (Quality.m:33-38, :188).
# Kept here so Quality's "magic 5" assert reads against a named constant.
QUALITY_ONLY_FIELDS: tuple[str, ...] = (
    "missing_lead",
    "prob_value",
    "nnet_flag",
    "nnet_nan",
    "sum_se",
)


@dataclass(frozen=True)
class Qualparams:
    """13 ``(min, max)`` quality cutoffs (fields in ``Qualparams.m`` order).

    Defaults are the MATLAB in-code defaults (``Qualparams.m:52-64``), NOT the
    shipped ``Qualparams.csv`` (see the module docstring re ``qt``).
    """

    # MATLAB-parity: defaults match Qualparams.m in-code values; qt=(250,700)
    # here vs (200,700) in the shipped CSV. Do not change without re-running the
    # golden (Quality flags are computed against Qualparams() defaults).
    qrs: tuple[float, float] = (60.0, 200.0)
    qt: tuple[float, float] = (250.0, 700.0)
    tpqt: tuple[float, float] = (0.5, _INF)
    t_mag: tuple[float, float] = (0.05, _INF)
    hr: tuple[float, float] = (30.0, 150.0)
    num_beats: tuple[float, float] = (4.0, _INF)
    pct_beats_removed: tuple[float, float] = (-_INF, 60.0)
    corr: tuple[float, float] = (0.8, 1.0)
    baseline: tuple[float, float] = (-_INF, 0.1)
    hf_noise: tuple[float, float] = (10.0, _INF)
    lf_noise: tuple[float, float] = (-_INF, 0.03)
    prob: tuple[float, float] = (0.8, 1.0)
    nnet_se: tuple[float, float] = (0.0, 10.0)

    @classmethod
    def from_csv(cls, path: str | Path | None = None) -> Qualparams:
        """Load cutoffs from a CSV (``Qualparams.csv``); name-matched, order-free.

        Only the first three columns (``name, low, high``) are used. A blank low
        becomes ``-inf`` and a blank high ``+inf`` (``Qualparams.m:110-114``);
        ``Inf``/``-Inf`` strings parse directly. Unknown rows and missing
        parameters keep their default.
        """
        if path is None:
            rows = preset_path("Qualparams.csv").read_text().splitlines()
        else:
            rows = Path(path).read_text().splitlines()

        known = {f.name for f in fields(cls)}
        values: dict[str, tuple[float, float]] = {}
        for row in csv.reader(rows):
            if not row:
                continue
            key = row[0].strip()
            if key not in known:
                continue
            low = row[1].strip() if len(row) > 1 else ""
            high = row[2].strip() if len(row) > 2 else ""
            values[key] = (
                float(low) if low else -_INF,
                float(high) if high else _INF,
            )
        return cls(**values)

    def check(self) -> None:
        """Assert every parameter is a numeric ``(min, max)`` pair (``check``)."""
        for name in self.labels():
            pair = getattr(self, name)
            if len(pair) != 2:
                raise AssertionError(f"Qualparams {name} must have 2 values")

    @staticmethod
    def labels() -> list[str]:
        """The 13 parameter names in order (``Qualparams.labels``)."""
        return [f.name for f in fields(Qualparams)]

    def values(self) -> list[tuple[float, float]]:
        """The 13 ``(min, max)`` pairs in :meth:`labels` order (``Qualparams``)."""
        return [getattr(self, name) for name in self.labels()]
