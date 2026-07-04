"""``Annoparams`` — the annotation parameter set (``original/Annoparams.m``).

A value object holding the ~55 parameters that drive the whole annotation
algorithm (peak detection, filtering, pacing-spike removal, median-beat
selection, outlier/PVC removal, …), plus the sample-conversion helpers that turn
the millisecond/percentage parameters into sample counts at a given rate, and the
``.anno`` sidecar reader/writer.

The default constructor reproduces the MATLAB ``nargin == 0`` (non-deployed) path:
the hard-coded property defaults. :meth:`from_csv` mirrors the deployed path
(read ``Annoparams.csv``). Field **declaration order matches the CSV**, so the
``.anno`` round-trip and :meth:`labels`/:meth:`values` stay faithful.

Index/rounding note: every ``*_samp`` helper uses MATLAB ``round`` (half away from
zero, via :func:`~braveheart.math.matlab_round`), **not** Python's banker's
rounding, and returns an ``int``. ``shiftq_samp`` is negative by construction;
``st_end_samp`` takes an RR interval already **in samples** (not hz).
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, fields
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

from braveheart.data import preset_path
from braveheart.math.rounding import matlab_round

if TYPE_CHECKING:
    from braveheart.core.beats import Beats

# Parameters stored as strings (everything else is numeric).
_STR_FIELDS = frozenset(
    {
        "wavelet_name_lowpass",
        "wavelet_name_highpass",
        "transform_matrix_str",
        "baseline_flag",
        "origin_flag",
        "align_flag",
        "Tendstr",
        "median_reanno_method",
        "gpu_setting",
    }
)


def _mround_int(x: float) -> int:
    """MATLAB ``round`` (half away from zero) as a Python ``int``."""
    return int(matlab_round(x))


@dataclass
class Annoparams:
    """Annotation parameters (``Annoparams.m``); defaults = the MATLAB defaults."""

    maxBPM: float = 150
    pkthresh: int = 95
    pkfilter: int = 0
    lowpass: int = 1
    highpass: int = 1
    wavelet_level_lowpass: int = 1
    wavelet_level_highpass: int = 10
    wavelet_name_lowpass: str = "sym4"
    wavelet_name_highpass: str = "db4"
    baseline_correct_flag: int = 1
    transform_matrix_str: str = "Kors"
    baseline_flag: str = "zero_baseline"
    origin_flag: str = "zero_origin"
    autoMF: int = 1
    autoMF_thresh: float = 20
    MF_width: float = 40
    QRwidth: float = 100
    RSwidth: float = 100
    STstart: float = 100
    STend: float = 45
    spike_removal: int = 1
    pacer_spike_width: float = 20
    pacer_mf: float = 4
    pacer_thresh: float = 20
    cwt_spike_removal: int = 0
    interpolate: int = 0
    pacer_zcut: float = 65
    pacer_zpk: float = 20
    pacer_maxscale: int = 1
    pacer_spike_num: int = 2
    align_flag: str = "CoV"
    cov_mf: float = 40
    cov_thresh: float = 30
    shiftq: float = -40
    shiftt: float = 60
    Tendstr: str = "Energy"
    median_reanno_method: str = "NNetV2"
    outlier_removal: int = 1
    modz_cutoff: float = 4
    pvc_removal: int = 1
    pvcthresh: float = 0.95
    rmse_pvcthresh: float = 0.1
    keep_pvc: int = 0
    blanking_window_q: float = 0
    blanking_window_t: float = 20
    debug: int = 0
    gpu_setting: str = "cpu"

    # -- construction from the packaged / a user CSV --------------------------

    @classmethod
    def from_csv(cls, path: str | Path | None = None) -> Annoparams:
        """Load parameters from a 2-column ``name,value`` CSV (``Annoparams.csv``).

        Unknown rows are ignored; missing parameters keep their default. Numeric
        values are coerced to ``int`` when integral, else ``float``; string
        parameters are taken verbatim except the two wavelet names, which are
        lower-cased so they match the pywt wavelet registry (the packaged CSV
        ships ``Sym4``; MATLAB's own default is ``sym4``).
        """
        if path is None:
            src = preset_path("Annoparams.csv")
            rows = src.read_text().splitlines()
        else:
            rows = Path(path).read_text().splitlines()

        known = {f.name for f in fields(cls)}
        values: dict[str, Any] = {}
        for name, value in csv.reader(rows):
            key = name.strip()
            if key not in known:
                continue
            raw = value.strip()
            if key in _STR_FIELDS:
                values[key] = raw.lower() if key.startswith("wavelet_name") else raw
            else:
                num = float(raw)
                values[key] = int(num) if num.is_integer() else num
        return cls(**values)

    # -- sample-conversion helpers (MATLAB round, half away from zero) --------

    def qr_samp(self, hz: float) -> int:
        """QR search half-window in samples (``QRsamp`` = round(QRwidth*hz/1000))."""
        return _mround_int(self.QRwidth * hz / 1000.0)

    def rs_samp(self, hz: float) -> int:
        """RS search half-window in samples (``RSsamp``)."""
        return _mround_int(self.RSwidth * hz / 1000.0)

    def st_start_samp(self, hz: float) -> int:
        """Qoff→T-search-start gap in samples (``STstartsamp``)."""
        return _mround_int(self.STstart * hz / 1000.0)

    def st_end_samp(self, rr: float | np.ndarray) -> int | np.ndarray:
        """T-search-end offset in samples (``STendsamp`` = round(0.01*STend*RR)).

        ``rr`` is an RR interval **already in samples** (scalar or per-beat
        vector); no ``hz``/1000 conversion — ``STend`` is a percentage of RR.
        """
        out = matlab_round(0.01 * self.STend * np.asarray(rr, dtype=float))
        return out.astype(int) if out.ndim else int(out)

    def mf_width_samp(self, hz: float) -> int:
        """Median-filter length in samples (``MF_width_samp``)."""
        return _mround_int(self.MF_width * hz / 1000.0)

    def pacer_spike_width_samp(self, hz: float) -> int:
        """Max pacing-spike width in samples (``pacer_spike_width_samp``)."""
        return _mround_int(self.pacer_spike_width * hz / 1000.0)

    def pacer_mf_samp(self, hz: float) -> int:
        """Pacing-spike median-filter length in samples (``pacer_mf_samp``)."""
        return _mround_int(self.pacer_mf * hz / 1000.0)

    def cov_mf_samp(self, hz: float) -> int:
        """Center-of-voltage median-filter length in samples (``cov_mf_samp``)."""
        return _mround_int(self.cov_mf * hz / 1000.0)

    def shiftq_samp(self, hz: float) -> int:
        """Q-window expansion in samples (``shiftq_samp``); negative by default."""
        return _mround_int(self.shiftq * hz / 1000.0)

    def shiftt_samp(self, hz: float) -> int:
        """T-window expansion in samples (``shiftt_samp``)."""
        return _mround_int(self.shiftt * hz / 1000.0)

    # -- .anno sidecar I/O ----------------------------------------------------

    @classmethod
    def from_file(cls, path: str | Path) -> tuple[Annoparams, Beats | None]:
        """Read an ``.anno`` sidecar → ``(Annoparams, Beats | None)``.

        The file is N leading fiducial rows (4 numeric columns ``Q, R, S, Tend``)
        stacked above the ``name, value`` parameter rows (``Annoparams.m``'s
        ``nargin == 1`` path). The split is the first row whose first column is
        non-numeric. Fiducial rows are stored 1-based on disk (MATLAB); the
        returned :class:`~braveheart.core.beats.Beats` is converted to 0-based.
        """
        from braveheart.core.beats import Beats

        rows = list(csv.reader(Path(path).read_text().splitlines()))
        known = {f.name for f in fields(cls)}

        fidpts: list[list[float]] = []
        split = 0
        for split, row in enumerate(rows):  # noqa: B007 - split used after loop
            first = row[0].strip() if row else ""
            try:
                float(first)
            except ValueError:
                break
            fidpts.append([float(c) for c in row[:4]])

        values: dict[str, Any] = {}
        for row in rows[split:]:
            if not row:
                continue
            key = row[0].strip()
            if key not in known:
                continue
            raw = row[1].strip()
            if key in _STR_FIELDS:
                values[key] = raw.lower() if key.startswith("wavelet_name") else raw
            else:
                num = float(raw)
                values[key] = int(num) if num.is_integer() else num

        aps = cls(**values)
        beats: Beats | None = None
        if fidpts:
            arr = np.asarray(fidpts, dtype=float) - 1.0  # 1-based on disk -> 0-based
            beats = Beats.from_qst(arr[:, 0], arr[:, 1], arr[:, 2], arr[:, 3])
        return aps, beats

    def to_file(self, path: str | Path, beats: Beats | None = None) -> None:
        """Write an ``.anno`` sidecar (``Annoparams.m``'s ``to_file``).

        When ``beats`` is given, its ``beatmatrix`` (converted back to 1-based) is
        written as the leading fiducial rows, above the ``name, value, ' ', ' '``
        parameter rows.
        """
        with Path(path).open("w", newline="") as fh:
            writer = csv.writer(fh)
            if beats is not None:
                bm = beats.beatmatrix() + 1.0  # 0-based -> 1-based on disk
                for r in bm:
                    writer.writerow(list(r))
            for name, value in zip(self.labels(), self.values(), strict=True):
                writer.writerow([name, value, " ", " "])

    # -- export accessors -----------------------------------------------------

    def labels(self) -> list[str]:
        """Parameter names, in declaration order (``labels``)."""
        return [f.name for f in fields(self)]

    def values(self) -> list[Any]:
        """Parameter values, in declaration order (``values``)."""
        return [getattr(self, f.name) for f in fields(self)]

    def cells(self) -> list[Any]:
        """Alias of :meth:`values` (MATLAB ``cells``)."""
        return self.values()
