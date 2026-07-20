"""Signal / waveform / bundle writers for the GUI export buttons (H2).

These serialize *already-golden* arrays to disk for three MATLAB GUI controls:

- ``export_xyz_waveform_button_Callback`` -> :func:`export_xyz_beats`
  (Section-2 "Export xyz-beats": full-length VCG ``[X Y Z VM]``).
- ``export_medianbeat_waveform_button_Callback`` -> :func:`export_medians`
  (Section-4 "Export xyz-medians": 12-lead + XYZVM medians).
- ``export_mat_data_button_Callback`` -> :func:`export_data_bundle`
  (Data-Export "Export Signals (.mat)": the big ``data`` struct).

Pure IO -- no computation -- so they live in the library and the GUI merely calls
them (PORTING-GUI.md §3). The ``.mat`` files have **no** byte-oracle (scipy's MAT
container differs from MATLAB's); tests are structural (savemat->loadmat fields +
arrays). The waveform CSVs mirror MATLAB ``csvwrite`` (bare numeric matrix, no
header), rendered at ``%.15g`` like the results CSV.
"""

from __future__ import annotations

import csv
import dataclasses
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import numpy.typing as npt
from scipy.io import savemat

from braveheart.core.ecg12 import LEAD_ORDER

if TYPE_CHECKING:
    from braveheart.core import ECG12, VCG, Annoparams, Beats
    from braveheart.metrics import LeadMorphology, VCGCalc, VCGMorphology
    from braveheart.pipeline import BatchOutput


def _write_matrix_csv(path: Path, matrix: npt.NDArray[np.float64]) -> None:
    """Write a bare numeric matrix as CSV -- no header, ``%.15g`` (= ``csvwrite``)."""
    with path.open("w", newline="") as fh:
        writer = csv.writer(fh)
        for row in np.asarray(matrix, dtype=float):
            writer.writerow([f"{v:.15g}" for v in row])


def export_xyz_beats(vcg: VCG, path: str | Path) -> tuple[Path, Path]:
    """Write ``<path>.mat`` + ``<path>.csv`` -- full-length VCG ``[X Y Z VM]``.

    The ``.mat`` and ``.csv`` share ``path``'s base name, differing only by
    extension (the user names the file via a Save dialog). Mirrors
    ``braveheart_gui.m:3206`` (``xyz_beats = [vcg.X vcg.Y vcg.Z vcg.VM]`` off the
    filtered VCG). Returns ``(mat_path, csv_path)``.
    """
    base = Path(path)
    matrix = np.column_stack([vcg.X, vcg.Y, vcg.Z, vcg.VM])
    mat_path = base.with_suffix(".mat")
    csv_path = base.with_suffix(".csv")
    savemat(str(mat_path), {"xyz_beats": matrix})
    _write_matrix_csv(csv_path, matrix)
    return mat_path, csv_path


def export_medians(
    median_12l: ECG12, median_vcg: VCG, medianbeat: Beats, path: str | Path
) -> tuple[Path, Path]:
    """Write ``<path>.mat`` + ``<path>.csv`` -- 12-lead + XYZVM median beats.

    Mirrors ``braveheart_gui.m:3178``. The ``.csv`` is a 16-column bare matrix
    ``[I II III avR avF avL V1..V6 X Y Z VM]`` (no header, no fiducials); the
    ``.mat`` is a struct ``medians`` with lowercase ``vm/x/y/z``, the 12 named
    leads, and the median-beat fiducial samples ``Q/S/Tend``. The two files share
    ``path``'s base name, differing only by extension.
    """
    base = Path(path)
    lead_cols = [median_12l.leads[name] for name in LEAD_ORDER]
    matrix = np.column_stack(
        [*lead_cols, median_vcg.X, median_vcg.Y, median_vcg.Z, median_vcg.VM]
    )
    csv_path = base.with_suffix(".csv")
    _write_matrix_csv(csv_path, matrix)

    medians: dict[str, Any] = {
        "vm": np.asarray(median_vcg.VM, dtype=float),
        "x": np.asarray(median_vcg.X, dtype=float),
        "y": np.asarray(median_vcg.Y, dtype=float),
        "z": np.asarray(median_vcg.Z, dtype=float),
    }
    for name in LEAD_ORDER:
        medians[name] = np.asarray(median_12l.leads[name], dtype=float)
    medians["Q"] = np.asarray(medianbeat.Q, dtype=float)
    medians["S"] = np.asarray(medianbeat.S, dtype=float)
    medians["Tend"] = np.asarray(medianbeat.Tend, dtype=float)

    mat_path = base.with_suffix(".mat")
    savemat(str(mat_path), {"medians": medians})
    return mat_path, csv_path


