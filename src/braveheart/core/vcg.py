"""``VCG`` — the vectorcardiogram container (``original/VCG.m``).

Holds the X/Y/Z leads and the derived magnitude ``VM``. Built from an
:class:`~braveheart.core.ecg12.ECG12` via the Kors/Dower transform
(:func:`~braveheart.math.ecgtransform`), and exposes the compute methods the
pipeline drives: R-peak detection (:meth:`peaks`), baseline correction
(:meth:`baseline_shift`), pacing-spike removal (:meth:`remove_pacer_spikes`),
median-beat construction (:meth:`medianbeat`), the inverse transform back to a
12-lead ECG (:meth:`ecg`), and the crop/stretch/mask helpers.

``VM`` invariant: on every *constructor* path ``VM`` is recomputed as
``sqrt(X²+Y²+Z²)`` (MATLAB ``VCG.m`` recomputes it unconditionally). The one
place MATLAB diverges is :meth:`remove_pacer_spikes`, which sets ``VM``
independently of X/Y/Z (each gap-filled separately) — reproduced here by passing
an explicit ``vm`` so the recompute is skipped. Flagged ``# MATLAB-parity``.

Value semantics: every transform returns a **new** ``VCG``. The MUSE-XML file
constructor is deferred to Stage 7.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

import numpy as np
import numpy.typing as npt
from scipy.interpolate import interp1d

from braveheart.core.annoparams import Annoparams
from braveheart.math.curves import medianbeat as _medianbeat
from braveheart.math.interpolate import interp1_spline, stretch_x_query
from braveheart.math.rounding import matlab_round
from braveheart.math.sgolay import sgolay_deriv1
from braveheart.math.transforms import dowermatrix, ecgtransform, korsmatrix
from braveheart.signal.ecgpeaks import findpeaksecg
from braveheart.signal.pacing import pacer_spike_removal

if TYPE_CHECKING:
    from braveheart.core.beats import Beats
    from braveheart.core.ecg12 import ECG12


def _empty_float() -> npt.NDArray[np.float64]:
    return np.array([], dtype=float)


def _lead(x: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """Coerce a VCG lead to float, flattening a column/row vector to 1-D."""
    arr = np.asarray(x, dtype=float)
    if arr.ndim == 2 and 1 in arr.shape:
        arr = arr.ravel()
    return arr


def _fill_linear(x: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
    """MATLAB ``fillmissing(x, 'linear')`` — linear interp over NaNs, extrapolated.

    Interior NaN gaps are linearly interpolated; leading/trailing NaNs are
    linearly extrapolated (MATLAB's default ``EndValues='extrap'`` for the linear
    method). No-op when there are no NaNs.
    """
    mask = np.isnan(x)
    if not mask.any():
        return x
    good = ~mask
    idx = np.arange(x.size, dtype=float)
    f = interp1d(idx[good], x[good], kind="linear", fill_value="extrapolate")
    out = x.copy()
    out[mask] = f(idx[mask])
    return out


def _shift_onelead(
    signal_orig: npt.NDArray[np.float64], qrs: npt.NDArray[np.int_]
) -> npt.NDArray[np.float64]:
    """Baseline-correct one lead (``VCG.m``'s nested ``shift_onelead``).

    Estimates the baseline as the median of the low-slope samples of the
    QRS-spanning segment (slope from a 4th-order Savitzky-Golay derivative,
    threshold = max slope / 50), then subtracts it from the **full** original
    lead.
    """
    # MATLAB-parity: framelen from the full length / peak count, forced odd;
    # derivative via conv(seg, -g[:,1]); do not change without re-running the golden.
    seg = signal_orig[int(qrs[0]) : int(qrs[-1]) + 1]
    n = signal_orig.size
    nqrs = qrs.size
    framelen = int(matlab_round(0.1 * n / nqrs))
    if framelen % 2 == 0:
        framelen += 1
    dx = np.abs(sgolay_deriv1(seg, 4, framelen))
    small = dx.max() / 50.0
    median_shift = float(np.median(seg[dx < small]))
    return signal_orig - median_shift


@dataclass(frozen=True)
class VCG:
    """A vectorcardiogram (``VCG.m``). ``VM`` recomputed unless passed explicitly."""

    hz: float
    units: str
    X: npt.NDArray[np.float64]
    Y: npt.NDArray[np.float64]
    Z: npt.NDArray[np.float64]
    # An empty VM is the "recompute from X/Y/Z" sentinel (the normal path);
    # remove_pacer_spikes/mask/crop pass an explicit VM to preserve it.
    VM: npt.NDArray[np.float64] = field(default_factory=_empty_float)
    endspikes: npt.NDArray[np.intp] | None = None

    def __post_init__(self) -> None:
        x, y, z, vm = _lead(self.X), _lead(self.Y), _lead(self.Z), _lead(self.VM)
        object.__setattr__(self, "X", x)
        object.__setattr__(self, "Y", y)
        object.__setattr__(self, "Z", z)
        if vm.size == 0 and x.size != 0:
            vm = np.sqrt(x**2 + y**2 + z**2)
        object.__setattr__(self, "VM", vm)

    # -- constructors ---------------------------------------------------------

    @classmethod
    def from_ecg(cls, ecg: ECG12, aps: Annoparams) -> VCG:
        """Transform an :class:`ECG12` to a VCG (``VCG(ECG12, Annoparams)``).

        Uses the Kors or Dower matrix per ``aps.transform_matrix_str``; ``VM`` is
        recomputed from the resulting X/Y/Z.
        """
        x, y, z, _vm = ecgtransform(
            ecg.I, ecg.II, ecg.V1, ecg.V2, ecg.V3, ecg.V4, ecg.V5, ecg.V6,
            aps.transform_matrix_str,
        )  # fmt: skip
        return cls(ecg.hz, ecg.units, x, y, z)

    @classmethod
    def from_xyz(
        cls,
        hz: float,
        units: str,
        X: npt.ArrayLike,  # noqa: N803 - MATLAB lead name
        Y: npt.ArrayLike,
        Z: npt.ArrayLike,
        endspikes: npt.NDArray[np.intp] | None = None,
    ) -> VCG:
        """Build directly from X/Y/Z leads (``VCG.m`` ``nargin == 5``)."""
        return cls(hz, units, _lead(X), _lead(Y), _lead(Z), endspikes=endspikes)

    # -- accessors ------------------------------------------------------------

    def length(self) -> int:
        """Number of samples (length of VM)."""
        return int(self.VM.shape[0])

    def sample_time(self) -> float:
        """Milliseconds per sample (``1000/hz``)."""
        return 1000.0 / self.hz

    # -- compute methods ------------------------------------------------------

    def peaks(self, aps: Annoparams) -> npt.NDArray[np.intp]:
        """Detect R peaks on VM (``VCG.peaks`` → ``findpeaksecg``); 0-based."""
        return findpeaksecg(self.VM, aps.maxBPM, self.hz, aps.pkthresh, aps.pkfilter)

    def baseline_shift(self, aps: Annoparams) -> VCG:
        """Baseline-correct each lead (``VCG.baseline_shift``); returns a new VCG."""
        qrs = self.peaks(aps)
        return VCG.from_xyz(
            self.hz,
            self.units,
            _shift_onelead(self.X, qrs),
            _shift_onelead(self.Y, qrs),
            _shift_onelead(self.Z, qrs),
        )

    def remove_pacer_spikes(
        self, qrs: npt.ArrayLike, aps: Annoparams
    ) -> tuple[VCG, VCG]:
        """Blank + gap-fill pacing spikes (``VCG.remove_pacer_spikes``).

        Returns ``(spikeless, self_with_endspikes)``. The VM spike regions are
        blanked to NaN by :func:`~braveheart.signal.pacer_spike_removal`, the same
        positions are NaN'd in X/Y/Z, then all four leads are linearly gap-filled.
        """
        endspikes, vm_nan = pacer_spike_removal(
            self.VM,
            qrs,
            aps.pacer_thresh,
            aps.pacer_spike_width_samp(self.hz),
            aps.pacer_mf_samp(self.hz),
        )
        mask = np.isnan(vm_nan)
        x, y, z = self.X.copy(), self.Y.copy(), self.Z.copy()
        x[mask] = np.nan
        y[mask] = np.nan
        z[mask] = np.nan
        # MATLAB-parity: VM is gap-filled independently of X/Y/Z (not recomputed),
        # so pass it explicitly. Do not change without re-running the golden.
        spikeless = VCG(
            self.hz,
            self.units,
            _fill_linear(x),
            _fill_linear(y),
            _fill_linear(z),
            _fill_linear(vm_nan),
            endspikes,
        )
        return spikeless, replace(self, endspikes=endspikes)

    def find_pacer_spikes(self, qrs: npt.ArrayLike, aps: Annoparams) -> VCG:
        """Record pacing-spike locations without altering the signal."""
        endspikes, _ = pacer_spike_removal(
            self.VM,
            qrs,
            aps.pacer_thresh,
            aps.pacer_spike_width_samp(self.hz),
            aps.pacer_mf_samp(self.hz),
        )
        return replace(self, endspikes=endspikes)

    def ecg(self, transform_matrix: str) -> ECG12:
        """Inverse transform VCG → 12-lead ECG (``VCG.ecg``).

        Uses the Moore-Penrose pseudo-inverse of the transform matrix (MATLAB
        ``pinv(M)``, not ``M\\v``). Rows 0–5 are V1–V6, rows 6–7 are I and II.
        """
        from braveheart.core.ecg12 import ECG12

        m = dowermatrix() if transform_matrix == "Dower" else korsmatrix()
        v = np.vstack([self.X, self.Y, self.Z])
        # MATLAB-parity: pinv(M), not a linear solve. Do not change without golden.
        cols = np.linalg.pinv(m) @ v
        return ECG12.from_leads(
            self.hz, self.units, cols[6], cols[7],
            cols[0], cols[1], cols[2], cols[3], cols[4], cols[5],
        )  # fmt: skip

    def medianbeat(self, startb: npt.ArrayLike, endb: npt.ArrayLike) -> tuple[VCG, VCG]:
        """Per-lead median beat + aligned-beat stack (``VCG.medianbeat``).

        ``startb``/``endb`` are **0-based** window bounds (from
        :meth:`~braveheart.core.beats.Beats.medianloc`), lifted to
        :func:`~braveheart.math.medianbeat`'s 1-based convention internally.
        Returns ``(median VCG, beatsig VCG)``; the ``beatsig`` VCG holds ``N x M``
        stacks in X/Y/Z.
        """
        sb = np.asarray(startb).astype(int).ravel() + 1
        eb = np.asarray(endb).astype(int).ravel() + 1
        mx, sx = _medianbeat(self.X, sb, eb)
        my, sy = _medianbeat(self.Y, sb, eb)
        mz, sz = _medianbeat(self.Z, sb, eb)
        return (
            VCG.from_xyz(self.hz, self.units, mx, my, mz),
            VCG.from_xyz(self.hz, self.units, sx, sy, sz),
        )

    def stretch_x(self, stretch_factor: float) -> VCG:
        """Time-stretch via not-a-knot cubic spline (``VCG.stretch_x``)."""
        query = stretch_x_query(self.X.size, stretch_factor)
        return VCG.from_xyz(
            self.hz,
            self.units,
            interp1_spline(self.X, query),
            interp1_spline(self.Y, query),
            interp1_spline(self.Z, query),
        )

    def stretch_y(self, stretch_factor: float) -> VCG:
        """Amplitude-scale X/Y/Z (``VCG.stretch_y``)."""
        return VCG.from_xyz(
            self.hz,
            self.units,
            self.X * stretch_factor,
            self.Y * stretch_factor,
            self.Z * stretch_factor,
        )

    def crop(self, q: int, tend: int) -> VCG:
        """Crop all leads to the 0-based inclusive window ``[q, tend]`` (``crop``)."""
        s = slice(int(q), int(tend) + 1)
        return VCG(
            self.hz, self.units, self.X[s], self.Y[s], self.Z[s], self.VM[s],
            self.endspikes,
        )  # fmt: skip

    def crop2d(self, q: int, tend: int) -> VCG:
        """Column-crop 2-D ``beatsig`` leads to ``[q, tend]`` (``crop2d``)."""
        s = slice(int(q), int(tend) + 1)
        return VCG(
            self.hz, self.units,
            self.X[:, s], self.Y[:, s], self.Z[:, s], self.VM[:, s],
            self.endspikes,
        )  # fmt: skip

    def mask_pvcs(self, beats: Beats) -> VCG:
        """NaN-blank the span of every PVC beat (``mask_pvcs``); returns a new VCG."""
        return self._mask(np.asarray(beats.pvc, dtype=bool), beats)

    def mask_outliers(self, beats: Beats) -> VCG:
        """NaN-blank the span of every outlier beat (``mask_outliers``)."""
        return self._mask(np.asarray(beats.outlier, dtype=bool), beats)

    def _mask(self, flags: npt.NDArray[np.bool_], beats: Beats) -> VCG:
        x, y, z, vm = self.X.copy(), self.Y.copy(), self.Z.copy(), self.VM.copy()
        q = np.asarray(beats.Q)
        s = np.asarray(beats.S)
        tend = np.asarray(beats.Tend)
        for i in range(len(flags)):
            if not flags[i]:
                continue
            end = s[i] if np.isnan(tend[i]) else tend[i]
            span = slice(int(q[i]), int(end) + 1)  # 0-based inclusive
            for arr in (x, y, z, vm):
                arr[span] = np.nan
        return VCG(self.hz, self.units, x, y, z, vm, self.endspikes)
