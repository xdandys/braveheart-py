"""``VCGMorphology`` -- VCG-loop morphology metrics (``original/VCG_Morphology.m``).

The 42 ``vcg_morph`` metrics of a median beat: loop planarity/SVD, Total Cosine
R-to-T (TCRT), T-wave morphology dispersion/residuum (TMD/TWR), and QRS-loop
rotation direction. :meth:`VCGMorphology.from_beats` mirrors the MATLAB
constructor; :meth:`VCGMorphology.labels` gives the exact golden field order.

Ported helpers:

- :func:`plane_svd` -- best-fit-plane SVD of a VCG loop. Loop area/perimeter use
  **shapely** (``make_valid``) in place of MATLAB ``polyshape`` (self-intersection
  repair).
- :func:`svd_twave` -- TMD + TWR over the median 8-lead ECG T window.
- :func:`svd_8lead` / :func:`tcrt_width_est` / :func:`tcrt` -- Total Cosine R-to-T.

Follows the established seam discipline: ``Beats`` fiducials are 0-based; the
dense index bookkeeping of ``tcrt``/``svd_8lead``/``tcrt_width_est`` is kept in
MATLAB's 1-based convention internally (converted at the boundary) so the
load-bearing off-by-one in ``tcrt`` stays visibly faithful.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import NamedTuple

import numpy as np
import numpy.typing as npt
import shapely

from braveheart.core._export import format_cell_numeric
from braveheart.core.beats import Beats
from braveheart.core.ecg12 import ECG12
from braveheart.core.vcg import VCG
from braveheart.math import dihedral, loop_rotation_dir, matlab_round, xyz2azel

# Lead columns for the 8 independent leads, in the order svd_8lead/svd_twave use.
_LEADS8 = ("I", "II", "V1", "V2", "V3", "V4", "V5", "V6")

# The loop-direction fields pass through cells() as text, not mat2str-numeric.
_LOOP_DIR_FIELDS = frozenset(
    {"xy_qrs_loop_dir", "xz_qrs_loop_dir", "zy_qrs_loop_dir", "best_qrs_loop_dir"}
)


class PlaneSVDResult(NamedTuple):
    """Outputs of :func:`plane_svd` (subset of ``plane_svd.m`` used downstream)."""

    normal: npt.NDArray[np.float64]  # N = V[:,2], best-fit-plane normal
    A: float
    B: float
    C: float
    residual: float  # S3^2
    rmse: float
    var_s1: float
    var_s2: float
    var_s3: float
    S1: float
    S2: float
    S3: float
    V: npt.NDArray[np.float64]  # 3x3 basis (cols: in-plane, in-plane, normal)
    roundness: float
    area: float
    perimeter: float


def plane_svd(x: npt.ArrayLike, y: npt.ArrayLike, z: npt.ArrayLike) -> PlaneSVDResult:
    """Fit a VCG loop to a plane by SVD (``original/plane_svd.m``).

    Returns the plane normal, planarity residual (``S3^2``), RMSE of the
    projection, per-singular-value variance %, the singular values, the 3x3 basis
    ``V``, roundness (``S1/S2``), and the loop area/perimeter of the in-plane
    projection.
    """
    x = np.asarray(x, dtype=float).ravel()
    y = np.asarray(y, dtype=float).ravel()
    z = np.asarray(z, dtype=float).ravel()

    cent = np.array([x.mean(), y.mean(), z.mean()])
    xyz = np.column_stack([x - cent[0], y - cent[1], z - cent[2]])

    _, s, vh = np.linalg.svd(xyz, full_matrices=False)
    v = vh.T  # 3x3, columns are right singular vectors (MATLAB V)

    # MATLAB-parity: sign/handedness fixes drive normals, az/el, dihedral, and the
    # best-fit rotation basis. Use raw svd (NOT svd_canon). Do not change without
    # re-running the golden.
    if v[2, 2] > 0:  # enforce Z of normal negative (anterior)
        v[:, 2] = -v[:, 2]
    if v[0, 0] < 0:  # enforce X of first in-plane basis positive (left)
        v[:, 0] = -v[:, 0]
    v[:, 1] = np.cross(v[:, 2], v[:, 0])  # right-handed system

    normal = v[:, 2].copy()
    a, b, c = normal
    A = -a / c
    B = -b / c
    C = float(cent @ normal / c)

    residual = float(s[2] ** 2)
    va = s**2
    variance = 100.0 * va / va.sum()

    # MATLAB-parity: roundness = max(s)/median(s) = S1/S2 for sorted s; the
    # s(3)>min(s) guard never fires for descending singular values but is kept.
    roundness = float(np.max(s) / np.median(s))
    if s[2] > np.min(s):
        roundness = float("nan")

    # Project each point onto the best-fit plane, then into the (V[:,0], V[:,1]) basis
    n = normal
    pts = np.column_stack([x, y, z])
    q_proj = pts - np.outer((pts - cent) @ n, n)

    dist = np.sqrt(np.sum((pts - q_proj) ** 2, axis=1))
    rmse = float(np.sqrt(np.mean(dist**2)))

    new_px = q_proj @ v[:, 0]
    new_py = q_proj @ v[:, 1]

    area, perimeter = _polyshape_area_perimeter(new_px, new_py)

    return PlaneSVDResult(
        normal=normal,
        A=float(A),
        B=float(B),
        C=C,
        residual=residual,
        rmse=rmse,
        var_s1=float(variance[0]),
        var_s2=float(variance[1]),
        var_s3=float(variance[2]),
        S1=float(s[0]),
        S2=float(s[1]),
        S3=float(s[2]),
        V=v,
        roundness=roundness,
        area=area,
        perimeter=perimeter,
    )


def _polyshape_area_perimeter(
    px: npt.NDArray[np.float64], py: npt.NDArray[np.float64]
) -> tuple[float, float]:
    """Area + perimeter of a (possibly self-intersecting) closed 2-D loop.

    MATLAB ``polyshape`` auto-closes the loop and repairs self-intersections
    (the suppressed ``repairedBySimplify`` warning), splitting a figure-eight into
    non-overlapping regions whose total area/perimeter it reports. shapely
    ``make_valid`` reproduces the same repair; ``.area`` and boundary ``.length``
    then sum over the resulting (Multi)Polygon.
    """
    # MATLAB-parity: polyshape self-intersection repair via shapely make_valid;
    # do not replace with a plain shoelace area (wrong for figure-eight loops).
    poly = shapely.Polygon(np.column_stack([px, py]))
    if not poly.is_valid:
        poly = shapely.make_valid(poly)
    return float(poly.area), float(poly.length)


def svd_twave(
    leads8: npt.NDArray[np.float64], s_idx: int, tend_idx: int
) -> tuple[float, float, float]:
    """T-wave morphology dispersion (TMD) + residuum (TWR) (``original/svd_twave.m``).

    ``leads8`` is the median ECG as an ``N x 8`` array with columns in
    :data:`_LEADS8` order. ``s_idx``/``tend_idx`` are **0-based** window bounds
    (T-wave = ``[s_idx, tend_idx]`` inclusive, i.e. QRS offset .. T offset).
    Returns ``(TMD, TWR_abs, TWR_rel)``.
    """
    # T-wave window, transposed to 8 x n (rows = leads), no centroid subtraction.
    x = leads8[s_idx : tend_idx + 1, :].T
    u, s, _ = np.linalg.svd(x, full_matrices=False)  # u: 8x8, s: len 8

    # --- TMD ---
    ut = u[:, :2]  # 8x2
    s2 = np.diag(s[:2])  # 2x2
    w = (ut @ s2).T  # 2x8
    # MATLAB-parity: drop column 3 (lead V1, given I,II,V1,... order) -> 2x7.
    w = np.delete(w, 2, axis=1)

    a = np.zeros((7, 7))
    for i in range(7):
        for j in range(7):
            wi = np.array([w[0, i], w[1, i], 0.0])
            wj = np.array([w[0, j], w[1, j], 0.0])
            a[i, j] = np.degrees(
                np.arctan2(np.linalg.norm(np.cross(wi, wj)), np.dot(wi, wj))
            )
    a2 = np.triu(a, 1)  # 21 unique pairs
    tmd = float(a2.sum() / 21.0)

    # --- TWR ---
    eigmat = s**2  # eigenvalues = singular values squared
    twr_abs = float(eigmat[3:8].sum())  # eigenvalues 4..8 (MATLAB 1-based)
    twr_rel = float(100.0 * twr_abs / eigmat.sum())
    return tmd, twr_abs, twr_rel


def tcrt_width_est(
    signal: npt.NDArray[np.float64],
    rpeak: int,
    qon: int,
    qoff: int,
    threshold: float,
) -> tuple[int, int, int, int, int]:
    """QRS-peak edges at ``threshold``x peak within the QRS (``tcrt_width_est.m``).

    All indices are **1-based** (MATLAB convention, kept internal to the TCRT
    helpers). Returns ``(width, qrwidth, rswidth, start_qrs, end_qrs)``; only
    ``start_qrs``/``end_qrs`` (= ``timeRs``/``timeRe``) are used downstream.
    """
    maxpeak_val = signal[rpeak - 1]
    thresh = threshold * maxpeak_val

    below = np.flatnonzero(signal < thresh) + 1  # 1-based indices below threshold
    below = below[(below >= qon) & (below <= qoff)]  # restrict to QRS window

    dist = rpeak - below
    dist_pos = dist[dist >= 0]  # left of / at rpeak
    dist_neg = dist[dist <= 0]  # right of / at rpeak

    qrwidth = int(dist_pos.min())
    rswidth = int(abs(dist_neg.max()))
    start_qrs = rpeak - qrwidth
    end_qrs = rpeak + rswidth
    return end_qrs - start_qrs, qrwidth, rswidth, start_qrs, end_qrs


def svd_8lead(
    leads8: npt.NDArray[np.float64], cutpt: float, qon: int, qoff: int
) -> tuple[
    npt.NDArray[np.float64],
    npt.NDArray[np.float64],
    npt.NDArray[np.float64],
    npt.NDArray[np.float64],
    int,
    int,
]:
    """Project the 8-lead ECG into its SVD basis (``original/svd_8lead.m``).

    ``leads8`` is ``N x 8`` (columns :data:`_LEADS8`). ``qon``/``qoff`` are
    **1-based** QRS bounds. Returns ``(s1, s2, s3, E3, timeRs, timeRe)`` -- the
    three leading SVD "leads", their 3-D magnitude ``E3``, and the QRS-peak edges
    (1-based) at ``cutpt``x the QRS max of ``E3``.
    """
    _, _, vh = np.linalg.svd(leads8, full_matrices=False)
    # MATLAB-parity: uses raw svd V with NO sign fix; per-column sign cancels in
    # the TCRT cosines (VTm and Sqrs share the columns).
    v = vh.T
    new_x = leads8 @ v
    s1, s2, s3 = new_x[:, 0], new_x[:, 1], new_x[:, 2]
    e3 = np.sqrt(s1**2 + s2**2 + s3**2)

    emax = e3[qon - 1 : qoff].max()
    locs = np.flatnonzero(e3 == emax) + 1  # 1-based; equality search over full E3
    # MATLAB-parity: assumes a unique QRS peak (as MATLAB's scalar arithmetic
    # downstream requires); first match if a tie.
    rpeak = int(locs[0])

    _, _, _, time_rs, time_re = tcrt_width_est(e3, rpeak, qon, qoff, cutpt)
    return s1, s2, s3, e3, time_rs, time_re


def tcrt(
    leads8: npt.NDArray[np.float64],
    q: int,
    s: int,
    tend: int,
    hz: float,
    cutpt: float = 0.7,
) -> tuple[float, float]:
    """Total Cosine R-to-T + its angle (``original/tcrt.m``; Acar et al. 1999).

    ``leads8`` is the median ECG ``N x 8`` (columns :data:`_LEADS8`). ``q``/``s`` and
    ``tend`` are **0-based** fiducials (QRS onset, QRS offset, T offset =
    ``fidpts(1/3/4)``).
    ``cutpt`` (fraction of E3 max defining the QRS-peak window) is the hardcoded
    ``0.7`` from ``VCG_Morphology.m``. Returns ``(TCRT, TCRT_angle_deg)``.
    """
    qon, qoff, toff = q + 1, s + 1, tend + 1  # 1-based (MATLAB internal convention)

    s1, s2, s3, e3, time_rs, time_re = svd_8lead(leads8, cutpt, qon, qoff)
    sxyz = np.column_stack([s1, s2, s3])
    sqrs = sxyz[qon - 1 : qoff]  # rows qon..qoff (1-based inclusive)

    # MATLAB-parity: rebase timeRs/timeRe to Sqrs by subtracting qon WITHOUT +1 --
    # a deliberate off-by-one in the original; do not "correct" it.
    time_rs = time_rs - qon
    time_re = time_re - qon

    # T-vector peak (eT1): start 80 ms after QRS end to dodge annotation issues.
    off = int(matlab_round(80.0 / (1000.0 / hz)))
    lo = qoff + off  # 1-based
    te3 = e3[lo - 1 : toff]  # window qoff+off .. toff (1-based inclusive)
    local = np.flatnonzero(te3 == te3.max())  # 0-based within te3
    tm = (int(local[0]) + 1) + lo - 1  # 1-based absolute; first tie wins
    vtm = np.array([s1[tm - 1], s2[tm - 1], s3[tm - 1]])

    vals = []
    for i in range(time_rs, time_re + 1):  # 1-based index into sqrs
        v2 = sqrs[i - 1]
        vals.append(float(np.dot(vtm, v2) / (np.linalg.norm(vtm) * np.linalg.norm(v2))))
    tcrt_val = float(np.mean(vals))
    angle = float(np.degrees(np.arccos(tcrt_val)))
    return tcrt_val, angle


@dataclass(frozen=True)
class VCGMorphology:
    """The 42 VCG-loop morphology metrics of a median beat (``labels()`` order)."""

    TCRT: float
    TCRT_angle: float
    tloop_residual: float
    tloop_rmse: float
    tloop_roundness: float
    tloop_area: float
    tloop_perimeter: float
    qrsloop_residual: float
    qrsloop_rmse: float
    qrsloop_roundness: float
    qrsloop_area: float
    qrsloop_perimeter: float
    qrs_S1: float
    qrs_S2: float
    qrs_S3: float
    t_S1: float
    t_S2: float
    t_S3: float
    qrs_var_s1_total: float
    qrs_var_s2_total: float
    qrs_var_s3_total: float
    t_var_s1_total: float
    t_var_s2_total: float
    t_var_s3_total: float
    qrs_loop_normal: npt.NDArray[np.float64]
    qrs_loop_plane_az: float
    qrs_loop_plane_el: float
    t_loop_normal: npt.NDArray[np.float64]
    t_loop_plane_az: float
    t_loop_plane_el: float
    qrst_dihedral_ang: float
    TMD: float
    TWR_abs: float
    TWR_rel: float
    xy_qrs_loop_dir: str
    xy_qrs_signed_area: float
    xz_qrs_loop_dir: str
    xz_qrs_signed_area: float
    zy_qrs_loop_dir: str
    zy_qrs_signed_area: float
    best_qrs_loop_dir: str
    best_qrs_signed_area: float

    @classmethod
    def from_beats(cls, ecg: ECG12, vcg: VCG, beats: Beats) -> VCGMorphology:
        """Compute all 42 metrics (``VCG_Morphology`` constructor).

        ``ecg``/``vcg`` are the median 12-lead ECG and median VCG; ``beats`` a
        single-beat :class:`Beats` (0-based fiducials). If any fiducial is NaN,
        returns :meth:`allnan` (mirrors the ``allnan()`` error fallback).
        """
        if np.isnan(beats.beatmatrix()).any():
            return cls.allnan()

        # MATLAB-parity: fidpts = beatmatrix() = [Qon Rpk Qoff Toff]; the 4th
        # element is Tend (T offset), NOT the T peak. The T-peak fiducial (beats.T)
        # is unused by VCG_Morphology.
        q = int(beats.Q.item())
        s = int(beats.S.item())
        tend = int(beats.Tend.item())

        leads8 = np.column_stack([getattr(ecg, name) for name in _LEADS8])

        # TCRT (cutpt 0.7 hardcoded in VCG_Morphology.m, not from Annoparams)
        tcrt_val, tcrt_angle = tcrt(leads8, q, s, tend, ecg.hz)

        # Loop morphology: T loop = X/Y/Z[S:Tend], QRS loop = X/Y/Z[Q:S] (inclusive)
        tp = plane_svd(vcg.X[s : tend + 1], vcg.Y[s : tend + 1], vcg.Z[s : tend + 1])
        qp = plane_svd(vcg.X[q : s + 1], vcg.Y[q : s + 1], vcg.Z[q : s + 1])

        _, qrs_az, qrs_el = xyz2azel(*qp.normal)
        _, t_az, t_el = xyz2azel(*tp.normal)
        dihedral_ang = dihedral(tp.normal, qp.normal)

        tmd, twr_abs, twr_rel = svd_twave(leads8, s, tend)

        # QRS-loop rotation direction over four viewing planes (threshold 0.1)
        qx, qy, qz = vcg.X[q : s + 1], vcg.Y[q : s + 1], vcg.Z[q : s + 1]
        xy_dir, xy_area = loop_rotation_dir(
            qx, qy, qz, [0, 0, -1], [1, 0, 0], [0, -1, 0], 0.1
        )
        xz_dir, xz_area = loop_rotation_dir(
            qx, qy, qz, [0, -1, 0], [1, 0, 0], [0, 0, -1], 0.1
        )
        zy_dir, zy_area = loop_rotation_dir(
            qx, qy, qz, [1, 0, 0], [0, 0, 1], [0, -1, 0], 0.1
        )
        best_dir, best_area = loop_rotation_dir(
            qx, qy, qz, qp.normal, qp.V[:, 0], qp.V[:, 1], 0.1
        )

        return cls(
            TCRT=tcrt_val,
            TCRT_angle=tcrt_angle,
            tloop_residual=tp.residual,
            tloop_rmse=tp.rmse,
            tloop_roundness=tp.roundness,
            tloop_area=tp.area,
            tloop_perimeter=tp.perimeter,
            qrsloop_residual=qp.residual,
            qrsloop_rmse=qp.rmse,
            qrsloop_roundness=qp.roundness,
            qrsloop_area=qp.area,
            qrsloop_perimeter=qp.perimeter,
            qrs_S1=qp.S1,
            qrs_S2=qp.S2,
            qrs_S3=qp.S3,
            t_S1=tp.S1,
            t_S2=tp.S2,
            t_S3=tp.S3,
            qrs_var_s1_total=qp.var_s1,
            qrs_var_s2_total=qp.var_s2,
            qrs_var_s3_total=qp.var_s3,
            t_var_s1_total=tp.var_s1,
            t_var_s2_total=tp.var_s2,
            t_var_s3_total=tp.var_s3,
            qrs_loop_normal=qp.normal,
            qrs_loop_plane_az=qrs_az,
            qrs_loop_plane_el=qrs_el,
            t_loop_normal=tp.normal,
            t_loop_plane_az=t_az,
            t_loop_plane_el=t_el,
            qrst_dihedral_ang=dihedral_ang,
            TMD=tmd,
            TWR_abs=twr_abs,
            TWR_rel=twr_rel,
            xy_qrs_loop_dir=xy_dir,
            xy_qrs_signed_area=xy_area,
            xz_qrs_loop_dir=xz_dir,
            xz_qrs_signed_area=xz_area,
            zy_qrs_loop_dir=zy_dir,
            zy_qrs_signed_area=zy_area,
            best_qrs_loop_dir=best_dir,
            best_qrs_signed_area=best_area,
        )

    @classmethod
    def allnan(cls) -> VCGMorphology:
        """A VCGMorphology with every metric NaN (``VCG_Morphology.allnan``).

        Mirrors MATLAB ``allnan()``: every property (including the loop-normal
        vectors and the string direction fields) is set to NaN as the error
        fallback, so the container stays type-uniform for the batch NaN check.
        """
        return cls(**dict.fromkeys(cls.labels(), float("nan")))  # type: ignore[arg-type]

    @staticmethod
    def labels() -> list[str]:
        """The 42 metric field names in order (``VCG_Morphology.labels``)."""
        return [f.name for f in fields(VCGMorphology)]

    def cells(self) -> list[str]:
        """CSV cells (``VCG_Morphology.cells``).

        The 4 loop-direction fields (:data:`_LOOP_DIR_FIELDS`) pass through as
        text; every numeric field is ``mat2str(x')``-stripped (so even scalars
        render as strings, matching MATLAB).
        """
        return [
            str(getattr(self, n))
            if n in _LOOP_DIR_FIELDS
            else format_cell_numeric(getattr(self, n))
            for n in self.labels()
        ]
