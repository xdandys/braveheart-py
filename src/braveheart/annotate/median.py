"""Median-beat selection: beat alignment, window location, and correlation fit.

Port of ``original/com_or_rpeak.m``, ``original/medianloc.m`` and
``original/median_fit.m`` — the thin selection wrappers that turn an annotated
multi-beat fiducial stack into the aligned window used to build (and score) the
median beat. Build on the already-ported :func:`~braveheart.math.center_of_mass`,
:func:`~braveheart.signal.qrs_width_est` and :func:`~braveheart.math.norm_corr`.

Index convention (matching the Stage-3/Stage-4 pure-array layer): every function
works in and returns **0-based** sample indices. The MATLAB goldens are 1-based;
the tests bridge with ``+1``. (Contrast :mod:`braveheart.annotate.nnet`, which
returns 1-based indices.)

The ``Beats``-class glue that wraps these — applying the ``shiftq``/``shiftt``
window shifts (``Beats.medianloc``) and driving the per-lead loops — is Stage 5.

Validated against ``func_goldens_stage4c.mat`` (example1 Kors VCG, 500 Hz,
8 clean sinus beats): the aligned-R, window indices, and rounded correlations
reproduce the MATLAB outputs exactly.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from braveheart.math.curves import norm_corr
from braveheart.math.geometry import center_of_mass
from braveheart.math.rounding import matlab_round
from braveheart.signal.ecgpeaks import qrs_width_est


@dataclass(frozen=True)
class CorrelationTest:
    """Result of :func:`median_fit` — mean pairwise beat correlation per lead.

    ``x``/``y``/``z`` are each the mean of the off-diagonal upper-triangle
    normalized cross-correlations between the individual beats over the
    ``Q``-to-``Tend`` window, rounded to 3 decimals; ``nan`` when there is only
    one beat or any median-beat fiducial is missing.
    """

    x: float
    y: float
    z: float


def com_or_rpeak(
    qrs: npt.ArrayLike,
    signal: npt.ArrayLike,
    hz: float,
    *,
    align_flag: str = "CoV",
    cov_thresh: float = 30.0,
    cov_mf_samp: int = 20,
) -> npt.NDArray[np.int_]:
    """Aligned R location per beat (``com_or_rpeak.m``).

    With ``align_flag='Rpeak'`` the input ``qrs`` peaks are returned unchanged.
    With ``align_flag='CoV'`` (the default) each beat's QRS window is found by
    :func:`~braveheart.signal.qrs_width_est` (``cov_thresh`` percent of the
    median-filtered peak, ``cov_mf_samp``-sample filter) and the aligned R is the
    center-of-voltage of that window. ``qrs`` are 0-based; the return is 0-based.

    ``hz`` is accepted for signature parity with the MATLAB call site but is
    unused here (the caller has already converted the CoV median-filter width to
    samples via ``cov_mf_samp``).
    """
    # window width already in samples (cov_mf_samp); MATLAB passes hz here unused
    del hz
    qrs_arr = np.asarray(qrs).astype(int).ravel()
    sig = np.asarray(signal, dtype=float).ravel()

    if align_flag == "Rpeak":
        return qrs_arr.copy()
    if align_flag != "CoV":
        raise ValueError(f"Unknown align_flag in com_or_rpeak: {align_flag!r}")

    # qrs_width_est returns 0-based window bounds over the *kept* beats; on this
    # (CoV) call the low threshold keeps every beat, so bounds align with qrs.
    _, _, _, start_qrs, end_qrs, _ = qrs_width_est(
        sig, qrs_arr, cov_thresh, cov_mf_samp
    )

    r = np.zeros(qrs_arr.size, dtype=np.int_)
    for i in range(qrs_arr.size):
        sb = int(start_qrs[i])
        eb = int(end_qrs[i])
        # MATLAB-parity: center_of_mass returns a 1-based local index, so -1 gives
        # the 0-based offset within the window and + sb lifts it to a global
        # 0-based sample (MATLAB: com_local + start_qrs - 1, all 1-based).
        r[i] = center_of_mass(sig[sb : eb + 1]) - 1 + sb
    return r


def medianloc(
    q: npt.ArrayLike, r: npt.ArrayLike, s: npt.ArrayLike, t: npt.ArrayLike
) -> tuple[npt.NDArray[np.int_], npt.NDArray[np.int_], npt.NDArray[np.int_]]:
    """Per-beat median-beat window, aligned on R (``medianloc.m``).

    Given stacks of Q, R, S, T sample indices (all 0-based, one entry per beat),
    return ``(startb, endb, qoffb)``: the window wide enough to contain every beat
    once aligned on R. ``startb = r - max(R-Q)``, ``endb = r + max(T-R)``,
    ``qoffb = r + max(S-R)`` — each is an N-vector (``r`` is a vector, the ``max``
    extents scalars). Contrast :func:`~braveheart.annotate.min_qrst_window`, which
    uses the ``min`` extents for the narrow PVC-comparison window.
    """
    q_arr = np.asarray(q).astype(int).ravel()
    r_arr = np.asarray(r).astype(int).ravel()
    s_arr = np.asarray(s).astype(int).ravel()
    t_arr = np.asarray(t).astype(int).ravel()

    m_qr = int(np.max(r_arr - q_arr))
    m_rt = int(np.max(t_arr - r_arr))
    m_rs = int(np.max(s_arr - r_arr))

    startb = r_arr - m_qr
    endb = r_arr + m_rt
    qoffb = r_arr + m_rs
    return startb, endb, qoffb


def median_fit(
    median_matrix: Mapping[str, npt.ArrayLike],
    fidpts_q: float,
    fidpts_s: float,
    fidpts_tend: float,
) -> CorrelationTest:
    """Mean pairwise beat correlation per lead over the QRST window (``median_fit.m``).

    ``median_matrix`` maps ``'X'``/``'Y'``/``'Z'`` to an ``N x M`` stack of the
    individual beats (as built by :func:`~braveheart.math.medianbeat`);
    ``fidpts_q``/``fidpts_s``/``fidpts_tend`` are the median-beat fiducials
    (0-based) defining the ``[Q:Tend]`` comparison window. Returns a
    :class:`CorrelationTest`; ``nan`` for every lead when any fiducial is missing
    or there is only one beat.

    For each lead the normalized cross-correlation is computed for every
    upper-triangle (incl. diagonal) beat pair, then averaged as
    ``round((sum - N) / (N*(N-1)/2), 3)`` — the ``- N`` drops the N unit diagonal
    self-correlations, leaving the mean of the off-diagonal pairs.
    """
    # MATLAB-parity: NaN fiducials -> all-NaN result (median_fit.m early return)
    if np.isnan(fidpts_q) or np.isnan(fidpts_s) or np.isnan(fidpts_tend):
        return CorrelationTest(x=float("nan"), y=float("nan"), z=float("nan"))

    q = int(fidpts_q)
    tend = int(fidpts_tend)

    results: dict[str, float] = {}
    for lead in ("X", "Y", "Z"):
        matrix = np.asarray(median_matrix[lead], dtype=float)
        if matrix.ndim == 1:
            matrix = matrix[np.newaxis, :]
        n = matrix.shape[0]

        if n <= 1:
            results[lead] = float("nan")
            continue

        # MATLAB-parity: only the upper triangle (incl. diagonal) is filled.
        corr_sum = 0.0
        for i in range(n):
            for j in range(i, n):
                beat1 = matrix[i, q : tend + 1]
                beat2 = matrix[j, q : tend + 1]
                corr_sum += norm_corr(beat1, beat2)

        tot = n * (n - 1) / 2  # number of off-diagonal upper-triangle pairs
        # MATLAB-parity: round-half-away-from-zero to 3 decimals (MATLAB round(x,3))
        results[lead] = float(matlab_round((corr_sum - n) / tot * 1000.0) / 1000.0)

    return CorrelationTest(x=results["X"], y=results["Y"], z=results["Z"])
