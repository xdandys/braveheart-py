"""Heuristic beat annotator — the first-pass, pure-signal fiducial finder.

Port of ``original/annoMF.m`` and its window-setup wrapper ``autoMFannotate.m``,
plus the wave-boundary primitives ``waveStart2.m``, ``waveStartPk.m``,
``waveEnd2.m``, ``waveEndPk.m`` and the T-end energy method ``energyoff.m``
(Johannesen/Vicente 2016, PLOS ONE 10.1371/journal.pone.0166925). This is the
annotator used for the full multi-beat ECG and for median re-annotation when
``median_reanno_method='Std'``.

All three ``Tendstr`` methods are supported. **Energy** (the default): the T-peak
is the arg-max of the VM signal in the search window and Tend comes from
:func:`energyoff` (built on the already-ported :func:`~braveheart.math.deriv5`).
**Tangent** / **Baseline** (``findTGauss``→``findT``→``waveEnd`` + a nonlinear
generalized-Gaussian fit): :func:`find_t_gauss` fits the T-wave with
:func:`scipy.optimize.fmin` (Nelder-Mead, the ``fminsearch`` equivalent) and takes
Tend where the inflection-point tangent crosses the fitted baseline (Tangent) or
where the signal itself returns to that baseline (Baseline). Because the optimizer
is not bit-identical to MATLAB ``fminsearch``, the Tangent/Baseline fiducials match
the golden within a small window (``|Δ| ≤ 1 sample``), not exactly — see
:func:`find_t_gauss`.

Index convention (matching the Stage-3/Stage-4 pure-array layer): every function
works in and returns **0-based** sample indices. The MATLAB goldens are 1-based;
the tests bridge with ``+1``. (Contrast :mod:`braveheart.annotate.nnet`, which
returns 1-based indices — do not copy that here.) The universal MATLAB
reconversion ``abs = local + start - 1`` becomes, for a 0-based slice
``sig[a:b+1]`` yielding 0-based ``loc``, simply ``abs = a + loc``.

Validated against ``func_goldens_stage4.mat`` (Energy) and
``func_goldens_stage10a.mat`` (Tangent/Baseline) — example1 Kors VM, 500 Hz: the
end-to-end :func:`automf_annotate` fiducials (Q/QRS/S/T/Tend) and every wave
primitive (+ :func:`energyoff` / :func:`find_t` / :func:`wave_end` /
:func:`find_t_gauss`) reproduce the MATLAB indices **exactly** (`max|Δ| = 0`).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt
from scipy.optimize import fmin

from braveheart.math.derivatives import deriv2nd5, deriv5
from braveheart.math.rounding import matlab_round
from braveheart.math.sgolay import matlab_polyfit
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


def _argmax_matlab(a: npt.NDArray[np.float64]) -> int:
    """MATLAB ``[~, i] = max(a)`` index: NaN-ignoring, ``0`` on an all-NaN slice.

    ``np.nanargmax`` raises ``ValueError`` on an all-NaN window; MATLAB ``max``
    returns index 1 (0-based ``0``) with a NaN value, letting the caller's downstream
    threshold loop degrade to the empty/``None`` result. Degenerate/noisy beats hand
    these primitives all-NaN derivative windows (NaN edges from ``deriv5``).
    """
    # MATLAB-parity: mirror max()'s first-index-on-all-NaN; do not change without
    # re-running the golden.
    return 0 if np.all(np.isnan(a)) else int(np.nanargmax(a))


def _argmin_matlab(a: npt.NDArray[np.float64]) -> int:
    """MATLAB ``[~, i] = min(a)`` index: NaN-ignoring, ``0`` on an all-NaN slice."""
    # MATLAB-parity: see :func:`_argmax_matlab`.
    return 0 if np.all(np.isnan(a)) else int(np.nanargmin(a))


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
    x = startw + _argmax_matlab(np.abs(fsprime[startw : endw + 1]))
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
    x = startw + _argmax_matlab(-fsprime[startw : endw + 1])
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
    # A flat energy window (emax == emin) gives a benign 0/0 -> NaN, handled
    # downstream; silence the RuntimeWarning. Result matches MATLAB.
    with np.errstate(invalid="ignore", divide="ignore"):
        energy_normal = (energy - emin) / (emax - emin)
    derivative_energy = deriv5(energy_normal, "T")

    n_min = len(idxmin)
    new_toff = np.zeros(n_min, dtype=int)
    j = 1  # 1-based: previous minimum (or window start)
    for i in range(1, n_min + 1):
        toff2 = idxmin[i - 1]
        # steepest negative slope between the previous minimum and this one
        toff1 = j + _argmin_matlab(fspl[j - 1 : toff2])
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


def wave_end(fsprime: npt.NDArray[np.float64], pk: int, endw: int) -> int | None:
    """Wave end via a Laguna-style derivative threshold (standalone ``waveEnd.m``).

    Distinct from :func:`wave_end2`/:func:`wave_end_pk` (which locate the QRS/S
    offset): this one seeds the T-end for the Tangent/Baseline path. Starting at the
    steepest-slope location in ``[pk, endw]``, it returns the *first* point where
    ``|fsprime|`` drops below ``dmax/k`` for a threshold ``k`` that loosens
    (50, 25, …) until a point is found, else ``None``. 0-based; NaN-aware to skip the
    ``deriv5`` edge NaNs, matching MATLAB ``max`` / ``find``.
    """
    seg = np.abs(fsprime[pk : endw + 1])
    dmax = np.nanmax(seg)
    x = pk + _argmax_matlab(seg)  # abs = pk + local (0-based)
    k = 50.0
    while k > 1.25:
        below = np.flatnonzero(np.abs(fsprime[x : endw + 1]) / dmax < 1.0 / k)
        if below.size:
            return x + int(below[0])  # find(..., 1)
        k /= 2.0
    return None


def find_t(
    fs: npt.NDArray[np.float64],
    fsprime: npt.NDArray[np.float64],
    fspp: npt.NDArray[np.float64],
    baseline: npt.NDArray[np.float64],
    startw: int,
    endw: int,
) -> tuple[int | None, int | None]:
    """Find the T-wave peak and a rough T-end seed (``findT.m``).

    The T-peak is the tallest positive peak of ``fs - baseline`` in ``[startw,
    endw]`` (MATLAB ``findpeaks(..., 'SortStr', 'descend')`` → ``peaks(1)``); the
    rough T-end is :func:`wave_end` on ``fsprime``. Returns 0-based
    ``(t_peak, t_end)``. ``fspp`` is accepted for signature fidelity but unused (in
    ``findT.m`` it only feeds an unused concavity variable).

    Returns ``(None, None)`` when no peak is found. MATLAB-parity: ``findT.m``
    errors on ``peaks(1)`` in that case; the upstream ``try/catch`` in the caller
    maps the failure to NaN, so we surface it as ``None`` (untested by the clean
    golden — no change without a golden that hits it).
    """
    fsc = fs[startw : endw + 1] - baseline[startw : endw + 1]
    _, locs = findpeaks(fsc, sort_str="descend", one_based=False)
    if not locs.size:
        return None, None  # MATLAB-parity: no T peak (see docstring)
    t = startw + int(locs[0])  # tallest peak; ties -> lowest index (stable descend)
    off = wave_end(fsprime, t, endw)
    return t, off


def _gauss_model(
    x_minus_t: npt.NDArray[np.float64], f: npt.NDArray[np.float64]
) -> npt.NDArray[np.float64]:
    """Generalized (super-)Gaussian ``a * exp(-((x-T)/f3^2)^b)`` (``f = [a, b, f3]``).

    The effective width is ``f3^2`` (always squared → non-negative), matching
    ``findTGauss.m``/``waveFitGauss.m``.
    """
    # MATLAB-parity: MATLAB evaluates 0^(negative exponent) -> Inf -> exp(-Inf) -> 0
    # silently while fminsearch probes; numpy warns. Suppress to match (the Inf/NaN
    # simply yields a large residual the optimizer walks away from).
    with np.errstate(divide="ignore", invalid="ignore"):
        model: npt.NDArray[np.float64] = f[0] * np.exp(
            -((x_minus_t / f[2] ** 2) ** f[1])
        )
    return model


def _wave_fit_gauss(
    fs: npt.NDArray[np.float64],
    baseline: npt.NDArray[np.float64],
    peak: int,
    endw: int,
) -> npt.NDArray[np.float64]:
    """Fit a generalized Gaussian to the T-wave via Nelder-Mead (``waveFitGauss.m``).

    Fits ``fs - baseline`` over ``[peak, endw]`` with the :func:`_gauss_model`,
    returning the parameter vector ``[a, b, f3]`` (effective width ``f3^2``).
    """
    # MATLAB-parity: MATLAB fminsearch (Nelder-Mead). scipy.optimize.fmin uses the
    # same Lagarias et al. simplex (5% / 0.00025 perturbation) and default
    # tolerances (xatol=fatol=1e-4, maxiter=maxfun=200*N), so the fit is near-exact
    # but NOT bit-identical -- do not tighten the Tangent/Baseline golden tolerance
    # to 0. The starting f3 uses the absolute (0-based) peak; MATLAB uses its 1-based
    # index, a 1-unit difference in an initial guess that convergence washes out.
    xx = np.arange(0, endw - peak + 1, dtype=float)  # x - peak (0-based)
    y = fs[peak : endw + 1] - baseline[peak : endw + 1]
    y0 = fs[peak] - baseline[peak]
    s0 = np.sqrt((peak - len(xx)) / 2.0)  # real in practice (peak >> window length)

    def fun(a: npt.NDArray[np.float64]) -> float:
        return float(np.sqrt(np.sum((y - _gauss_model(xx, a)) ** 2)))

    n = 3
    fit: npt.NDArray[np.float64] = fmin(
        fun,
        np.array([y0, 2.0, s0]),
        xtol=1e-4,
        ftol=1e-4,
        maxiter=200 * n,
        maxfun=200 * n,
        disp=False,
    )
    return fit


def _baseline_tangent_intersect(
    t: int,
    f: npt.NDArray[np.float64],
    m: npt.NDArray[np.float64],
    baseline: npt.NDArray[np.float64],
) -> int:
    """Where the fitted Gaussian's inflection-point tangent meets the linear baseline.

    ``baselineTangentIntersect`` in ``findTGauss.m``. ``f = [a, b, f3]`` is the fit
    (width ``f3^2``); ``m = [slope, intercept]`` is the ``polyfit`` baseline. All
    coordinates are 0-based sample indices, so the returned crossing is 0-based.
    """
    a = f[0]
    b = f[1]
    sigma = f[2] ** 2
    xt = t + sigma * ((b - 1) / b) ** (1.0 / b)  # inflection (steepest-descent) x
    mt = -a / sigma * (b - 1) ** (1 - 1.0 / b) * b ** (1.0 / b) * np.exp(1.0 / b - 1)
    # MATLAB-parity: round-half-away-from-zero for the baseline index and the result
    yt = a * np.exp(1.0 / b - 1) + baseline[int(matlab_round(xt))]
    off = matlab_round((yt / mt - m[1] / mt - xt) / (m[0] / mt - 1))
    return int(off)


def _baseline_signal_intersect(
    fs: npt.NDArray[np.float64],
    baseline: npt.NDArray[np.float64],
    off1: int,
    endw: int,
) -> int | None:
    """Walk forward from ``off1`` to the first signal/baseline sign flip.

    ``baselineSignalIntersect`` in ``findTGauss.m`` — the Baseline method's T-end.
    Returns 0-based, or ``None`` if the signal never crosses back (MATLAB returns
    ``[]`` → NaN).
    """
    s = np.sign(fs[off1] - baseline[off1])
    idx = np.flatnonzero(np.sign(fs[off1 : endw + 1] - baseline[off1 : endw + 1]) != s)
    if idx.size:
        return off1 + int(idx[0])  # find(..., 1)
    return None


def find_t_gauss(
    fs: npt.NDArray[np.float64],
    fsprime: npt.NDArray[np.float64],
    fspp: npt.NDArray[np.float64],
    baseline_est: npt.NDArray[np.float64],
    startw: int,
    endw: int,
    tendstr: str,
) -> tuple[int | None, int | None]:
    """T-peak + T-end via the generalized-Gaussian fit (``findTGauss.m``).

    Two-pass fit: (1) seed the T-end with :func:`find_t`/:func:`wave_end`, fit a
    linear baseline over ``[off1, endw]`` and a Gaussian over ``[T, endw]``, take a
    first tangent crossing ``off2``; (2) subtract the Gaussian, refit the baseline
    over ``[off2, endw]``, refit the Gaussian, take the final tangent crossing.
    ``tendstr='tangent'`` returns that crossing; ``'baseline'`` walks forward from it
    to where the signal meets the fitted baseline (:func:`_baseline_signal_intersect`).

    Returns 0-based ``(t_peak, t_end)``. Mirrors ``findTGauss.m``'s
    ``try … catch return`` guards: if any polyfit / fit / intersect fails (or the
    T-end seed is missing), returns ``(t_peak, None)`` and the caller maps ``None``
    to NaN. **Not bit-exact** vs MATLAB — see :func:`_wave_fit_gauss`.
    """
    baseline = np.asarray(baseline_est, dtype=float).copy()  # copy-on-write (MATLAB)
    t, off1 = find_t(fs, fsprime, fspp, baseline_est, startw, endw)
    if t is None:
        return None, None  # ~any(T) -> return
    if off1 is None:
        return t, None  # MATLAB: polyfit over empty (off1:endw) -> catch -> return

    xt = np.arange(t, endw + 1, dtype=float)  # 0-based absolute indices

    # ---- pass 1: linear baseline from the rough T-end, first Gaussian + tangent ----
    try:
        x1 = np.arange(off1, endw + 1, dtype=float)
        m1 = matlab_polyfit(x1, fs[off1 : endw + 1], 1)
    except Exception:
        return t, None
    baseline[t : endw + 1] = m1[0] * xt + m1[1]
    try:
        f1 = _wave_fit_gauss(fs, baseline, t, endw)
    except Exception:
        return t, None
    try:
        off2 = _baseline_tangent_intersect(t, f1, m1, baseline)
    except Exception:
        return t, None

    # ---- pass 2: subtract the Gaussian, refit baseline + Gaussian, final tangent ----
    x2 = np.arange(off2, endw + 1)
    yhat1 = _gauss_model(x2.astype(float) - t, f1)
    try:
        m2 = matlab_polyfit(x2.astype(float), fs[off2 : endw + 1] - yhat1, 1)
    except Exception:
        return t, None
    baseline[t : endw + 1] = m2[0] * xt + m2[1]
    f2 = _wave_fit_gauss(fs, baseline, t, endw)  # not guarded in MATLAB
    try:
        off_tan = _baseline_tangent_intersect(t, f2, m2, baseline)
    except Exception:
        return t, None

    if tendstr.lower() == "tangent":
        return t, off_tan
    # 'baseline'
    return t, _baseline_signal_intersect(fs, baseline, off_tan, endw)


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
    offset) framing the T-search window. ``tendstr`` selects the Tend method
    (``'Energy'`` | ``'Tangent'`` | ``'Baseline'``). Returns the fiducials over the
    beats that survive width-estimation removal and the edge-of-signal trim (see
    :class:`HeuristicAnnotation`).
    """
    method = tendstr.lower()
    if method not in ("energy", "tangent", "baseline"):
        raise ValueError(
            f"annomf: Tendstr must be 'Energy', 'Tangent', or 'Baseline', "
            f"got {tendstr!r}"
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
    baseline_est = np.zeros(n)  # findTGauss seed (annoMF.m: zeros(N,1))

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

        tt: int | None
        if method == "energy":
            # T-peak is the window arg-max; Tend via the cumulative-energy method
            tt = tstartw + int(
                np.argmax(fs[tstartw : tendw + 1])
            )  # MATLAB-parity: first tie
            ttoff = energyoff(fs, fsprime, tt, tendw, r, rrint)
        else:  # 'tangent' | 'baseline' — generalized-Gaussian fit
            tt, ttoff = find_t_gauss(
                fs, fsprime, fspp, baseline_est, tstartw, tendw, method
            )

        q_out[j - 1] = s
        newqrs[j - 1] = r
        s_out[j - 1] = e
        t_out[j - 1] = np.nan if tt is None else tt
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
