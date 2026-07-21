"""Headless batch runner (``original/braveheart_batch.m``).

:func:`run_batch` scans a folder for ECGs of one format, runs each through
:func:`~braveheart.pipeline.batch_calc.batch_calc` + :func:`module_output`, and
writes the ``processed_ecgs`` / ``check_ecg_list`` / ``errors`` CSV files. It ports
the compute + IO half of ``braveheart_batch.m``; the MATLAB GUI/``parfor``/waitbar/
figure/``isdeployed`` machinery is replaced by a clean function + optional
``ProcessPoolExecutor`` fan-out.

Per-file resilience mirrors MATLAB: a load/processing exception drops the file to
an ``errors`` row (no output row); a *successful* run whose GEH/lead-morph/VCG-morph
module comes back NaN still emits its row but also records an ``errors`` entry.
``.anno`` sidecars (``<basename>.anno``) supply manual annotations + params, which
disable auto PVC/outlier removal and tag the row ``note='manual'``.
"""

from __future__ import annotations

import multiprocessing
import os
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from datetime import datetime
from functools import partial
from math import isnan
from pathlib import Path

from braveheart.core import ECG12, Annoparams, Beats
from braveheart.io.registry import REGISTRY
from braveheart.metrics import ModuleFlags, Quality, Qualparams, module_output
from braveheart.pipeline.annoresult import AnnoResult, export_table
from braveheart.pipeline.batch_calc import batch_calc
from braveheart.pipeline.serialize import (
    write_check_ecg_list,
    write_errors,
    write_processed,
)
from braveheart.pipeline.signal_export import export_data_bundle
from braveheart.pipeline.summary_figure import save_summary_png

_ANNO_EXT = ".anno"


def resolve_file_annoparams(
    ecg_path: Path, default_aps: Annoparams
) -> tuple[Annoparams, Beats | None, str | None]:
    """Resolve annotation params for one ECG, honoring a co-located ``.anno`` sidecar.

    A ``<basename>.anno`` sidecar next to ``ecg_path`` **always overrides**
    ``default_aps`` (the per-file layer of ``braveheart_batch.m``). Manual editing
    stored in the sidecar has already handled PVCs/outliers, so auto removal is
    disabled. Returns ``(aps, ovrbeats, note_override)`` where ``note_override`` is
    ``'manual'`` only when the sidecar carries beats (else ``None``, so the caller
    keeps its own note).
    """
    apfile = ecg_path.with_name(ecg_path.stem + _ANNO_EXT)
    if apfile.exists():
        aps, beats = Annoparams.from_file(apfile)
        aps = replace(aps, outlier_removal=0, pvc_removal=0)
        if beats is not None:
            return aps, beats, "manual"
        return aps, None, None
    return default_aps, None, None


# HPC scheduler env vars probed by detect_num_cores (``detect_num_cores.m``).
_CORE_ENV_VARS = (
    "SLURM_CPUS_PER_TASK", "PBS_NUM_PPN", "NCPUS", "LSB_DJOB_NUMPROC", "NSLOTS",
)  # fmt: skip


def detect_num_cores() -> int:
    """Worker count: first positive HPC-scheduler env var, else ``os.cpu_count()``."""
    for var in _CORE_ENV_VARS:
        raw = os.environ.get(var)
        if raw:
            try:
                n = int(raw)
            except ValueError:
                continue
            if n > 0:
                return n
    return os.cpu_count() or 1


@dataclass(frozen=True)
class FileResult:
    """Per-file outcome from :func:`_process_file`."""

    filename: str  # basename + extension
    annoresult: AnnoResult | None
    quality: Quality | None
    error: tuple[str, str] | None  # (name, message) for the errors file
    flagged: bool  # quality.counter() >= 1
    beats: Beats | None  # for save_annotations
    aps: Annoparams | None


@dataclass(frozen=True)
class BatchSummary:
    """What :func:`run_batch` produced."""

    num_files: int
    num_processed: int
    num_flagged: int
    num_errors: int
    processed_path: Path
    check_ecg_path: Path | None
    errors_path: Path | None
    annotations_dir: Path | None
    figures_dir: Path | None = None
    data_dir: Path | None = None


