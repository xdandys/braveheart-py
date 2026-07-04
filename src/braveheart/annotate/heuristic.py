"""Heuristic beat annotator — the first-pass, pure-signal fiducial finder.

Port of ``original/annoMF.m`` and its window-setup wrapper ``autoMFannotate.m``,
plus the wave-boundary primitives ``waveStart2.m``, ``waveStartPk.m``,
``waveEnd2.m``, ``waveEndPk.m`` and the T-end energy method ``energyoff.m``
(Johannesen/Vicente 2016, PLOS ONE 10.1371/journal.pone.0166925). This is the
annotator used for the full multi-beat ECG and for median re-annotation when
``median_reanno_method='Std'``.

Only the **default** ``Tendstr='Energy'`` path is ported here: the T-peak is the
arg-max of the VM signal in the search window and Tend comes from
:func:`energyoff` (built on the already-ported :func:`~braveheart.math.deriv5`).
The ``'baseline'``/``'tangent'`` path (``findTGauss``→``findT``→``waveFitGauss``,
which needs MATLAB ``fminsearch``) is deferred to a Stage-4b follow-up;
:func:`annomf` raises ``NotImplementedError`` for those methods.

Index convention (matching the Stage-3/Stage-4 pure-array layer): every function
works in and returns **0-based** sample indices. The MATLAB goldens are 1-based;
the tests bridge with ``+1``. (Contrast :mod:`braveheart.annotate.nnet`, which
returns 1-based indices — do not copy that here.) The universal MATLAB
reconversion ``abs = local + start - 1`` becomes, for a 0-based slice
``sig[a:b+1]`` yielding 0-based ``loc``, simply ``abs = a + loc``.

Validated against ``func_goldens_stage4.mat`` (example1 Kors VM, 500 Hz): the
end-to-end :func:`automf_annotate` fiducials (Q/QRS/S/T/Tend) and every wave
primitive + :func:`energyoff` reproduce the MATLAB indices **exactly**.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from braveheart.math.derivatives import deriv2nd5, deriv5
from braveheart.math.rounding import matlab_round
from braveheart.signal.ecgpeaks import qrs_width_est
from braveheart.signal.peaks import findpeaks


@dataclass(frozen=True)
class HeuristicAnnotation:
    """Result of :func:`annomf` / :func:`automf_annotate`.

    ``q``/``qrs``/``s``/``t`` are 0-based sample indices (QRS onset, R-peak, QRS
    offset, T-peak); ``tend`` is the T-wave end (0-based, ``nan`` where the energy
    method failed for a beat). All five arrays share one length — the beats that
    survived width-estimation removal and the edge-of-signal trim.
    """

    q: npt.NDArray[np.int_]
    qrs: npt.NDArray[np.int_]
    s: npt.NDArray[np.int_]
    t: npt.NDArray[np.int_]
    tend: npt.NDArray[np.float64]


def _mmax(*vals: int | None) -> int | None:
    """MATLAB ``max([a b])`` over values that may be empty (``None``).

    Empty operands drop out; all-empty returns ``None``. Sentinel is ``None`` —
    never truthiness — because a legitimate 0-based index can be ``0``.
    """
    present = [v for v in vals if v is not None]
    return max(present) if present else None


def _mmin(*vals: int | None) -> int | None:
    """MATLAB ``min([a b])`` over values that may be empty (``None``)."""
    present = [v for v in vals if v is not None]
    return min(present) if present else None


def wave_start2(
    fsprime: npt.NDArray[np.float64], pk: int, startw: int, endw: int
) -> int | None:
    """QRS onset via a Laguna-style derivative threshold (``waveStart2.m``).

    ``pk`` is the R-peak; the onset is the *last* point in ``[startw, endw]`` where
    ``|fsprime|`` drops below ``dmax/k`` for a threshold ``k`` that loosens
    (50, 25, …) until a point is found. Returns ``None`` if none. NaN-aware
    reductions match MATLAB ``max`` skipping the derivative's NaN edges.
    """
    dmax = np.nanmax(np.abs(fsprime[startw : pk + 1]))
    x = startw + int(np.nanargmax(np.abs(fsprime[startw : endw + 1])))
    k = 50.0
    while k > 1.25:
        below = np.flatnonzero(np.abs(fsprime[startw : x + 1]) / dmax < 1.0 / k)
        if below.size:
            return startw + int(below[-1])  # find(..., 1, 'last')
        k /= 2.0
    return None


def wave_start_pk(
    fs: npt.NDArray[np.float64], fspp: npt.NDArray[np.float64], startw: int, pk: int
) -> int | None:
    """QRS onset via an opposite-concavity peak (``waveStartPk.m``).

    Multiplies the signal by ``sign(fspp[pk])`` so a peak of the product marks a
    bend of the opposite sense (the wave foot); returns the *last* such peak, or
    ``None``.
    """
    if startw > pk:
        return None
    conc = np.sign(fspp[pk])
    _, pc = findpeaks(conc * fs[startw : pk + 1], one_based=False)
    if pc.size:
        return startw + int(pc[-1])
    return None


def wave_end2(
    fsprime: npt.NDArray[np.float64], pk: int, startw: int, endw: int
) -> int | None:
    """QRS offset via the (negative) derivative threshold (``waveEnd2.m``).

    Uses the largest *negative* slope (the S-wave downstroke); the offset is the
    *first* point at/after the steepest-slope location where the negated slope
    recovers above ``dmax/k``. Returns ``None`` if none.
    """
    dmax = np.nanmax(-fsprime[pk : endw + 1])
    x = startw + int(np.nanargmax(-fsprime[startw : endw + 1]))
    k = 50.0
    while k > 1.25:
        above = np.flatnonzero(-fsprime[x : endw + 1] / dmax < 1.0 / k)
        if above.size:
            return x + int(above[0])  # find(..., 1)
        k /= 2.0
    return None


def wave_end_pk(fs: npt.NDArray[np.float64], pk: int, endw: int) -> int | None:
    """QRS offset via the first trough after ``pk`` (``waveEndPk.m``)."""
    if pk > endw:
        return None
    _, pc = findpeaks(-fs[pk : endw + 1], one_based=False)
    if pc.size:
        return pk + int(pc[0])
    return None


def energyoff(
    fs: npt.NDArray[np.float64],
    fsprime: npt.NDArray[np.float64],
    t: int,
    endw: int,
    r: int,
    rr: float,
) -> int | None:
    """T-wave end via the cumulative-energy method (``energyoff.m``).

    Builds a cumulative "energy" curve over ``[t, endw]`` (subtract on falling
    slope, add on rising), tracks its local minima, refines each to the last local
    maximum of the energy-derivative, then picks the winner by the cost
    ``E + 1.5*D`` with ``D = offset / (rr - (t - r))``. Returns the 0-based Tend
    sample, or ``None`` if no candidate.

    Ported working in MATLAB's 1-based window convention internally (arrays indexed
    ``arr[i-1]``); only the final result is offset back to a 0-based absolute index.
    """
    # MATLAB-parity: window-relative 1-based bookkeeping mirrors energyoff.m; do
    # not change without re-running the golden.
    fsl = fs[t : endw + 1]  # fsl(i) == fsl[i-1]
    fspl = fsprime[t : endw + 1]
    nw = endw - t + 1

    energy = np.zeros(nw)
    energy[0] = fs[t]
    idxmin: list[int] = []  # 1-based window positions of energy local minima
    flagmaxima = True
    for i in range(2, nw + 1):
        d = fspl[i - 1]
        if d < 0:  # falling: decreases energy
            energy[i - 1] = energy[i - 2] - fsl[i - 1]
            if flagmaxima:
                idxmin.append(i)
            idxmin[-1] = i  # extend the current falling run to its last sample
            flagmaxima = False
        elif d > 0:  # rising: increases energy
            energy[i - 1] = energy[i - 2] + fsl[i - 1]
            flagmaxima = True
        else:  # flat / NaN derivative: preserve energy
            energy[i - 1] = energy[i - 2]

    emin, emax = energy.min(), energy.max()
    energy_normal = (energy - emin) / (emax - emin)
    derivative_energy = deriv5(energy_normal, "T")

    n_min = len(idxmin)
    new_toff = np.zeros(n_min, dtype=int)
    j = 1  # 1-based: previous minimum (or window start)
    for i in range(1, n_min + 1):
        toff2 = idxmin[i - 1]
        # steepest negative slope between the previous minimum and this one
        toff1 = j + int(np.nanargmin(fspl[j - 1 : toff2]))
        if toff1 > toff2:
            raise AssertionError("energyoff: toff_index1 > toff_index2")
        if toff1 == toff2:
            toff1 -= 1
        cand = derivative_energy[toff1 - 1 : toff2]  # 1-based toff1..toff2 inclusive
        nd = cand.size
        faling = False
        idx_toff = 1  # 1-based position of the chosen local max within `cand`
        for kk in range(2, nd + 1):
            if cand[kk - 2] < cand[kk - 1]:
                faling = False
            if cand[kk - 2] > cand[kk - 1]:
                if not faling:
                    faling = True
                    if cand[kk - 1] > cand[idx_toff - 1]:
                        idx_toff = kk
        if idx_toff == 1:  # no local maximum -> fall back to the energy minimum
            idx_toff = nd
        new_toff[i - 1] = idx_toff + toff1 - 1
        j = idxmin[i - 1]

    if n_min == 0:
        return None

    a = t - r
    y = rr - a
    d_cost = new_toff / y
    e_cost = energy_normal[new_toff - 1]  # 1-based index into energy_normal
    cost = e_cost + 1.5 * d_cost
    best = int(np.argmin(cost))  # first minimum, MATLAB-parity on ties
    return t + int(new_toff[best]) - 1


def annomf(
    signal: npt.ArrayLike,
    qrs: npt.ArrayLike,
    qrs_start: npt.ArrayLike,
    qrs_end: npt.ArrayLike,
    ststart: npt.ArrayLike,
    stend: npt.ArrayLike,
    tendstr: str,
    width_filter: int,
    width_threshold: float,
) -> HeuristicAnnotation:
    """First-pass heuristic annotation of a VM signal (``annoMF.m``).

    ``qrs``/``qrs_start``/``qrs_end`` are 0-based per-beat R-peaks and window
    guardrails; ``ststart``/``stend`` are per-beat sample offsets (from the QRS
    offset) framing the T-search window. Only ``tendstr='Energy'`` is supported.
    Returns the fiducials over the beats that survive width-estimation removal and
    the edge-of-signal trim (see :class:`HeuristicAnnotation`).
    """
    if tendstr.lower() != "energy":
        raise NotImplementedError(
            f"annomf: only Tendstr='Energy' is ported; {tendstr!r} "
            "(baseline/tangent, findTGauss/fminsearch) is a Stage-4b follow-up"
        )

    fs = np.asarray(signal, dtype=float).ravel()
    qrs = np.asarray(qrs).astype(int).ravel()
    qrs_start = np.asarray(qrs_start).astype(int).ravel()
    qrs_end = np.asarray(qrs_end).astype(int).ravel()
    ststart = np.asarray(ststart).astype(int).ravel()
    stend = np.asarray(stend).astype(int).ravel()

    n = fs.size
    fsprime = deriv5(fs, "t")
    fspp = deriv2nd5(fs, "t")

    # median-filter QRS-width estimate; drop beats with no detected edges
    _, _, _, startmed, endmed, removed = qrs_width_est(
        fs, qrs, width_threshold, width_filter
    )
    keep = ~removed
    qrs = qrs[keep]
    qrs_start = qrs_start[keep]
    qrs_end = qrs_end[keep]
    ststart = ststart[keep]
    stend = stend[keep]
    startmed = startmed.astype(int)
    endmed = endmed.astype(int)

    nqrs = qrs.size
    rrint = n / nqrs

    q_out = np.zeros(nqrs)
    s_out = np.zeros(nqrs)
    t_out = np.zeros(nqrs)
    tend_out = np.zeros(nqrs)
    newqrs = qrs.astype(float).copy()

    # MATLAB-parity: 1-based fill/trim pointers (j = next slot, k = left trim);
    # do not change without re-running the golden.
    j = 1
    k = 1
    for i in range(nqrs):
        r = int(qrs[i])
        startw = int(qrs_start[i])
        endw = int(qrs_end[i])

        if endw >= n:  # MATLAB endw > N (1-based)
            break
        if startw < 0:  # MATLAB startw < 1 -> skip, advance left trim
            k += 1
            continue
        if startw > endw:  # empty qrs window
            continue

        ss = int(startmed[i])
        ee = int(endmed[i])
        if ss < startw:
            ss = startw + 1
        if ee > endw:
            ee = endw - 1

        # q-wave wiggle: an earlier positive peak that is really the QRS onset
        qrw = r - startw
        qstart = max(ss - int(matlab_round(qrw / 4)), startw)
        if ss - qstart >= 3:
            _, qp = findpeaks(fs[qstart : ss + 1], one_based=False)
            if qp.size:
                ss = qstart + int(qp[-1])  # pick the last peak

        s1 = wave_start2(fsprime, r, startw, ss)
        s2 = wave_start_pk(fs, fspp, startw, ss)
        s = _mmax(s1, s2)

        # already past the S-wave minimum? then trust the MF edge, else search
        min_s = r + int(np.argmin(fs[r : endw + 1]))
        e: int | None
        if min_s <= ee:
            e = ee
        else:
            e1 = wave_end2(fsprime, r, ee, endw)
            e2 = wave_end_pk(fs, ee, endw)
            e = _mmin(e1, e2)

        if s is None:
            s = startw
        if e is None:
            e = endw

        tstartw = e + int(ststart[i])
        tendw = e + int(stend[i])
        if tendw >= n and nqrs == 1:
            tendw = n - 1
        if tendw >= n:
            break

        # Energy path: T-peak is the window arg-max, Tend via energyoff
        tt = tstartw + int(
            np.argmax(fs[tstartw : tendw + 1])
        )  # MATLAB-parity: first tie
        ttoff = energyoff(fs, fsprime, tt, tendw, r, rrint)

        q_out[j - 1] = s
        newqrs[j - 1] = r
        s_out[j - 1] = e
        t_out[j - 1] = tt
        tend_out[j - 1] = np.nan if ttoff is None else ttoff
        j += 1

    sl = slice(k - 1, j - 1)
    q_out = q_out[sl]
    newqrs = newqrs[sl]
    s_out = s_out[sl]
    t_out = t_out[sl]
    tend_out = tend_out[sl]

    # drop beats pinned to the very start/end of the signal (unreliable)
    if q_out.size and q_out[0] == 0:  # MATLAB Q(1) == 1
        q_out, newqrs, s_out, t_out, tend_out = (
            arr[1:] for arr in (q_out, newqrs, s_out, t_out, tend_out)
        )
    if tend_out.size and tend_out[-1] == n - 1:  # MATLAB Tend(end) == N
        q_out, newqrs, s_out, t_out, tend_out = (
            arr[:-1] for arr in (q_out, newqrs, s_out, t_out, tend_out)
        )

    return HeuristicAnnotation(
        q=q_out.astype(int),
        qrs=newqrs.astype(int),
        s=s_out.astype(int),
        t=t_out.astype(int),
        tend=tend_out,
    )


def automf_annotate(
    signal: npt.ArrayLike,
    qrs: npt.ArrayLike,
    qrsamp: npt.ArrayLike,
    endspikes: npt.ArrayLike | None,
    rssamp: npt.ArrayLike,
    ststartsamp: int,
    stendsamp: npt.ArrayLike,
    tendstr: str,
    auto_mf: bool,
    filter_width: int,
    automf_thresh: float,
    freq: int,
) -> HeuristicAnnotation:
    """Set QRS-complex detection windows, then delegate to :func:`annomf`
    (``autoMFannotate.m``).

    With ``auto_mf`` true the per-beat QRS half-widths come from
    :func:`qrs_width_est` (floored at 60 ms); ``qrs_start``/``qrs_end`` are the
    R-peak ± those widths, snapped just past any pacing spike in ``endspikes``.
    ``qrs``/``endspikes`` are 0-based. ``stendsamp`` is a scalar or per-beat vector
    (T-window end offset, in samples).
    """
    hz = freq
    qrs = np.asarray(qrs).astype(int).ravel()
    nqrs = qrs.size
    ststart = np.full(nqrs, int(ststartsamp), dtype=int)
    stend = np.broadcast_to(np.asarray(stendsamp).ravel(), (nqrs,)).astype(int).copy()

    if auto_mf:
        widths, _, _, _, _, removed = qrs_width_est(
            signal, qrs, automf_thresh, filter_width
        )
        keep = ~removed
        qrs = qrs[keep]
        stend = stend[keep]
        ststart = ststart[keep]
        widths = widths.astype(int).copy()
        min_w = int(matlab_round(60 * hz / 1000))  # enforce a 60 ms minimum width
        widths[widths * 1000.0 / hz < 60] = min_w
        qrsamp = widths
        rssamp = widths
    else:
        qrsamp = np.asarray(qrsamp).ravel()
        rssamp = np.asarray(rssamp).ravel()

    qrs_start = qrs - qrsamp
    qrs_start = np.where(qrs_start < 0, 0, qrs_start).astype(int)

    if endspikes is not None:
        endspikes = np.asarray(endspikes).astype(int).ravel()
        if endspikes.size:
            for i in range(qrs.size):
                # MATLAB-parity: snap start just past the nearest preceding pacing
                # spike; endspikes are 0-based, hence the -1. Untested by the golden
                # (example1 is unpaced) — do not change without a paced golden.
                cond = np.abs(qrs_start[i] - endspikes) < (qrs[i] - qrs_start[i])
                idx = np.flatnonzero(cond)
                if idx.size:
                    qrs_start[i] = endspikes[idx[0]] - 1

    qrs_end = (qrs + rssamp).astype(int)

    return annomf(
        signal,
        qrs,
        qrs_start,
        qrs_end,
        ststart,
        stend,
        tendstr,
        filter_width,
        automf_thresh,
    )
