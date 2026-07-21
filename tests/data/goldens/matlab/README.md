# MATLAB golden generators

These scripts generate the `.mat` regression oracle in the parent `goldens/`
directory. They run in **MATLAB** against the upstream BraveHeart sources
(BIVectors/BRAVEHEART, kept locally under `original/`), capturing per-function and
full-pipeline inputs/outputs that the Python port is validated against.

The port itself never runs these — the `.mat` vectors are checked in and treated as
truth (see `../../PROVENANCE.md`). They are kept here only so the oracle can be
**regenerated from MATLAB** if a golden ever needs to be updated or extended; there
is no way to regenerate it from the Python side.

Each `gen_goldens_*.m` corresponds to a group of `func_goldens_*.mat` vectors of the
same name (e.g. `gen_goldens_stage3.m` → `func_goldens_stage3.mat`); `gen_goldens.m`
and `gen_goldens_extra.m`/`gen_goldens_layer0.m` cover the base and supplementary
sets, and `gen_xyz_stats_golden.m` / `gen_goldens_sensitivity.m` the metric and
sensitivity vectors.

To run: open MATLAB with the upstream BraveHeart sources on the path and execute the
desired script; it writes its `.mat` output into the parent directory.