def _process_file(
    path: Path,
    *,
    fmt: str,
    default_aps: Annoparams,
    qps: Qualparams,
    flags: ModuleFlags,
    note: str,
    fig_dir: Path | None = None,
    checkfig_dir: Path | None = None,
    data_dir: Path | None = None,
) -> FileResult:
    """Load, run, and build the row for one ECG (the ``braveheart_batch`` try body).

    When ``fig_dir``/``data_dir`` are set, the per-file summary figure and ``.mat``
    bundle are written **here**, in-worker — matching MATLAB's per-``parfor``-iteration
    ``sumfig`` (``braveheart_batch.m:368-385``). A quality-flagged file's figure is
    additionally copied to ``checkfig_dir``. All rendering is Qt-free (Agg), so it is
    safe under the ``spawn`` worker processes.
    """
    name = path.name
    basename = path.stem
    try:
        ecg = ECG12.from_file(path, fmt)

        aps, ovrbeats, note_override = resolve_file_annoparams(path, default_aps)
        if note_override is not None:
            note = note_override

        batchout = batch_calc(ecg, aps, qps, ovrbeats=ovrbeats)
        geh, lead_morph, vcg_morph = module_output(
            batchout.median_12L, batchout.medianvcg1, batchout.medianbeat, aps, flags
        )

        ar = AnnoResult.from_result(
            filename=name, note=note, source=fmt, aps=aps, ecg_raw=ecg,
            batchout=batchout, geh=geh, lead_morph=lead_morph, vcg_morph=vcg_morph,
        )  # fmt: skip

        # Module-failure checks (``braveheart_batch.m:446-462``): last match wins.
        error: tuple[str, str] | None = None
        if flags.vcg_calc_flag and isnan(geh.svg_x):
            error = (basename, "VCG Calc calculation failed")
        if flags.lead_morph_flag and isnan(lead_morph.L1_r_wave):
            error = (name, "Lead Morphology calculation failed")
        if flags.vcg_morph_flag and isnan(vcg_morph.TCRT):
            error = (name, "VCG Morphology calculation failed")

        flagged = batchout.quality.counter() >= 1

        if fig_dir is not None:
            save_summary_png(batchout, basename, fig_dir / f"{basename}.png")
            if flagged and checkfig_dir is not None:
                save_summary_png(batchout, basename, checkfig_dir / f"{basename}.png")
        if data_dir is not None:
            export_data_bundle(
                batchout, beats=batchout.beats_final, geh=geh,
                lead_morph=lead_morph, vcg_morph=vcg_morph, aps=aps,
                filename=name, note=note, source=fmt,
                path=data_dir / f"{basename}.mat",
            )  # fmt: skip

        return FileResult(
            filename=name, annoresult=ar, quality=batchout.quality, error=error,
            flagged=flagged, beats=batchout.beats_final, aps=aps,
        )  # fmt: skip
    except Exception as exc:  # noqa: BLE001 - MATLAB try/catch: any error -> errors row
        return FileResult(
            filename=name, annoresult=None, quality=None,
            error=(name, str(exc)), flagged=False, beats=None, aps=None,
        )  # fmt: skip


def _scan_folder(folder: Path, fmt: str) -> list[Path]:
    """The ECG files in ``folder`` matching ``fmt``'s extensions, sorted by name."""
    spec = REGISTRY.get(fmt)
    if spec is None:
        raise ValueError(
            f"unknown or unimplemented format {fmt!r}; implemented: {sorted(REGISTRY)}"
        )
    found = {p for ext in spec.extensions for p in folder.glob(f"*{ext}")}
    return sorted(found)


