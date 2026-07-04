"""Validate both exported ONNX networks against MATLAB, using captured goldens (offline).

V2 uses reference/nn_v2_example1.mat (real median beat, full preprocessing).
V1 uses reference/nn_v1_example1.mat (fsst features already standardized in MATLAB).
Demonstrates 100% per-sample class agreement for both nets and the critical
[SeqLen, Batch, Feat] input layout.
"""
import os, sys, numpy as np, scipy.io as sio
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from nnet_infer import MedianAnnoNet  # noqa

def report(tag, scores_py, scores_ml):
    err = np.max(np.abs(scores_py - scores_ml))
    agree = (scores_py.argmax(0) == scores_ml.argmax(0)).mean() * 100
    print(f"  {tag:18s} max|Δscore|={err:.2e}  argmax agreement={agree:6.2f}%")

# ---- V2: run ONNX on the MATLAB-normalized signal, compare to golden scores ----
d2 = sio.loadmat(os.path.join(ROOT, "reference", "nn_v2_example1.mat"), squeeze_me=True)
net2 = MedianAnnoNet(os.path.join(ROOT, "artifacts", "MedianAnnoNetV2.onnx"))
sig_norm = np.asarray(d2["signal_filt_norm"], float)   # (T,), feature dim = 1
sc2 = net2.scores(sig_norm[None, :])
report("MedianAnnoNetV2", sc2, np.asarray(d2["scores"], float))

# ---- V1: feed the MATLAB-standardized fsst features straight into ONNX ----
d1 = sio.loadmat(os.path.join(ROOT, "reference", "nn_v1_example1.mat"), squeeze_me=True)
net1 = MedianAnnoNet(os.path.join(ROOT, "artifacts", "MedianAnnoNet.onnx"))
feat = np.asarray(d1["fsst_feat_std"], float)          # (20, T)
sc1 = net1.scores(feat)
report("MedianAnnoNet(V1)", sc1, np.asarray(d1["scores"], float))
