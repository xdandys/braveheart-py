"""Print a manifest of all captured MATLAB golden artifacts (offline; no MATLAB)."""
import os, glob, numpy as np, scipy.io as sio

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(ROOT, "reference")

def shp(v):
    a = np.asarray(v)
    return "scalar" if a.ndim == 0 else "x".join(map(str, a.shape))

for f in sorted(glob.glob(os.path.join(REF, "*.mat"))):
    d = sio.loadmat(f, squeeze_me=True, struct_as_record=False)
    keys = [k for k in d if not k.startswith("__")]
    print(f"\n=== {os.path.basename(f)} ({len(keys)} vars) ===")
    for k in keys:
        v = d[k]
        if hasattr(v, "_fieldnames"):
            print(f"  {k:24s} struct[{len(v._fieldnames)} fields]")
        elif isinstance(v, (int, float, str)):
            print(f"  {k:24s} {v}")
        else:
            print(f"  {k:24s} {shp(v)}")
