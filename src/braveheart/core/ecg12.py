"""``ECG12`` — the 12-lead ECG container (``original/ECG12.m``).

Holds the twelve leads plus ``hz``/``units`` and exposes the compute methods the
pipeline drives: wavelet filtering (:meth:`filter` → Stage-3
:func:`~braveheart.signal.ecgfilter`), median-beat construction
(:meth:`medianbeat` → :func:`~braveheart.math.medianbeat`), and the
``split``/``lead``/``sample_time``/``length`` accessors.

**Lead ordering.** MATLAB's ``ECG12`` *declares* its properties
``avF, avL, avR`` but every *method* uses the canonical compute order
``I, II, III, avR, avF, avL, V1..V6`` (the ``lead()`` index map). This class
stores the twelve named leads and hands the Stage-3 signal functions a
**name-keyed dict** (:attr:`leads`), so the three conflicting positional
orderings in the ``signal`` layer are reconciled by key, never by position.

Value semantics: :meth:`filter`/:meth:`medianbeat`/:meth:`split` return **new**
``ECG12`` objects; the receiver is never mutated. The file-loading constructor
``ECG12(filename, format)`` is ported as :meth:`from_file` (Stage 7a → the
:mod:`braveheart.io` registry); ``write`` remains deferred.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from math import floor, log2
from pathlib import Path

import numpy as np
import numpy.typing as npt

from braveheart.core.annoparams import Annoparams
from braveheart.math.curves import medianbeat as _medianbeat
from braveheart.signal.ecgfilter import ecgfilter
from braveheart.signal.wander import wmaxlev


class FilterLevelAdjustedWarning(UserWarning):
    """Raised when ``wavelet_level_highpass`` is auto-reduced to fit a short signal."""


# Canonical compute/lead order (== ecgfilter LEAD_ORDER == lead() index map).
LEAD_ORDER: tuple[str, ...] = (
    "I", "II", "III", "avR", "avF", "avL",
    "V1", "V2", "V3", "V4", "V5", "V6",
)  # fmt: skip


def _col(x: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """Coerce a lead to a float array, flattening a column/row vector to 1-D.

    Genuine 2-D lead stacks (the ``beatsig`` matrices produced by
    :meth:`medianbeat`) are kept 2-D; only singleton dimensions are squeezed,
    mirroring MATLAB's ``isrow -> transpose`` column-vector convention.
    """
    arr = np.asarray(x, dtype=float)
    if arr.ndim == 2 and 1 in arr.shape:
        arr = arr.ravel()
    return arr


@dataclass(frozen=True)
class ECG12:
    """A 12-lead ECG (``ECG12.m``). Leads stored in canonical order."""

    hz: float
    units: str
    I: npt.NDArray[np.float64]  # noqa: E741 - MATLAB lead name
    II: npt.NDArray[np.float64]
    III: npt.NDArray[np.float64]
    avR: npt.NDArray[np.float64]
    avF: npt.NDArray[np.float64]
    avL: npt.NDArray[np.float64]
    V1: npt.NDArray[np.float64]
    V2: npt.NDArray[np.float64]
    V3: npt.NDArray[np.float64]
    V4: npt.NDArray[np.float64]
    V5: npt.NDArray[np.float64]
    V6: npt.NDArray[np.float64]

    def __post_init__(self) -> None:
        for name in LEAD_ORDER:
            object.__setattr__(self, name, _col(getattr(self, name)))

    # -- constructors ---------------------------------------------------------

    @classmethod
    def from_all(
        cls,
        hz: float,
        units: str,
        I: npt.ArrayLike,  # noqa: E741 - MATLAB lead name
        II: npt.ArrayLike,
        III: npt.ArrayLike,
        avR: npt.ArrayLike,
        avF: npt.ArrayLike,
        avL: npt.ArrayLike,
        V1: npt.ArrayLike,
        V2: npt.ArrayLike,
        V3: npt.ArrayLike,
        V4: npt.ArrayLike,
        V5: npt.ArrayLike,
        V6: npt.ArrayLike,
    ) -> ECG12:
        """Build from all 12 leads (``ECG12.m`` ``nargin == 14``)."""
        return cls(hz, units, I, II, III, avR, avF, avL, V1, V2, V3, V4, V5, V6)  # type: ignore[arg-type]

    @classmethod
    def from_leads(
        cls,
        hz: float,
        units: str,
        I: npt.ArrayLike,  # noqa: E741 - MATLAB lead name
        II: npt.ArrayLike,
        V1: npt.ArrayLike,
        V2: npt.ArrayLike,
        V3: npt.ArrayLike,
        V4: npt.ArrayLike,
        V5: npt.ArrayLike,
        V6: npt.ArrayLike,
    ) -> ECG12:
        """Build from the 8 independent leads, deriving the limb leads.

        ``ECG12.m`` ``nargin == 10``: ``III = II − I``, ``aVR = −(I+II)/2``,
        ``aVL = I − II/2``, ``aVF = II − I/2`` (un-augmented Goldberger form).
        """
        i = np.asarray(I, dtype=float).ravel()
        ii = np.asarray(II, dtype=float).ravel()
        return cls(
            hz,
            units,
            i,
            ii,
            ii - i,  # III
            -0.5 * i - 0.5 * ii,  # avR
            ii - 0.5 * i,  # avF
            i - 0.5 * ii,  # avL
            V1,  # type: ignore[arg-type]
            V2,  # type: ignore[arg-type]
            V3,  # type: ignore[arg-type]
            V4,  # type: ignore[arg-type]
            V5,  # type: ignore[arg-type]
            V6,  # type: ignore[arg-type]
        )

    @classmethod
    def from_file(cls, filename: str | Path, format: str | None = None) -> ECG12:
        """Load an ECG file (``ECG12(filename, format)`` → :func:`braveheart.io.load`).

        ``format`` is a registered format id (e.g. ``'muse_xml'``); if omitted it is
        inferred from the file extension among the implemented loaders. Imported
        lazily to avoid the ``core`` ↔ ``io`` cycle (``io`` depends on ``ECG12``).
        """
        from braveheart.io.registry import load

        return load(filename, format)

    # -- accessors ------------------------------------------------------------

    @property
    def leads(self) -> dict[str, npt.NDArray[np.float64]]:
        """The 12 leads as a name-keyed dict (canonical order)."""
        return {name: getattr(self, name) for name in LEAD_ORDER}

    def lead(self, i: int) -> npt.NDArray[np.float64]:
        """Lead by **0-based** index in canonical order (``lead``; MATLAB 1-based)."""
        return getattr(self, LEAD_ORDER[i])  # type: ignore[no-any-return]

    def sample_time(self) -> float:
        """Milliseconds per sample (``1000/hz``)."""
        return 1000.0 / self.hz

    def length(self) -> int:
        """Number of samples (length of lead I)."""
        return int(self.I.shape[0])

    # -- compute methods ------------------------------------------------------

    def filter(self, maxRR_hr: float, aps: Annoparams) -> tuple[ECG12, int | str]:
        """Wavelet-filter all 12 leads (``ECG12.filter`` → ``ecgfilter``).

        Returns ``(filtered ECG12, highpass_lvl_min)``. When the configured
        high-pass wavelet level exceeds the maximum feasible decomposition level
        for the signal (short recordings — MATLAB errors here), it is auto-reduced
        to that maximum and a :class:`FilterLevelAdjustedWarning` is emitted, so
        the returned level reflects the level actually used. Note the BraveHeart
        naming inversion carried by ``ecgfilter``: ``aps.lowpass`` drives the
        HF-denoise pass and ``aps.highpass`` the LF baseline-wander pass (see
        :mod:`braveheart.signal.ecgfilter`).
        """
        hp_level = aps.wavelet_level_highpass
        if aps.highpass == 1:
            # The binding ceiling is wander_remove's mirrored wmaxlev (mirror()
            # triples the length), not the looser floor(log2(L)) guard. When the
            # configured level overflows a short recording, auto-reduce to the
            # largest feasible level and warn instead of failing (MATLAB errors).
            length = self.length()
            feasible_max = min(
                int(floor(log2(length))),
                wmaxlev(3 * length, aps.wavelet_name_highpass),
            )
            # feasible_max is exactly wander_remove's own ceiling for this wavelet,
            # so the clamp is valid for any wavelet_name_highpass. Only clamp to a
            # usable level (>= 1): a degenerate <~5-sample signal yields 0, and 0
            # would silently trigger wander_remove's HR-auto branch instead of a
            # clean out-of-range error, so leave the configured level to raise.
            if 1 <= feasible_max < hp_level:
                warnings.warn(
                    f"wavelet_level_highpass={hp_level} exceeds the maximum "
                    f"feasible decomposition level {feasible_max} for a "
                    f"{length}-sample recording ({self.hz:g} Hz); "
                    f"auto-reducing to {feasible_max}.",
                    FilterLevelAdjustedWarning,
                    stacklevel=2,
                )
                hp_level = feasible_max

        leads: dict[str, npt.ArrayLike] = dict(self.leads)
        filtered, hp_lvl = ecgfilter(
            leads,
            self.hz,
            maxRR_hr,
            aps.lowpass,
            aps.wavelet_level_lowpass,
            aps.wavelet_name_lowpass,
            aps.highpass,
            hp_level,
            aps.wavelet_name_highpass,
        )
        return ECG12.from_all(self.hz, self.units, **filtered), hp_lvl

    def medianbeat(
        self, startb: npt.ArrayLike, endb: npt.ArrayLike
    ) -> tuple[ECG12, ECG12]:
        """Per-lead median beat + aligned-beat stack (``ECG12.medianbeat``).

        ``startb``/``endb`` are **0-based** per-beat window bounds (as produced by
        :meth:`~braveheart.core.beats.Beats.medianloc`); they are lifted to the
        1-based convention of :func:`~braveheart.math.medianbeat` internally.
        Returns ``(median ECG12, beatsig ECG12)`` — the ``beatsig`` object holds
        the ``N x M`` per-beat stacks.
        """
        sb = np.asarray(startb).astype(int).ravel() + 1  # 0-based -> medianbeat 1-based
        eb = np.asarray(endb).astype(int).ravel() + 1
        med: dict[str, npt.NDArray[np.float64]] = {}
        sig: dict[str, npt.NDArray[np.float64]] = {}
        for name in LEAD_ORDER:
            med[name], sig[name] = _medianbeat(getattr(self, name), sb, eb)
        return (
            ECG12.from_all(self.hz, self.units, **med),
            ECG12.from_all(self.hz, self.units, **sig),
        )

    def split(self, idx: int) -> tuple[ECG12, ECG12]:
        """Split into two ECG12s at 0-based sample ``idx`` (``ECG12.split``).

        The first keeps samples ``[:idx]``, the second ``[idx:]`` (mirroring
        MATLAB ``x(1:idx)`` / ``x(idx+1:end)`` for the same ``idx`` value).
        """
        first = {name: getattr(self, name)[:idx] for name in LEAD_ORDER}
        second = {name: getattr(self, name)[idx:] for name in LEAD_ORDER}
        return (
            ECG12.from_all(self.hz, self.units, **first),
            ECG12.from_all(self.hz, self.units, **second),
        )
