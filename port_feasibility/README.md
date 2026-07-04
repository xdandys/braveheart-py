# Braveheart → Python port

Feasibility analysis and MATLAB-locked artifact capture for porting
[BRAVEHEART](https://github.com/BIVectors/BRAVEHEART) (ECG/VCG analysis) from MATLAB to Python.

**Start here → [`FEASIBILITY.md`](FEASIBILITY.md)** — verdict, obstacle inventory with measured
parity, and reproduction steps.

All of this port work lives in this `port_feasibility/` folder. The upstream MATLAB source
is the sibling `../original/` folder at the repo root (read-only reference, not modified).

## Layout (inside `port_feasibility/`)
| Path | What |
|---|---|
| `FEASIBILITY.md` | The analysis and results |
| `artifacts/` | Exported ONNX networks + V1 normalization metadata (MATLAB-locked) |
| `reference/` | MATLAB golden vectors: full-pipeline outputs + 58 per-function I/O pairs |
| `matlab/gen_goldens.m` | Regenerates every golden (needs MATLAB **before the trial ends**) |
| `python/nnet_infer.py` | ONNX-based V1/V2 median-beat annotation (full V2 path) |
| `python/compat/` | 16 validated MATLAB-equivalent functions across 13 modules (wavelets, resample, quantile, svd, …) |
| `python/validate_all.py` | One-command offline validation (no MATLAB) |
| `requirements.txt` | Python dependencies |
| `../original/` | Upstream MATLAB source (at repo root, not part of this folder) |

## Quick check
```bash
cd port_feasibility
pip install -r requirements.txt
python python/validate_all.py
```

## Status
- Neural nets (both) → ONNX, 100% class agreement with MATLAB. **Solved.**
- V2 default annotation pipeline reproduced end-to-end in Python (fiducials exact). **Solved.**
- All 16 risky MATLAB functions ported and verified to machine precision. **No numerical blocker.**
- Remaining work: wire validated pieces into the class layer, port file readers (reuse `wfdb`/`pydicom`/`pyedflib`), rebuild GUI last.