def _matify(value: Any) -> Any:
    """Coerce a library value to a scipy-``savemat``-friendly form (recursive).

    Dataclasses become nested structs (dict); ``None`` becomes an empty array
    (MATLAB ``[]``); arrays/scalars/strings pass through; anything exotic falls back
    to its ``str``. Used to build the ``_data.mat`` bundle's object sub-structs.
    """
    if value is None:
        return np.array([])
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            f.name: _matify(getattr(value, f.name)) for f in dataclasses.fields(value)
        }
    if isinstance(value, np.ndarray | int | float | str | bool):
        return value
    if isinstance(value, dict):
        return {str(k): _matify(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_matify(v) for v in value]
    return str(value)


def export_data_bundle(
    batchout: BatchOutput,
    *,
    beats: Beats,
    geh: VCGCalc,
    lead_morph: LeadMorphology,
    vcg_morph: VCGMorphology,
    aps: Annoparams,
    filename: str,
    note: str,
    source: str,
    path: str | Path,
) -> Path:
    """Write the consolidated signals + results bundle to ``path`` (one ``.mat``).

    Mirrors ``export_mat_data_button_Callback`` (``braveheart_gui.m:4470-4570``): one
    struct ``data`` bundling raw/filtered ECG+VCG, the median beats + constituent
    stacks, every metric object, and a ``misc`` sub-struct of scalar metadata. The
    signals come straight off the retained (post-removal) :class:`BatchOutput`;
    ``beats`` is passed separately so it carries the GUI's current flags/edits (=
    MATLAB ``handles.beats``). Structural fidelity only -- no MATLAB byte-parity.
    """
    out = Path(path)
    data = {
        "filename": filename,
        "annoparams": _matify(aps),
        "ecg_raw": _matify(batchout.ecg_raw),
        "ecg_filtered": _matify(batchout.filtered_ecg),
        "vcg_raw": _matify(batchout.vcg_raw),
        "vcg_filtered": _matify(batchout.filtered_vcg),
        "ecg_raw_postinterp": _matify(batchout.ecg_raw_postinterp),
        "pacer_spikes": _matify(batchout.pacer_spikes),
        "lead_ispaced": _matify(batchout.lead_ispaced),
        "beats": _matify(beats),
        "beat_stats": _matify(batchout.beat_stats),
        "vcg_calc": _matify(geh),
        "median_vcg": _matify(batchout.medianvcg1),
        "median_12L": _matify(batchout.median_12L),
        "medianbeat": _matify(batchout.medianbeat),
        "beats_median_vcg": _matify(batchout.beatsig_vcg),
        "beats_median_12L": _matify(batchout.beatsig_12L),
        "lead_morph": _matify(lead_morph),
        "vcg_morph": _matify(vcg_morph),
        "quality": _matify(batchout.quality),
        "misc": {
            "note": note,
            "source": source,
            "hr": float(batchout.hr_orig),
            "num_initial_beats": int(batchout.NQRS_orig),
            "noise": np.asarray(batchout.noise, dtype=float),
            "correlation_test": _matify(batchout.correlation_test),
        },
    }
    savemat(str(out), {"data": data})
    return out


__all__ = ["export_xyz_beats", "export_medians", "export_data_bundle"]
