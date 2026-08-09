"""NNetV2 median-beat annotation — the default re-annotation path.

Turns a VM median beat into the fiducial points Q, S (= QRS onset/offset),
T (peak) and Tend via the exported ``MedianAnnoNetV2`` network:

    resample→500 Hz → butter(4, 100 Hz) LPF (filtfilt) → z-score → ONNX net →
    softmax scores → 4-state Viterbi decode → fiducial extraction → T-peak search.

Inference is ONNX Runtime only (no PyTorch). The net emits float32, so ``scores``
match the MATLAB reference to ~1e-6 rather than machine precision.

V1 (``MedianAnnoNet``, FSST) is intentionally not ported — V2 is the only shipped
net.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from importlib.resources import as_file

import numpy as np
import numpy.typing as npt
import onnxruntime as ort
from scipy.signal import butter, filtfilt

from braveheart.data import net_path
from braveheart.math.curves import resamp_loc
from braveheart.signal.resample import resample


@dataclass(frozen=True)
class NNetV2Annotation:
    """Result of :func:`nnet_median_annotate_v2`.

    ``Q, S, T, Tend`` are 1-based fiducial indices into the *original* (input)
    signal — Q/S are the QRS onset/offset, T the T-wave peak, Tend the T-wave
    end; any not found is ``nan``. ``flag`` is 1 when Viterbi decoding had to
    override the raw argmax path (a confidence signal); ``nan_count`` counts
    missing fiducials. ``sum_se`` is the summed Shannon entropy of the scores (a
    quality metric). ``scores`` is the ``(3, T)`` softmax (Other/QRS/T);
    ``signal_filt``/``sig_norm`` are the 500 Hz filtered and z-scored signals fed
    to the net (retained for validation and downstream use).
    """

    Q: float
    S: float
    T: float
    Tend: float
    flag: int
    nan_count: int
    sum_se: float
    scores: npt.NDArray[np.float64]
    signal_filt: npt.NDArray[np.float64]
    sig_norm: npt.NDArray[np.float64]


# Hidden-state → emitted-class map: pre(0)/QRS(1)/T(2)/post(3); pre and post
# both emit class 0 (baseline before / after the QRST complex).
_EMIT_CLASS: tuple[int, ...] = (0, 1, 2, 0)


def viterbi_decode(probs: npt.ArrayLike) -> tuple[npt.NDArray[np.int_], bool]:
    """Clean up per-sample class probabilities with a left-to-right HMM.

    ``probs`` is ``(3, T)`` softmax over classes 0=Other, 1=QRS, 2=T.
    Decoding runs over four hidden states pre/QRS/T/post (pre and post both
    emit class 0) with the non-cyclic transitions pre→pre|QRS, QRS→QRS|T,
    T→T|post, post→post and a forced start in pre — so the path contains at
    most one QRS→T pass and anything after the T wave decodes as class 0.
    Returns ``(path, was_modified)`` where ``path`` is the length-``T`` decoded
    *class* sequence (0/1/2) and ``was_modified`` is True when it differs from
    the raw per-sample argmax (i.e. the HMM had to intervene).
    """
    # MATLAB-parity(1.8.2): viterbiDecode.m 4-state expansion.
    p = np.asarray(probs, dtype=float)
    _, t_len = p.shape
    num_states = len(_EMIT_CLASS)
    neg_inf = -np.inf
    log_trans = np.array(
        [
            [0.0, 0.0, neg_inf, neg_inf],
            [neg_inf, 0.0, 0.0, neg_inf],
            [neg_inf, neg_inf, 0.0, 0.0],
            [neg_inf, neg_inf, neg_inf, 0.0],
        ]
    )
    log_emit = np.log(p + 1e-10)[list(_EMIT_CLASS), :]
    score = np.full((num_states, t_len), neg_inf)
    score[0, 0] = log_emit[0, 0]
    backptr = np.zeros((num_states, t_len), dtype=int)
    for t in range(1, t_len):
        for s in range(num_states):
            cand = score[:, t - 1] + log_trans[:, s]
            best_prev = int(np.argmax(cand))
            score[s, t] = cand[best_prev] + log_emit[s, t]
            backptr[s, t] = best_prev
    state_path = np.zeros(t_len, dtype=int)
    state_path[t_len - 1] = int(np.argmax(score[:, t_len - 1]))
    for t in range(t_len - 2, -1, -1):
        state_path[t] = backptr[state_path[t + 1], t + 1]
    path = np.asarray(_EMIT_CLASS, dtype=np.int_)[state_path]
    argmax_path = np.argmax(p, axis=0)
    was_modified = bool(np.any(argmax_path != path))
    return path, was_modified


def extract_fiducial_points(
    y: npt.ArrayLike,
) -> tuple[float, float, float, dict[str, bool]]:
    """Extract Qon, Qoff, Tend from a Viterbi-cleaned state path.

    ``y`` is the int state array (0/1/2).
    Returns ``(Qon, Qoff, Tend, valid)`` with **1-based** indices (to match
    MATLAB) and a validity dict. If all three are found but not strictly ordered
    ``Qon < Qoff < Tend``, all are reset to NaN.
    """
    y_arr = np.asarray(y)
    d = np.diff(y_arr)
    qon: float = np.nan
    qoff: float = np.nan
    tend: float = np.nan
    valid = {"Qon": False, "Qoff": False, "Tend": False}

    # MATLAB-parity: +1 diff offset, +1 for 1-based → matches MATLAB qon_idx(1)+1
    qon_idx = np.where((d == 1) & (y_arr[:-1] == 0))[0]
    if qon_idx.size:
        qon = int(qon_idx[0] + 1) + 1
        valid["Qon"] = True
    qoff_idx = np.where((d == 1) & (y_arr[:-1] == 1))[0]
    if qoff_idx.size:
        qoff = int(qoff_idx[0] + 1)  # MATLAB qoff_idx(1) is already 1-based here
        valid["Qoff"] = True
    tend_idx = np.where(d == -2)[0]
    if tend_idx.size:
        tend = int(tend_idx[0] + 1)
        valid["Tend"] = True

    if valid["Qon"] and valid["Qoff"] and valid["Tend"]:
        if not (qon < qoff < tend):
            qon = qoff = tend = np.nan
            valid = {"Qon": False, "Qoff": False, "Tend": False}
    return qon, qoff, tend, valid


@cache
def _session(name: str) -> ort.InferenceSession:
    """Build (once) and cache the ONNX inference session for a packaged net.

    Keyed on the net filename so the session is created a single time and reused
    across all annotation calls. The net file is read at session-construction
    time, so releasing the ``as_file`` handle (only a temp copy in the rare
    zipped-install case) afterwards is safe.
    """
    opts = ort.SessionOptions()
    # Silence the benign "expected shape {1,-1,3}" warning from the fixed batch
    # dim in the exported net; outputs are unaffected.
    opts.log_severity_level = 3
    with as_file(net_path(name)) as path:
        return ort.InferenceSession(
            str(path), sess_options=opts, providers=["CPUExecutionProvider"]
        )


def _net_scores(
    features: npt.NDArray[np.float64], name: str
) -> npt.NDArray[np.float64]:
    """Run the net on ``(F, T)`` features and return ``(3, T)`` softmax scores.

    MATLAB's ``exportONNXNetwork`` emits sequence nets with the input axis order
    ``[SequenceLength, Batch, Features]``; feeding ``[1, T, F]`` instead of
    ``[T, 1, F]`` silently mis-runs the BiLSTM (batch and time swap). The layout
    below is therefore load-bearing.
    """
    sess = _session(name)
    iname = sess.get_inputs()[0].name
    # MATLAB-parity: ONNX layout [SeqLen, Batch, Feat] — do not change without golden
    arr = features.T[:, None, :].astype(np.float32)  # (T, 1, F)
    out = sess.run(None, {iname: arr})[0]  # (T, 1, 3)
    return np.asarray(np.squeeze(out, axis=1).T, dtype=float)  # (3, T)


def nnet_median_annotate_v2(vm: npt.ArrayLike, hz: float) -> NNetV2Annotation:
    """Annotate a VM median beat with the NNetV2 network.

    ``vm`` is a 1-D VM median beat sampled
    at ``hz``. Returns an :class:`NNetV2Annotation` with 1-based fiducials in the
    *original* sampling rate. Non-500 Hz input is resampled to 500 Hz for the net
    and the fiducials are mapped back via ``resamp_loc``.
    """
    signal = np.asarray(vm, dtype=float).ravel()
    freq = float(hz)

    if freq != 500:
        signal = resample(signal, 500, int(freq))

    # Butterworth 100 Hz LPF, zero-phase. MATLAB-parity: filtfilt padlen =
    # 3*(max(len(a),len(b))-1) with odd padding — do not change without golden.
    b, a = butter(4, 100 / (500 / 2), btype="low")
    nfilt = max(len(a), len(b))
    signal_filt = filtfilt(b, a, signal, padtype="odd", padlen=3 * (nfilt - 1))

    mu = signal_filt.mean()
    sd = signal_filt.std(ddof=1)
    if sd < 0.01:
        sd = 1.0
    sig_norm = (signal_filt - mu) / sd

    scores = _net_scores(sig_norm[None, :], net_path().name)
    path, modified = viterbi_decode(scores)
    qon, qoff, tend, valid = extract_fiducial_points(path)

    nan_count = sum(1 for ok in valid.values() if not ok)

    # T peak: MATLAB does find(signal == max(signal(S+1:Tend)))(1) — the *first*
    # sample anywhere in the signal equal to the window maximum, not the in-window
    # argmax. MATLAB-parity: keep the global find so ties resolve as MATLAB does.
    t_peak: float = np.nan
    if not np.isnan(tend):
        lo, hi = int(qoff), int(tend)  # 1-based Qoff+1..Tend → 0-based Qoff..Tend-1
        seg = signal[lo:hi]
        if seg.size:
            matches = np.where(signal == seg.max())[0]
            t_peak = int(matches[0]) + 1  # first global occurrence, 1-based
        else:
            nan_count += 1
    else:
        nan_count += 1

    q, s, t, te = qon, qoff, t_peak, tend
    if freq != 500:
        q = resamp_loc(500, freq, q)
        s = resamp_loc(500, freq, s)
        t = resamp_loc(500, freq, t)
        te = resamp_loc(500, freq, te)

    # Shannon entropy quality metric (add eps to avoid log 0).
    eps = np.finfo(float).eps
    se = -(
        scores[0] * np.log(scores[0] + eps)
        + scores[1] * np.log(scores[1] + eps)
        + scores[2] * np.log(scores[2] + eps)
    )
    sum_se = float(se.sum())

    return NNetV2Annotation(
        Q=q,
        S=s,
        T=t,
        Tend=te,
        flag=int(modified),
        nan_count=nan_count,
        sum_se=sum_se,
        scores=scores,
        signal_filt=signal_filt,
        sig_norm=sig_norm,
    )
