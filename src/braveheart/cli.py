"""Command-line entry point for braveheart.

Two analysis subcommands (Stage 8b) on top of ``--version``:

- ``braveheart batch <folder> --format <fmt>`` -- process every ECG of one format
  in a folder, writing the ``processed_ecgs`` / ``check_ecg_list`` / ``errors`` CSVs
  (ports ``braveheart_batch.m``).
- ``braveheart analyze <file> --format <fmt>`` -- process a single ECG and write /
  print its one-row metrics table.

``--format`` is a registered IO format id (e.g. ``muse_xml``); it is required for
``.csv``/``.txt`` files whose extension is ambiguous and inferred otherwise.

Both subcommands accept ``--annoparams``/``--qualparams`` (custom parameter CSVs).
A co-located ``<basename>.anno`` sidecar always overrides ``--annoparams`` (and, for
a sidecar carrying beats, disables auto PVC/outlier removal and tags the row
``note='manual'``).
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from braveheart import __version__
from braveheart.core import ECG12, Annoparams
from braveheart.metrics import ModuleFlags, Qualparams, module_output
from braveheart.pipeline import batch_calc, detect_num_cores, run_batch
from braveheart.pipeline.annoresult import AnnoResult, export_table
from braveheart.pipeline.batch import resolve_file_annoparams
from braveheart.pipeline.serialize import write_processed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="braveheart",
        description="BraveHeart — ECG/VCG analysis (GEH, lead & VCG-loop morphology).",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    sub = parser.add_subparsers(dest="command")

    batch_p = sub.add_parser("batch", help="process a folder of ECGs -> metrics CSV")
    batch_p.add_argument("folder", type=Path, help="folder of ECG files")
    batch_p.add_argument(
        "--format", required=True, help="ECG format id (e.g. muse_xml)"
    )
    batch_p.add_argument("--output-ext", default=".csv", help="output extension (.csv)")
    batch_p.add_argument("--note", default="batch", help="note stamped into each row")
    batch_p.add_argument(
        "--annoparams", type=Path, default=None,
        help="custom Annoparams CSV (a co-located <name>.anno sidecar overrides it)",
    )  # fmt: skip
    batch_p.add_argument(
        "--qualparams", type=Path, default=None, help="custom Qualparams CSV"
    )
    batch_p.add_argument(
        "--workers", type=int, default=None,
        help="parallel worker processes (default: all detected cores)",
    )  # fmt: skip
    batch_p.add_argument("--no-vcg-calc", action="store_true", help="skip GEH module")
    batch_p.add_argument(
        "--no-lead-morph", action="store_true", help="skip lead-morphology module"
    )
    batch_p.add_argument(
        "--no-vcg-morph", action="store_true", help="skip VCG-morphology module"
    )
    batch_p.add_argument(
        "--save-annotations", action="store_true", help="write .anno sidecars"
    )
    batch_p.add_argument(
        "--save-figures", action="store_true",
        help="write a per-file summary PNG (figures_<ts>/; needs the 'gui' extra)",
    )  # fmt: skip
    batch_p.add_argument(
        "--save-data", action="store_true",
        help="write a per-file .mat signal bundle (data_<ts>/)",
    )  # fmt: skip

    analyze_p = sub.add_parser("analyze", help="process one ECG -> one metrics row")
    analyze_p.add_argument("file", type=Path, help="ECG file")
    analyze_p.add_argument(
        "--format", default=None, help="ECG format id (else inferred)"
    )
    analyze_p.add_argument(
        "-o", "--output", type=Path, default=None, help="write CSV here (else stdout)"
    )
    analyze_p.add_argument("--note", default="single", help="note stamped into the row")
    analyze_p.add_argument(
        "--annoparams", type=Path, default=None,
        help="custom Annoparams CSV (a co-located <name>.anno sidecar overrides it)",
    )  # fmt: skip
    analyze_p.add_argument(
        "--qualparams", type=Path, default=None, help="custom Qualparams CSV"
    )

    return parser


def _module_flags(args: argparse.Namespace) -> ModuleFlags:
    return ModuleFlags(
        vcg_calc_flag=not args.no_vcg_calc,
        lead_morph_flag=not args.no_lead_morph,
        vcg_morph_flag=not args.no_vcg_morph,
    )


def _run_batch(args: argparse.Namespace) -> int:
    try:
        aps = Annoparams.from_csv(args.annoparams) if args.annoparams else None
        qps = Qualparams.from_csv(args.qualparams) if args.qualparams else None
        # MATLAB defaults num_par_workers to Inf (all cores); mirror that.
        workers = args.workers if args.workers is not None else detect_num_cores()
        summary = run_batch(
            args.folder,
            format=args.format,
            output_ext=args.output_ext,
            note=args.note,
            workers=workers,
            aps=aps,
            qps=qps,
            flags=_module_flags(args),
            save_annotations=args.save_annotations,
            save_figures=args.save_figures,
            save_data=args.save_data,
        )
    except (NotImplementedError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(
        f"Processed {summary.num_processed}/{summary.num_files} ECGs "
        f"({summary.num_flagged} need quality review, {summary.num_errors} errors)"
    )
    print(f"  -> {summary.processed_path}")
    if summary.check_ecg_path is not None:
        print(f"  -> {summary.check_ecg_path}")
    if summary.errors_path is not None:
        print(f"  -> {summary.errors_path}")
    if summary.figures_dir is not None:
        print(f"  -> {summary.figures_dir}")
    if summary.data_dir is not None:
        print(f"  -> {summary.data_dir}")
    return 0


def _run_analyze(args: argparse.Namespace) -> int:
    try:
        ecg = ECG12.from_file(args.file, args.format)
        base_aps = (
            Annoparams.from_csv(args.annoparams) if args.annoparams else Annoparams()
        )
        # A co-located <name>.anno sidecar always overrides --annoparams.
        aps, ovrbeats, note_override = resolve_file_annoparams(args.file, base_aps)
        qps = Qualparams.from_csv(args.qualparams) if args.qualparams else Qualparams()
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    note = note_override or args.note
    flags = ModuleFlags()
    batchout = batch_calc(ecg, aps, qps, ovrbeats=ovrbeats)
    geh, lead_morph, vcg_morph = module_output(
        batchout.median_12L, batchout.medianvcg1, batchout.medianbeat, aps, flags
    )
    ar = AnnoResult.from_result(
        filename=args.file.name, note=note, source=args.format or "auto",
        aps=aps, ecg_raw=ecg, batchout=batchout, geh=geh,
        lead_morph=lead_morph, vcg_morph=vcg_morph, now=datetime.now(),
    )  # fmt: skip
    header, rows = export_table([ar])

    if args.output is not None:
        write_processed(args.output, header, rows)
        print(f"  -> {args.output}")
    else:
        writer = csv.writer(sys.stdout)
        writer.writerow(header)
        for row in rows:
            writer.writerow(row)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point. Returns a process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "batch":
        return _run_batch(args)
    if args.command == "analyze":
        return _run_analyze(args)

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