def run_batch(
    folder: str | Path,
    *,
    format: str,
    output_ext: str = ".csv",
    note: str = "batch",
    workers: int = 1,
    aps: Annoparams | None = None,
    qps: Qualparams | None = None,
    flags: ModuleFlags | None = None,
    save_annotations: bool = False,
    save_figures: bool = False,
    save_data: bool = False,
    progress: Callable[[int, int, str], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
    now: datetime | None = None,
) -> BatchSummary:
    """Process every ``format`` ECG in ``folder`` and write the batch CSV files.

    ``workers > 1`` fans out over a :class:`ProcessPoolExecutor`. Output files are
    timestamped ``_MMDDYYYY_HHMMSS`` (``now`` injectable for tests). Only ``.csv``
    output is implemented; ``.xlsx`` raises :class:`NotImplementedError`.

    ``save_figures`` writes a per-file summary PNG into ``figures_<ts>/`` (and a copy
    into ``figures_<ts>_check_ecg_list/`` for quality-flagged files); ``save_data``
    writes a per-file ``.mat`` bundle into ``data_<ts>/``. Both need matplotlib/scipy
    (the ``gui`` extra). ``progress(done, total, name)`` is called after each file and
    ``should_cancel()`` is polled between files (a soft, between-files cancel — with
    ``workers > 1`` in-flight tasks still finish).
    """
    if output_ext != ".csv":
        raise NotImplementedError(
            f"output_ext {output_ext!r} is not supported; only '.csv' "
            "(XLSX output is deferred to a later stage)"
        )

    folder = Path(folder)
    default_aps = aps if aps is not None else Annoparams()
    qps = qps if qps is not None else Qualparams()
    flags = flags if flags is not None else ModuleFlags()
    files = _scan_folder(folder, format)

    # Timestamp + output dirs are computed up front because figures/data are written
    # in-worker (MATLAB creates them before the parfor, braveheart_batch.m:245-248).
    stamp = (now if now is not None else datetime.now()).strftime("_%m%d%Y_%H%M%S")
    fig_dir = checkfig_dir = data_dir = None
    if save_figures:
        fig_dir = folder / f"figures{stamp}"
        checkfig_dir = folder / f"figures{stamp}_check_ecg_list"
        fig_dir.mkdir(exist_ok=True)
        checkfig_dir.mkdir(exist_ok=True)
    if save_data:
        data_dir = folder / f"data{stamp}"
        data_dir.mkdir(exist_ok=True)

    worker = partial(
        _process_file, fmt=format, default_aps=default_aps, qps=qps,
        flags=flags, note=note, fig_dir=fig_dir, checkfig_dir=checkfig_dir,
        data_dir=data_dir,
    )  # fmt: skip
    total = len(files)
    results: list[FileResult] = []
    if workers > 1 and len(files) > 1:
        # 'spawn' (not the Linux default 'fork'): batch_calc holds an ONNX Runtime
        # session + numpy thread pools, and forking a multi-threaded process can
        # deadlock the children. spawn starts clean interpreters.
        ctx = multiprocessing.get_context("spawn")
        with ProcessPoolExecutor(max_workers=workers, mp_context=ctx) as pool:
            for i, r in enumerate(pool.map(worker, files)):
                results.append(r)
                if progress is not None:
                    progress(i + 1, total, r.filename)
                if should_cancel is not None and should_cancel():
                    break
    else:
        for i, f in enumerate(files):
            if should_cancel is not None and should_cancel():
                break
            r = worker(f)
            results.append(r)
            if progress is not None:
                progress(i + 1, total, f.name)

    annoresults = [r.annoresult for r in results if r.annoresult is not None]
    errors = [r.error for r in results if r.error is not None]
    flagged = [
        (r.filename, r.quality.vector())
        for r in results
        if r.flagged and r.quality is not None
    ]

    header, rows = export_table(annoresults)
    processed_path = folder / f"processed_ecgs{stamp}{output_ext}"
    write_processed(processed_path, header, rows)

    check_ecg_path: Path | None = None
    if flagged:
        check_ecg_path = folder / f"check_ecg_list{stamp}{output_ext}"
        write_check_ecg_list(check_ecg_path, flagged)
    elif checkfig_dir is not None:
        # No flagged ECGs → drop the empty check-figures dir (braveheart_batch.m:509).
        checkfig_dir.rmdir()
        checkfig_dir = None

    errors_path: Path | None = None
    if errors:
        errors_path = folder / f"errors{stamp}{output_ext}"
        write_errors(errors_path, errors)

    annotations_dir: Path | None = None
    if save_annotations:
        annotations_dir = folder / f"annotations{stamp}"
        annotations_dir.mkdir(exist_ok=True)
        for r in results:
            if r.beats is not None and r.aps is not None:
                r.aps.to_file(
                    annotations_dir / f"{Path(r.filename).stem}{_ANNO_EXT}", r.beats
                )

    return BatchSummary(
        num_files=len(files),
        num_processed=len(annoresults),
        num_flagged=len(flagged),
        num_errors=len(errors),
        processed_path=processed_path,
        check_ecg_path=check_ecg_path,
        errors_path=errors_path,
        annotations_dir=annotations_dir,
        figures_dir=fig_dir,
        data_dir=data_dir,
    )
