"""ONNX-based median-beat annotation for BRAVEHEART (Python port).

Runs the exported MedianAnnoNet (V1) / MedianAnnoNetV2 (V2) networks with the
correct sequence layout. MATLAB's exportONNXNetwork emits sequence nets with the
input axis order [SequenceLength, Batch, Features] -- feeding [1, T, F] instead of
[T, 1, F] silently mis-runs the BiLSTM (batch and time get swapped), so the layout
here is load-bearing, not cosmetic.
"""
import numpy as np
import onnxruntime as ort
from scipy.signal import butter, filtfilt, resample_poly

# --- Viterbi decode + fiducial extraction (ports of viterbiDecode.m / extractFiducialPoints.m) ---

def viterbi_decode(probs):
    """probs: (3, T) softmax. Returns (path 0/1/2 int array length T, was_modified bool).

    Left-to-right HMM: state 0=Other, 1=QRS, 2=T. Allowed transitions
    0->0,0->1, 1->1,1->2, 2->2,2->0. Forced start in state 0.
    """
    num_states, T = probs.shape
    neg_inf = -np.inf
    log_trans = np.array([[0.0, 0.0, neg_inf],
                          [neg_inf, 0.0, 0.0],
                          [0.0, neg_inf, 0.0]])
    log_emit = np.log(probs + 1e-10)
    score = np.full((num_states, T), neg_inf)
    score[0, 0] = log_emit[0, 0]
    backptr = np.zeros((num_states, T), dtype=int)
    for t in range(1, T):
        for s in range(num_states):
            cand = score[:, t - 1] + log_trans[:, s]
            best_prev = int(np.argmax(cand))
            score[s, t] = cand[best_prev] + log_emit[s, t]
            backptr[s, t] = best_prev
    path = np.zeros(T, dtype=int)
    path[T - 1] = int(np.argmax(score[:, T - 1]))
    for t in range(T - 2, -1, -1):
        path[t] = backptr[path[t + 1], t + 1]
    argmax_path = np.argmax(probs, axis=0)
    was_modified = bool(np.any(argmax_path != path))
    return path, was_modified


def extract_fiducial_points(y):
    """y: int array (0/1/2), Viterbi-cleaned. Returns dict with 1-based Qon, Qoff, Tend
    (to match MATLAB indexing) and validity flags. Mirrors extractFiducialPoints.m."""
    d = np.diff(y)
    Qon = Qoff = Tend = np.nan
    v = {"Qon": False, "Qoff": False, "Tend": False}
    qon_idx = np.where((d == 1) & (y[:-1] == 0))[0]   # 0-based positions in diff
    if qon_idx.size:
        Qon = int(qon_idx[0] + 1) + 1  # +1 diff offset, +1 for 1-based -> matches MATLAB qon_idx(1)+1
        v["Qon"] = True
    qoff_idx = np.where((d == 1) & (y[:-1] == 1))[0]
    if qoff_idx.size:
        Qoff = int(qoff_idx[0] + 1)    # MATLAB: qoff_idx(1) (already 1-based there)
        v["Qoff"] = True
    tend_idx = np.where(d == -2)[0]
    if tend_idx.size:
        Tend = int(tend_idx[0] + 1)
        v["Tend"] = True
    if v["Qon"] and v["Qoff"] and v["Tend"]:
        if not (Qon < Qoff < Tend):
            Qon = Qoff = Tend = np.nan
            v = {"Qon": False, "Qoff": False, "Tend": False}
    return Qon, Qoff, Tend, v


def resamp_loc(fa, f0, sa):
    """Port of resamp_loc.m -- map a 500 Hz fiducial index back to original fs."""
    if sa is None or (isinstance(sa, float) and np.isnan(sa)):
        return np.nan
    Da = (sa - 1) / fa
    return int(round(f0 * Da) + 1)


class MedianAnnoNet:
    """ONNX runner for either network version."""

    def __init__(self, onnx_path):
        self.sess = ort.InferenceSession(onnx_path, providers=["CPUExecutionProvider"])
        self.iname = self.sess.get_inputs()[0].name

    def scores(self, features):
        """features: (F, T) array. Returns (3, T) softmax scores.
        ONNX layout is [SeqLen, Batch, Feat] -> feed features.T[:, None, :]."""
        F, T = features.shape
        arr = features.T[:, None, :].astype(np.float32)   # (T, 1, F)
        out = self.sess.run(None, {self.iname: arr})[0]    # (T, 1, 3)
        return np.squeeze(out, axis=1).T                   # (3, T)


def annotate_v2(vm, hz, onnx_path):
    """Full port of nnet_median_annotateV2.m (default annotation path).

    vm: 1-D VM median beat. Returns dict of fiducials (1-based, in ORIGINAL fs),
    plus scores, sum_se, flags. T peak search + resamp_loc mapping included.
    """
    vm = np.asarray(vm, dtype=float).ravel()
    signal = vm
    if hz != 500:
        signal = resample_poly(signal, 500, hz)  # NOTE: MATLAB uses resample(); see compat note
    b, a = butter(4, 100 / (500 / 2), btype="low")
    # MATLAB filtfilt padlen = 3*(max(len(a),len(b))-1); scipy default is 3*max(len)-... -> set explicitly
    nfilt = max(len(a), len(b))
    signal_filt = filtfilt(b, a, signal, padtype="odd", padlen=3 * (nfilt - 1))
    mu = signal_filt.mean()
    sd = signal_filt.std(ddof=1)
    if sd < 0.01:
        sd = 1.0
    sig_norm = (signal_filt - mu) / sd

    net = MedianAnnoNet(onnx_path)
    scores = net.scores(sig_norm[None, :])            # feature dim = 1 -> (1, T) in, (3, T) out
    path, modified = viterbi_decode(scores)
    Qon, Qoff, Tend, valid = extract_fiducial_points(path)

    # T peak = argmax of signal between Qoff+1 and Tend (1-based inclusive, MATLAB semantics)
    T = np.nan
    if not np.isnan(Tend):
        lo, hi = int(Qoff), int(Tend)  # 1-based Qoff+1..Tend -> 0-based Qoff..Tend-1  (inclusive)
        seg = signal[lo:hi]
        if seg.size:
            T = int(lo + np.argmax(seg)) + 1  # back to 1-based index into full signal

    # Shannon entropy quality metric
    p = scores
    eps = np.finfo(float).eps
    se = -(p[0] * np.log(p[0] + eps) + p[1] * np.log(p[1] + eps) + p[2] * np.log(p[2] + eps))
    sum_se = float(se.sum())

    Q, S, Tt, Te = Qon, Qoff, T, Tend
    if hz != 500:
        Q = resamp_loc(500, hz, Q); S = resamp_loc(500, hz, S)
        Tt = resamp_loc(500, hz, Tt); Te = resamp_loc(500, hz, Te)

    nan_count = sum(int(np.isnan(x)) for x in (Qon, Qoff, Tend)) + (1 if np.isnan(T) else 0)
    return dict(Q=Q, S=S, T=Tt, Tend=Te, scores=scores, sum_se=sum_se,
                flag=int(modified), nan_count=nan_count, signal_filt=signal_filt, sig_norm=sig_norm)
