"""``Beats`` — the beat-annotation container (``original/Beats.m``).

A ``Beats`` instance is an annotation of a :class:`~braveheart.core.vcg.VCG`:
parallel arrays of the fiducial sample indices (``Q``, ``QRS`` = R-peak, ``S``,
``T`` = T-peak, ``Tend``) plus the per-beat ``outlier``/``pvc`` flags and the
removed-beat bookkeeping. Nothing about the VCG signal itself is stored.

Construction dispatches (:meth:`annotate`) to the Stage-4 annotators — the
heuristic :func:`~braveheart.annotate.automf_annotate` for the multi-beat rhythm
(and ``median_reanno_method='Std'``), or :func:`~braveheart.annotate.nnet` (V2)
for a single median beat. The selection/edit methods wrap the other Stage-4
pure functions: :meth:`medianloc` (:func:`~braveheart.annotate.com_or_rpeak` +
:func:`~braveheart.annotate.medianloc`), :meth:`find_pvcs`
(:func:`~braveheart.annotate.pvc_stats`, 2-of-3-lead vote), :meth:`find_outliers`
(:func:`~braveheart.annotate.find_outliers`, ``row(Q) | row(RT)``).

Index convention: all fiducials are stored **0-based** (consistent with the
Stage-4 ``annotate`` layer). :func:`~braveheart.annotate.nnet` returns 1-based
fiducials, so :meth:`annotate` subtracts 1 on ingest. The MATLAB goldens are
1-based; tests bridge with ``+1``. Value semantics: every edit returns a new
``Beats``. ``septum`` and the V1 net are intentionally not ported.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields, replace
from typing import TYPE_CHECKING

import numpy as np
import numpy.typing as npt

from braveheart.annotate.heuristic import automf_annotate
from braveheart.annotate.median import com_or_rpeak
from braveheart.annotate.median import medianloc as _medianloc
from braveheart.annotate.nnet import nnet_median_annotate_v2
from braveheart.annotate.outliers import find_outliers as _find_outliers
from braveheart.annotate.outliers import pvc_stats
from braveheart.core._export import format_cell_numeric
from braveheart.core.annoparams import Annoparams
from braveheart.math.rounding import matlab_round

if TYPE_CHECKING:
    from braveheart.core.vcg import VCG

# Fields excluded from labels()/cells() (MATLAB Beats.labels).
_LABEL_EXCLUDE = frozenset({"T", "outlier", "pvc", "nnet_flag", "nnet_nan"})

# Exported fields holding sample indices (0-based internally -> lifted +1 on export).
_INDEX_FIELDS = frozenset(
    {
        "Q",
        "QRS",
        "S",
        "Tend",
        "QRS_rem_pvc",
        "QRS_rem_outlier",
        "QRS_rem_manual",
        "QRS_rem_bad",
    }
)


def _empty_int() -> npt.NDArray[np.intp]:
    return np.array([], dtype=np.intp)


def _empty_float() -> npt.NDArray[np.float64]:
    return np.array([], dtype=float)


def _empty_bool() -> npt.NDArray[np.bool_]:
    return np.array([], dtype=bool)


def _farr(x: npt.ArrayLike | None) -> npt.NDArray[np.float64]:
    return _empty_float() if x is None else np.asarray(x, dtype=float).ravel()


@dataclass(frozen=True)
class Beats:
    """Beat annotations of a VCG (``Beats.m``); fiducials stored 0-based."""

    Q: npt.NDArray[np.float64] = field(default_factory=_empty_float)
    QRS: npt.NDArray[np.float64] = field(default_factory=_empty_float)
    S: npt.NDArray[np.float64] = field(default_factory=_empty_float)
    T: npt.NDArray[np.float64] = field(default_factory=_empty_float)
    Tend: npt.NDArray[np.float64] = field(default_factory=_empty_float)
    outlier: npt.NDArray[np.bool_] = field(default_factory=_empty_bool)
    pvc: npt.NDArray[np.bool_] = field(default_factory=_empty_bool)
    nnet_flag: int | None = None
    nnet_nan: int | None = None
    sum_se: float | None = None
    QRS_rem_pvc: npt.NDArray[np.intp] = field(default_factory=_empty_int)
    QRS_rem_outlier: npt.NDArray[np.intp] = field(default_factory=_empty_int)
    QRS_rem_manual: npt.NDArray[np.intp] = field(default_factory=_empty_int)
    QRS_rem_bad: npt.NDArray[np.intp] = field(default_factory=_empty_int)

    def __post_init__(self) -> None:
        for name in ("Q", "QRS", "S", "T", "Tend"):
            object.__setattr__(self, name, _farr(getattr(self, name)))

    # -- constructors ---------------------------------------------------------

    @classmethod
    def from_fiducials(
        cls,
        Q: npt.ArrayLike,  # noqa: N803 - MATLAB names
        QRS: npt.ArrayLike,
        S: npt.ArrayLike,
        T: npt.ArrayLike,
        Tend: npt.ArrayLike,
    ) -> Beats:
        """Direct construction from all five fiducial arrays (``nargin == 5``)."""
        return cls(Q=_farr(Q), QRS=_farr(QRS), S=_farr(S), T=_farr(T), Tend=_farr(Tend))

    @classmethod
    def from_qst(
        cls,
        Q: npt.ArrayLike,  # noqa: N803 - MATLAB names
        QRS: npt.ArrayLike,
        S: npt.ArrayLike,
        Tend: npt.ArrayLike,
    ) -> Beats:
        """Direct construction without a T-peak array (``nargin == 4``)."""
        return cls(Q=_farr(Q), QRS=_farr(QRS), S=_farr(S), Tend=_farr(Tend))

    @classmethod
    def annotate(cls, vcg: VCG, qrs: npt.ArrayLike, aps: Annoparams) -> Beats:
        """Annotate a VCG from its R-peaks (``Beats(vcg, QRS, aps)``).

        Multi-beat rhythm (or ``median_reanno_method='Std'``) → the heuristic
        annotator; a single median beat with ``'NNetV2'`` → the neural net.
        ``qrs`` are 0-based R-peaks.
        """
        hz = vcg.hz
        qrs_in = np.asarray(qrs).astype(int).ravel()

        if qrs_in.size != 1:
            rr = np.diff(qrs_in).astype(float)
            rr = np.append(rr, float(matlab_round(rr.mean())))  # RR(end+1)=round(mean)
            stendsamp: float | npt.NDArray[np.int_] = aps.st_end_samp(rr)
        else:
            stendsamp = aps.STend  # raw percentage for the single-beat Std path

        q = s = t = tend = qrs_out = None
        rem_bad = _empty_int()
        nnet_flag = nnet_nan = None
        sum_se = None

        if aps.median_reanno_method == "Std" or qrs_in.size != 1:
            ann = automf_annotate(
                vcg.VM, qrs_in, aps.qr_samp(hz), vcg.endspikes, aps.rs_samp(hz),
                aps.st_start_samp(hz), stendsamp, aps.Tendstr, bool(aps.autoMF),
                aps.mf_width_samp(hz), aps.autoMF_thresh, int(hz),
            )  # fmt: skip
            q, qrs_out, s, t, tend = ann.q, ann.qrs, ann.s, ann.t, ann.tend
            if qrs_in.size > qrs_out.size and qrs_in.size != 1:
                rem_bad = np.sort(np.setxor1d(qrs_in, qrs_out)).astype(np.intp)

        if aps.median_reanno_method == "NNet" and qrs_in.size == 1:
            raise NotImplementedError(
                "median_reanno_method='NNet' (V1/FSST) is not ported; use 'NNetV2'"
            )

        if aps.median_reanno_method == "NNetV2" and qrs_in.size == 1:
            nn = nnet_median_annotate_v2(vcg.VM, hz)
            q = np.array([nn.Q - 1.0])  # 1-based -> 0-based (nan stays nan)
            s = np.array([nn.S - 1.0])
            t = np.array([nn.T - 1.0])
            tend = np.array([nn.Tend - 1.0])
            qrs_out = qrs_in.astype(float)
            nnet_flag, nnet_nan, sum_se = nn.flag, nn.nan_count, nn.sum_se

        assert q is not None and qrs_out is not None and tend is not None
        tend = np.asarray(tend, dtype=float)
        # overlap fix: a Tend past the next Q is invalid
        for i in range(len(qrs_out) - 1):
            if tend[i] > q[i + 1]:
                tend[i] = np.nan

        return cls(
            Q=_farr(q), QRS=_farr(qrs_out), S=_farr(s), T=_farr(t), Tend=_farr(tend),
            nnet_flag=nnet_flag, nnet_nan=nnet_nan, sum_se=sum_se, QRS_rem_bad=rem_bad,
        )  # fmt: skip

    # -- simple accessors -----------------------------------------------------

    def length(self) -> int:
        """Number of beats (length of QRS)."""
        assert self.QRS is not None
        return int(self.QRS.shape[0])

    def beatmatrix(self) -> npt.NDArray[np.float64]:
        """The ``N x 4`` ``[Q QRS S Tend]`` matrix (``beatmatrix``); 0-based."""
        return np.column_stack([self.Q, self.QRS, self.S, self.Tend])

    def qend(self) -> npt.NDArray[np.float64]:
        """Samples from Q to S inclusive (``qend`` = S-(Q-1); base-independent)."""
        assert self.S is not None and self.Q is not None
        return self.S - self.Q + 1.0

    def qrs_dur(self) -> npt.NDArray[np.float64]:
        """QRS duration ``S − Q`` in samples (``QRSdur``)."""
        assert self.S is not None and self.Q is not None
        return self.S - self.Q

    def rr_int(self) -> npt.NDArray[np.float64]:
        """RR intervals ``diff(QRS)`` in samples (``RRint``)."""
        assert self.QRS is not None
        return np.diff(self.QRS)

    # -- median-beat window ---------------------------------------------------

    def medianloc(
        self, vcg: VCG, aps: Annoparams
    ) -> tuple[
        npt.NDArray[np.int_], npt.NDArray[np.int_], npt.NDArray[np.int_],
        npt.NDArray[np.int_], npt.NDArray[np.int_],
    ]:  # fmt: skip
        """R-aligned median-beat window (``Beats.medianloc``).

        Returns ``(startb, endb, qonb, qoffb, toffb)`` (0-based). ``startb``/
        ``endb`` include the ``shiftq``/``shiftt`` window expansions and feed
        :meth:`~braveheart.core.vcg.VCG.medianbeat` /
        :meth:`~braveheart.core.ecg12.ECG12.medianbeat` directly.
        """
        r = com_or_rpeak(
            self.QRS, vcg.VM, vcg.hz,
            align_flag=aps.align_flag, cov_thresh=aps.cov_thresh,
            cov_mf_samp=aps.cov_mf_samp(vcg.hz),
        )  # fmt: skip
        qonb, toffb, qoffb = _medianloc(self.Q, r, self.S, self.Tend)
        startb = qonb + aps.shiftq_samp(vcg.hz)
        endb = toffb + aps.shiftt_samp(vcg.hz)
        return startb, endb, qonb, qoffb, toffb

    # -- outlier / PVC detection ---------------------------------------------

    def find_outliers(self, vcg: VCG, aps: Annoparams) -> Beats:
        """Flag outlier beats (``Beats.find_outliers``); ``row(Q) | row(RT)``."""
        matrix, _ = _find_outliers(self.beatmatrix(), vcg.VM, aps.modz_cutoff)
        o = matrix[3, :] + matrix[0, :]  # rows RT (4) + QR (1), 0-based
        return replace(self, outlier=(o >= 1))

    def find_pvcs(self, vcg: VCG, aps: Annoparams) -> Beats:
        """Flag PVC beats by a 2-of-3-lead vote (``Beats.find_pvcs``)."""
        r = com_or_rpeak(
            self.QRS, vcg.VM, vcg.hz,
            align_flag=aps.align_flag, cov_thresh=aps.cov_thresh,
            cov_mf_samp=aps.cov_mf_samp(vcg.hz),
        )  # fmt: skip
        bm = np.column_stack([self.Q, r, self.S, self.Tend])
        votes = np.zeros(self.length(), dtype=int)
        for lead in (vcg.X, vcg.Y, vcg.Z):
            votes += pvc_stats(
                aps.pvcthresh, aps.rmse_pvcthresh, aps.keep_pvc, bm, lead
            ).pvc_marker
        pvc = votes >= 2
        return replace(self, pvc=(~pvc if aps.keep_pvc else pvc))

    # -- Tend salvage ---------------------------------------------------------

    def fixTend(self, aps: Annoparams) -> Beats:  # noqa: N802 - MATLAB name
        """Estimate a Tend for beats the annotator failed on (``Beats.fixTend``).

        A beat is "bad" when its Tend is NaN or overlaps the next Q; its Tend is
        set to ``round(S + RR * STend/100)``. The last beat has no forward RR, so
        a bad last beat is deleted (flag ``"bad"``).
        """
        assert self.Tend is not None and self.Q is not None and self.S is not None
        n = self.length()
        tend_nan = np.isnan(self.Tend)
        overlapped = np.zeros(n, dtype=bool)
        overlapped[: n - 1] = self.Tend[: n - 1] > self.Q[1:n]
        bad = tend_nan | overlapped

        rr = self.rr_int()
        endw = aps.STend
        delete_last = bool(bad[n - 1])
        bad_head = bad[: n - 1]

        new_tend = self.Tend.copy()
        new_tend[: n - 1][bad_head] = matlab_round(
            self.S[: n - 1][bad_head] + rr[bad_head] * endw / 100.0
        )
        out = replace(self, Tend=new_tend)
        if delete_last:
            out = out.delete(n - 1, "bad")
        return out

    # -- beat set editing -----------------------------------------------------

    def delete(self, ind: int | npt.ArrayLike, flag: str = "manual") -> Beats:
        """Delete beat(s) at 0-based ``ind`` (``Beats.delete``).

        Never leaves zero beats (restores the pre-deletion arrays if the deletion
        would empty them), but always logs the removed R-peaks into the removal
        list matching ``flag`` (``pvc``/``outlier``/``bad``/else ``manual``).
        """
        idx = np.asarray(ind, dtype=int)
        removed = np.atleast_1d(np.asarray(self.QRS)[idx]).astype(np.intp)

        kw: dict[str, npt.NDArray[np.float64] | npt.NDArray[np.bool_]] = {}
        for name in ("Q", "QRS", "S", "T", "Tend", "outlier", "pvc"):
            arr = getattr(self, name)
            # MATLAB guards each optional array with ~isempty before deleting.
            kw[name] = np.delete(arr, idx) if arr.size else arr

        if kw["Q"].size == 0:
            kw = {}  # restore: deleting all beats is not allowed

        rem_field = {
            "pvc": "QRS_rem_pvc",
            "outlier": "QRS_rem_outlier",
            "bad": "QRS_rem_bad",
        }.get(flag, "QRS_rem_manual")
        merged = np.sort(np.concatenate([getattr(self, rem_field), removed])).astype(
            np.intp
        )
        return replace(self, **kw, **{rem_field: merged})  # type: ignore[arg-type]

    def change(self, ind: int, newbeat: npt.ArrayLike) -> Beats:
        """Overwrite ``[Q QRS S Tend]`` at ``ind`` (``Beats.change``); T untouched."""
        nb = np.asarray(newbeat, dtype=float).ravel()
        if nb.size != 4:
            raise ValueError("newbeat must be 4 points [Q QRS S Tend] (no Tpeak)")
        q, qrs, s, tend = (a.copy() for a in (self.Q, self.QRS, self.S, self.Tend))
        q[ind], qrs[ind], s[ind], tend[ind] = nb
        return replace(self, Q=q, QRS=qrs, S=s, Tend=tend)

    def add(self, newbeat: npt.ArrayLike) -> Beats:
        """Append a beat ``[Q QRS S Tend]`` (``Beats.add``); its T is set to 0."""
        nb = np.asarray(newbeat, dtype=float).ravel()
        if nb.size != 4:
            raise ValueError("newbeat must be 4 points [Q QRS S Tend] (no Tpeak)")
        q = np.append(self.Q, nb[0])
        qrs = np.append(self.QRS, nb[1])
        s = np.append(self.S, nb[2])
        t = np.append(self.T, 0.0)
        tend = np.append(self.Tend, nb[3])
        return replace(self, Q=q, QRS=qrs, S=s, T=t, Tend=tend)

    def shift_q(self, shift: float) -> Beats:
        """Offset every Q by ``shift`` (``shift_q``)."""
        return replace(self, Q=self.Q + shift)

    def shift_r(self, shift: float) -> Beats:
        """Offset every R-peak (QRS) by ``shift`` (``shift_r``)."""
        return replace(self, QRS=self.QRS + shift)

    def shift_s(self, shift: float) -> Beats:
        """Offset every S by ``shift`` (``shift_s``)."""
        return replace(self, S=self.S + shift)

    def shift_t(self, shift: float) -> Beats:
        """Offset every T-peak by ``shift`` (``shift_t``)."""
        return replace(self, T=self.T + shift)

    def shift_tend(self, shift: float) -> Beats:
        """Offset every Tend by ``shift`` (``shift_tend``)."""
        return replace(self, Tend=self.Tend + shift)

    # -- export accessors -----------------------------------------------------

    def labels(self) -> list[str]:
        """Exported field names (``Beats.labels``); excludes T/outlier/pvc/nnet_*."""
        return [f.name for f in fields(self) if f.name not in _LABEL_EXCLUDE]

    def cells(self) -> list[str]:
        """CSV cells (``Beats.cells``): every :meth:`labels` field ``mat2str``-joined.

        # MATLAB-parity: fiducials/removed-R-peak lists are stored 0-based here but
        # exported 1-based (like :meth:`beatmatrix` in ``Annoparams.to_file``), so
        # the index fields are lifted ``+1`` to match MATLAB's cells output; the
        # scalar ``sum_se`` is not an index and passes through unshifted.
        """
        out: list[str] = []
        for name in self.labels():
            value = getattr(self, name)
            if name in _INDEX_FIELDS and value is not None:
                value = np.asarray(value, dtype=float) + 1.0
            out.append(format_cell_numeric(value))
        return out
