"""Validate the Python V2 annotation path stage-by-stage against MATLAB goldens."""
import os, sys
import numpy as np
import scipy.io as sio

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from nnet_infer import annotate_v2, MedianAnnoNet, viterbi_decode  # noqa

ref = sio.loadmat(os.path.join(ROOT, "reference", "nn_v2_example1.mat"), squeeze_me=True)
onnx = os.path.join(ROOT, "artifacts", "MedianAnnoNetV2.onnx")

vm = np.asarray(ref["signal"], float)      # already 500 Hz median VM (hz=500 so == input)
hz = int(ref["hz"])
res = annotate_v2(vm, hz, onnx)

def cmp(name, a, b):
    a = np.asarray(a, float); b = np.asarray(b, float)
    err = np.nanmax(np.abs(a - b)) if a.size else float("nan")
    print(f"  {name:22s} max|Δ| = {err:.3e}")
    return err

print("V2 stage-by-stage parity (example1):")
cmp("signal_filt", res["signal_filt"], ref["signal_filt"])
cmp("scores", res["scores"], ref["scores"])

def show(name, got, exp):
    print(f"  {name:6s} python={got}  matlab={exp}  {'OK' if got==exp or (np.isnan(got) and np.isnan(exp)) else 'MISMATCH'}")

print("Fiducial points (1-based):")
for k in ("Q", "S", "T", "Tend"):
    show(k, res[k], float(ref[k]))
print(f"  sum_se python={res['sum_se']:.4f}  matlab={float(ref['sum_se']):.4f}  Δ={abs(res['sum_se']-float(ref['sum_se'])):.2e}")
print(f"  flag(modified) python={res['flag']}")
