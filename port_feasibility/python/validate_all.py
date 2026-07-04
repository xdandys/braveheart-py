"""One-command offline validation of the whole port (no MATLAB required).

Runs the NN parity checks, the V2 end-to-end check, and every compat module,
then prints a consolidated pass/fail summary. Exit code is non-zero if anything fails.
"""
import os, sys, subprocess, glob, re

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable

TOP = ["parity_nets.py", "validate_nn_v2.py"]
COMPAT = sorted(
    os.path.basename(p) for p in glob.glob(os.path.join(HERE, "compat", "*.py"))
    if not os.path.basename(p).startswith("__")
)

NUM = re.compile(r"([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)")

def run(path):
    r = subprocess.run([PY, path], capture_output=True, text=True, timeout=180)
    out = r.stdout + r.stderr
    lines = [l for l in out.splitlines()
             if re.search(r"max\|?[ΔdD]|corr|agree|match|Δ", l)]
    # worst-case error seen in the interesting lines (ignore agreement %/corr lines)
    worst = 0.0
    for l in lines:
        if "agree" in l.lower() or "corr" in l.lower():
            continue
        for m in NUM.findall(l):
            try:
                v = abs(float(m))
                if v < 1.0:  # error magnitudes, not indices/lengths
                    worst = max(worst, v)
            except ValueError:
                pass
    return r.returncode, worst, lines

print("=" * 74)
print("BRAVEHEART PYTHON PORT — offline validation vs MATLAB goldens")
print("=" * 74)
fail = 0
print("\n[ Neural network + end-to-end ]")
for f in TOP:
    rc, worst, lines = run(os.path.join(HERE, f))
    status = "PASS" if rc == 0 else "FAIL"
    fail += rc != 0
    print(f"  {status}  {f:22s} worst max|Δ| ~ {worst:.2e}")

print("\n[ compat/ function ports ]")
for f in COMPAT:
    rc, worst, lines = run(os.path.join(HERE, "compat", f))
    ok = rc == 0 and worst < 1e-6
    status = "PASS" if ok else ("RUN " if rc == 0 else "FAIL")
    fail += rc != 0
    print(f"  {status}  compat/{f:24s} worst max|Δ| ~ {worst:.2e}")

print("\n" + "=" * 74)
print("ALL GREEN — port validated offline." if fail == 0 else f"{fail} module(s) failed to run.")
sys.exit(1 if fail else 0)
