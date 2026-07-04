"""Outlier-beat detection and PVC detection.

Port of ``original/find_outliers.m`` and ``original/pvc_stats.m`` (plus the trivial
``original/minQRSTwindow.m``). Both operate on a plain multi-beat fiducial stack +
a single lead, so they land in the pure-array Stage-4 layer with no ``Beats``-class
dependency: the names ``beatsig``/``norm_corr_matrix``/``rmse_matrix`` inside
``pvc_stats.m`` are local variables, not class methods.

Index convention: 0-based sample indices in and out (goldens 1-based; tests bridge
with ``+1``). The ``Beats``-class glue is Stage 5: ``Beats.find_outliers`` reduces
the 6-row matrix to ``row(RT) | row(QR)``; ``Beats.find_pvcs`` runs
:func:`pvc_stats` once per X/Y/Z lead and flags a beat only when >=2 of 3 leads
agree.

Validated against ``func_goldens_stage4c.mat`` (example1 Kors VCG, 500 Hz,
8 clean sinus beats). Note: because example1 is clean sinus, :func:`pvc_stats`
takes the majority "all-normal" path — the bigeminy QRS/QT width-tiebreak branch
and :func:`find_outliers`' NaN-fiducial column path are **not** exercised by the
golden (kept faithful and flagged ``# MATLAB-parity``).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from braveheart.math.curves import norm_corr
from braveheart.math.rounding import matlab_round
from braveheart.signal.noise import mod_z_score

_OUTLIER_LEGEND = [
    "QR Interval",
    "RS Interval",
    "JT Interval",
    "RT Interval",
    "QT Interval",
    "SVG/Area",
]


@dataclass(frozen=True)
class PvcStats:
    """Result of :func:`pvc_stats`.

    ``delete_index`` = 0-based indices of beats to delete (per ``keep_pvc``);
    ``norm_corr_matrix``/``rmse_matrix`` = the raw ``N x N`` pairwise normalized
    cross-correlation and normalized-RMSE matrices; ``pvc_marker`` = per-beat PVC
    flag (1 = PVC); ``max_index`` = 0-based index of the reference beat (the one
    agreeing best with all others), or ``None`` for the single-beat case.
    """

    delete_index: npt.NDArray[np.int_]
    norm_corr_matrix: npt.NDArray[np.float64]
    rmse_matrix: npt.NDArray[np.float64]
    pvc_marker: npt.NDArray[np.int_]
    max_index: int | None


def min_qrst_window(
    q: npt.ArrayLike, r: npt.ArrayLike, s: npt.ArrayLike, t: npt.ArrayLike
) -> tuple[npt.NDArray[np.int_], npt.NDArray[np.int_]]:
    """Narrowest common R-aligned window across all beats (``minQRSTwindow.m``).

    ``startb = r - min(R-Q)``, ``endb = r + min(T-R)`` (0-based, one entry per
    beat). Used by :func:`pvc_stats` to cut equal-length beat windows for
    comparison. Contrast :func:`~braveheart.annotate.medianloc`, which uses the
    ``max`` extents to build the wide median-beat window.
    """
    q_arr = np.asarray(q).astype(int).ravel()
    r_arr = np.asarray(r).astype(int).ravel()
    s_arr = np.asarray(s).astype(int).ravel()
    t_arr = np.asarray(t).astype(int).ravel()
    del s_arr  # RS extent unused (matches minQRSTwindow.m: mRS computed, not returned)

    m_qr = int(np.min(r_arr - q_arr))
    m_rt = int(np.min(t_arr - r_arr))
    return r_arr - m_qr, r_arr + m_rt


def find_outliers(
    beats: npt.ArrayLike, lead: npt.ArrayLike, cutpt: float
) -> tuple[npt.NDArray[np.int_], list[str]]:
    """Flag outlier beats by modified Z score of interval/area (``find_outliers.m``).

    ``beats`` is an ``N x 4`` matrix ``[Q QRS S Tend]`` (0-based); ``lead`` is a
    single lead signal; ``cutpt`` the modified-Z cutoff (Annoparams
    ``modz_cutoff`` = 4). Returns ``(outlier_matrix, legend)`` where
    ``outlier_matrix`` is ``6 x N`` — rows QR, RS, JT, RT, QT, SVG/Area — each 1
    where :func:`~braveheart.signal.mod_z_score` of that feature exceeds ``cutpt``.
    Any beat with a NaN fiducial has its whole column set to 1.

    The MATLAB ``hz`` argument is dropped: it is only forwarded to ``mod_z_score``,
    which ignores it. (The commented-out ``prctile``/``iqr``/``isoutlier`` block in
    ``find_outliers.m`` is dead code — the live path is modified-Z only.)
    """
    beats_arr = np.asarray(beats, dtype=float)
    if beats_arr.ndim == 1:
        beats_arr = beats_arr[np.newaxis, :]
    lead_arr = np.asarray(lead, dtype=float).ravel()

    q = beats_arr[:, 0]
    qrs = beats_arr[:, 1]
    s = beats_arr[:, 2]
    tend = beats_arr[:, 3]
    n = q.size

    qr_int = qrs - q
    rs_int = s - qrs
    jt_int = tend - s
    rt_int = tend - qrs
    qt_int = tend - q

    area = np.zeros(n)
    for i in range(n):
        if np.isnan(tend[i]) or np.isnan(q[i]):
            area[i] = np.nan
            continue
        segment = lead_arr[int(q[i]) : int(tend[i]) + 1]
        area[i] = float(matlab_round(np.trapezoid(segment)))

    rows = [qr_int, rs_int, jt_int, rt_int, qt_int, area]
    outlier_matrix = np.zeros((6, n), dtype=np.int_)
    for k, feat in enumerate(rows):
        outlier_matrix[k, mod_z_score(feat) > cutpt] = 1

    # MATLAB-parity: any NaN fiducial marks the beat an outlier on every row
    for i in range(n):
        if np.any(np.isnan(beats_arr[i, :])):
            outlier_matrix[:, i] = 1

    return outlier_matrix, list(_OUTLIER_LEGEND)


def pvc_stats(
    corr_threshold: float,
    rmse_threshold: float,
    keep_pvc: int,
    beatmatrix: npt.ArrayLike,
    ecg_lead: npt.ArrayLike,
) -> PvcStats:
    """Detect PVC beats on one lead by pairwise correlation + RMSE (``pvc_stats.m``).

    ``beatmatrix`` is ``N x 4`` ``[Q R S Tend]`` (0-based); ``ecg_lead`` one lead
    (X, Y, or Z). Each beat is cut to the narrowest common R-aligned window
    (:func:`min_qrst_window`); every pair's normalized cross-correlation and
    normalized RMSE are thresholded and summed, the beat agreeing best with all
    others becomes the reference, and beats disagreeing with it (on both corr and
    RMSE) are PVCs. The bigeminy case (comparable normal/PVC counts) is resolved by
    whichever template has the narrower QRS (then QT). ``keep_pvc`` selects whether
    ``delete_index`` targets the PVCs (0) or the native beats (1).

    See :class:`PvcStats`. The Beats-level >=2-of-3-lead vote is Stage 5.
    """
    bm = np.asarray(beatmatrix, dtype=float)
    if bm.ndim == 1:
        bm = bm[np.newaxis, :]
    lead = np.asarray(ecg_lead, dtype=float).ravel()

    q = bm[:, 0]
    r = bm[:, 1]
    s = bm[:, 2]
    tend = bm[:, 3]
    qrs_dur = s - q  # MATLAB: beatmatrix(:,3) - beatmatrix(:,1)
    qt = tend - q
    n = q.size

    if n <= 1:
        return PvcStats(
            delete_index=np.array([], dtype=np.int_),
            norm_corr_matrix=np.zeros((0, 0)),
            rmse_matrix=np.zeros((0, 0)),
            pvc_marker=np.zeros(n, dtype=np.int_),
            max_index=None,
        )

    startb, endb = min_qrst_window(q, r, s, tend)
    beatsig = np.array(
        [lead[int(startb[i]) : int(endb[i]) + 1] for i in range(n)], dtype=float
    )

    norm_corr_matrix = np.zeros((n, n))
    rmse_matrix = np.zeros((n, n))
    for i in range(n):
        for j in range(n):
            b1 = beatsig[i]
            b2 = beatsig[j]
            norm_corr_matrix[i, j] = norm_corr(b1, b2)
            joint = np.concatenate([b1, b2])
            rmse_matrix[i, j] = np.sqrt(np.mean((b1 - b2) ** 2)) / (
                joint.max() - joint.min()
            )

    ncm_values = norm_corr_matrix.copy()
    rmse_values = rmse_matrix.copy()

    ncm_bin = np.where(norm_corr_matrix > corr_threshold, 1.0, 0.0)
    # MATLAB-parity: rmse >= thr -> 1 -> then inverted, so LOW (similar) rmse = 1
    rmse_bin = np.abs(np.where(rmse_matrix >= rmse_threshold, 1.0, 0.0) - 1.0)

    sum_rmse = rmse_bin.sum(axis=1) - 1  # drop self-comparison (diagonal = 1)
    sum_corr = ncm_bin.sum(axis=1) - 1
    sum_combined = sum_rmse + sum_corr

    # MATLAB-parity: first argmax wins as the reference beat
    max_index = int(np.flatnonzero(sum_combined == sum_combined.max())[0])

    combined_matrix = rmse_bin + ncm_bin
    norm_beats = combined_matrix[max_index, :].copy()
    norm_beats[norm_beats > 0] = 1  # agree on EITHER corr OR rmse -> "normal"

    keep = bool(keep_pvc)

    if np.all(norm_beats):
        # No PVCs.
        pvc_marker = (1 - norm_beats).astype(np.int_)
        delete_index = (
            norm_beats.astype(np.int_) if keep else np.array([], dtype=np.int_)
        )
        return PvcStats(
            delete_index=delete_index,
            norm_corr_matrix=ncm_values,
            rmse_matrix=rmse_values,
            pvc_marker=pvc_marker,
            max_index=max_index,
        )

    if norm_beats.sum() > n / 2 + 1:
        pvc_marker = (1 - norm_beats).astype(np.int_)
    else:
        # Bigeminy-like: comparable normal/PVC counts -> decide by template width.
        # MATLAB-parity: median over ALL tied best beats; first-tie not taken.
        norm_list = np.flatnonzero(norm_beats == 1)
        sum_normal = sum_combined[norm_list]
        best_normal = norm_list[np.flatnonzero(sum_normal == sum_normal.max())]

        pvc_list = np.flatnonzero(norm_beats == 0)
        sum_pvc = sum_combined[pvc_list]
        best_pvc = pvc_list[np.flatnonzero(sum_pvc == sum_pvc.max())]

        qrs_pvc = float(np.median(qrs_dur[best_pvc]))
        qrs_norm = float(np.median(qrs_dur[best_normal]))
        qt_pvc = float(np.median(qt[best_pvc]))
        qt_norm = float(np.median(qt[best_normal]))

        if qrs_pvc < qrs_norm and abs(qrs_pvc - qrs_norm) / qrs_pvc > 0.1:
            pvc_marker = norm_beats.astype(np.int_)
        elif qt_pvc < qt_norm and abs(qt_pvc - qt_norm) / qt_pvc > 0.1:
            pvc_marker = norm_beats.astype(np.int_)
        else:
            pvc_marker = (1 - norm_beats).astype(np.int_)

    if keep:
        delete_index = np.flatnonzero(pvc_marker == 0)
    else:
        delete_index = np.flatnonzero(pvc_marker == 1)

    return PvcStats(
        delete_index=delete_index,
        norm_corr_matrix=ncm_values,
        rmse_matrix=rmse_values,
        pvc_marker=pvc_marker,
        max_index=max_index,
    )
