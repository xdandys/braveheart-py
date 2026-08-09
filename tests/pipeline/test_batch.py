"""End-to-end test for the Stage-8b batch runner (``run_batch``) + CLI.

Runs ``run_batch`` over a temp copy of the four example MUSE-XML ECGs and checks:
the ``processed_ecgs`` CSV shape + that its metric columns carry the same numbers as
``pipeline_example{1..4}.mat`` (reusing the Stage-8a tolerances); that the
``errors`` side file appears (no header, ``[filename, message]``) for a bad file and
is absent otherwise; the ``check_ecg_list`` file is absent (the clean corpus is
unflagged); the serial and parallel paths agree; the ``.anno`` manual path tags the
row ``note='manual'``; ``output_ext='.xlsx'`` writes a real workbook (bad extensions
raise ``ValueError``); and the CLI ``batch`` entry point runs.
"""

from __future__ import annotations

import csv
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from braveheart.cli import main as cli_main
from braveheart.core import ECG12, Annoparams
from braveheart.metrics import Qualparams
from braveheart.pipeline import batch_calc, detect_num_cores, run_batch
from braveheart.pipeline.annoresult import build_header
from tests.golden import MUSE_DIR, assert_close

EXAMPLE_DIR = MUSE_DIR
_NOW = datetime(2026, 7, 5, 12, 0)
METRIC_TOL = 1e-9

# MATLAB-parity(1.8.2): the goldens are 1.8.1-generated; the 1.8.2 baseline-anchor
# swap moves example 2's 12L baseline by <=9.2e-4 mV, so the 12L-derived columns
# get a measured bound (worst observed 2.2e-4) here. This is only the CSV plumbing
# smoke test — full-strength 1e-9 parity for these metrics is kept by the bridged
# comparison in test_batch_calc.py; see doc/PARITY.md.
_ANCHOR_TOL = 1e-3
_ANCHOR_COLS = frozenset({"L1_r_wave", "cornell_lvh_mv", "TCRT"})

# Representative metric columns to cross-check against pipeline_example goldens:
# (header column name, golden struct key, field name).
_METRIC_CHECKS = [
    ("svg_x", "geh"),
    ("sai_vm", "geh"),
    ("L1_r_wave", "lead_morph"),
    ("cornell_lvh_mv", "lead_morph"),
    ("TCRT", "vcg_morph"),
    ("qrsloop_perimeter", "vcg_morph"),
]


@pytest.fixture
def ecg_folder(tmp_path: Path) -> Path:
    """A temp folder holding a copy of the four example XMLs."""
    for i in range(1, 5):
        shutil.copy(EXAMPLE_DIR / f"example{i}.xml", tmp_path / f"example{i}.xml")
    return tmp_path


def _read_csv(path: Path) -> list[list[str]]:
    with path.open(newline="") as fh:
        return list(csv.reader(fh))


def test_run_batch_processed_csv(ecg_folder: Path) -> None:
    """Clean corpus -> a processed_ecgs CSV with header + 4 rows, no side files."""
    summary = run_batch(ecg_folder, format="muse_xml", now=_NOW)
    assert summary.num_files == summary.num_processed == 4
    assert summary.num_errors == 0 and summary.num_flagged == 0
    assert summary.check_ecg_path is None and summary.errors_path is None

    rows = _read_csv(summary.processed_path)
    assert len(rows) == 5  # header + 4
    assert rows[0] == build_header()
    filenames = {r[0] for r in rows[1:]}
    assert filenames == {f"example{i}.xml" for i in range(1, 5)}


@pytest.mark.golden
def test_run_batch_metric_columns(
    ecg_folder: Path, pipeline_goldens: dict[int, dict[str, Any]]
) -> None:
    """The CSV metric columns reproduce the pipeline goldens end-to-end."""
    summary = run_batch(ecg_folder, format="muse_xml", now=_NOW)
    rows = _read_csv(summary.processed_path)
    header = rows[0]
    by_name = {r[0]: r for r in rows[1:]}

    for i in range(1, 5):
        row = by_name[f"example{i}.xml"]
        g = pipeline_goldens[i]
        for col, struct_key in _METRIC_CHECKS:
            actual = float(row[header.index(col)])
            expected = float(getattr(g[struct_key], col))
            tol = _ANCHOR_TOL if col in _ANCHOR_COLS else METRIC_TOL
            assert_close(actual, expected, tol, f"ex{i}:{col}")


def test_run_batch_errors_file(ecg_folder: Path) -> None:
    """A malformed file lands in errors (no header, [name, message]); row dropped."""
    (ecg_folder / "broken.xml").write_text("not an ecg")
    summary = run_batch(ecg_folder, format="muse_xml", now=_NOW)
    assert summary.num_files == 5 and summary.num_processed == 4
    assert summary.num_errors == 1 and summary.errors_path is not None

    err_rows = _read_csv(summary.errors_path)
    assert len(err_rows) == 1
    assert err_rows[0][0] == "broken.xml" and len(err_rows[0]) == 2
    assert err_rows[0][1]  # non-empty message


def test_run_batch_parallel_matches_serial(ecg_folder: Path) -> None:
    """workers>1 (ProcessPoolExecutor) produces the same rows as serial."""
    s_serial = run_batch(ecg_folder, format="muse_xml", now=_NOW, workers=1)
    serial = {r[0]: r for r in _read_csv(s_serial.processed_path)[1:]}
    s_serial.processed_path.unlink()

    s_par = run_batch(ecg_folder, format="muse_xml", now=_NOW, workers=2)
    parallel = {r[0]: r for r in _read_csv(s_par.processed_path)[1:]}

    assert serial.keys() == parallel.keys()
    for name in serial:
        # Skip proc_time (col 4) which is stamped per-row at wall-clock time.
        assert serial[name][:4] == parallel[name][:4]
        assert serial[name][5:] == parallel[name][5:]


def test_run_batch_manual_anno(ecg_folder: Path) -> None:
    """An .anno sidecar routes the file through the manual (ovrbeats) path."""
    # Build a real annotation for example1 and write its .anno sidecar.
    ecg = ECG12.from_file(ecg_folder / "example1.xml")
    bo = batch_calc(ecg, Annoparams(), Qualparams())
    Annoparams().to_file(ecg_folder / "example1.anno", bo.beats_final)

    summary = run_batch(ecg_folder, format="muse_xml", now=_NOW)
    rows = _read_csv(summary.processed_path)
    by_name = {r[0]: r for r in rows[1:]}
    # note column (index 2): example1 == 'manual', the rest == 'batch'.
    assert by_name["example1.xml"][2] == "manual"
    assert by_name["example2.xml"][2] == "batch"


def test_run_batch_xlsx_output(ecg_folder: Path) -> None:
    """output_ext='.xlsx' writes a real workbook with the same header + 4 rows."""
    import openpyxl

    (ecg_folder / "broken.xml").write_text("not an ecg")
    summary = run_batch(ecg_folder, format="muse_xml", output_ext=".xlsx", now=_NOW)
    assert summary.processed_path.suffix == ".xlsx"
    assert not list(ecg_folder.glob("*.csv"))  # nothing fell back to csv

    ws = openpyxl.load_workbook(summary.processed_path).active
    rows = list(ws.iter_rows(values_only=True))
    assert len(rows) == 5  # header + 4
    assert list(rows[0]) == build_header()
    assert {r[0] for r in rows[1:]} == {f"example{i}.xml" for i in range(1, 5)}

    # The errors side file is an xlsx too ([name, message], no header).
    assert summary.errors_path is not None and summary.errors_path.suffix == ".xlsx"
    err = list(
        openpyxl.load_workbook(summary.errors_path).active.iter_rows(values_only=True)
    )
    assert len(err) == 1 and err[0][0] == "broken.xml" and err[0][1]


def test_run_batch_bad_output_ext(ecg_folder: Path) -> None:
    with pytest.raises(ValueError, match="output_ext"):
        run_batch(ecg_folder, format="muse_xml", output_ext=".txt")


# -- H5: Figs / Data / progress / cancel -------------------------------------------


def test_run_batch_save_figures(ecg_folder: Path) -> None:
    """save_figures writes one summary PNG per file into figures_<ts>/."""
    summary = run_batch(ecg_folder, format="muse_xml", now=_NOW, save_figures=True)
    assert summary.figures_dir is not None and summary.figures_dir.is_dir()
    pngs = sorted(p.name for p in summary.figures_dir.glob("*.png"))
    assert pngs == [f"example{i}.png" for i in range(1, 5)]
    for p in summary.figures_dir.glob("*.png"):
        assert p.stat().st_size > 0
    # The clean corpus is unflagged, so the check-ecg figures dir is removed.
    assert not list(ecg_folder.glob("figures_*_check_ecg_list"))


def test_run_batch_save_data(ecg_folder: Path) -> None:
    """save_data writes one .mat bundle per file into data_<ts>/."""
    summary = run_batch(ecg_folder, format="muse_xml", now=_NOW, save_data=True)
    assert summary.data_dir is not None and summary.data_dir.is_dir()
    mats = sorted(p.name for p in summary.data_dir.glob("*.mat"))
    assert mats == [f"example{i}.mat" for i in range(1, 5)]


def test_run_batch_progress_and_cancel(ecg_folder: Path) -> None:
    """progress fires once per processed file; should_cancel stops early."""
    seen: list[tuple[int, int, str]] = []
    run_batch(
        ecg_folder, format="muse_xml", now=_NOW,
        progress=lambda done, total, name: seen.append((done, total, name)),
    )  # fmt: skip
    assert len(seen) == 4
    assert [s[0] for s in seen] == [1, 2, 3, 4]
    assert all(s[1] == 4 for s in seen)

    # Cancel is polled at the top of each file: True from the 2nd poll → 1 processed.
    calls = {"n": 0}

    def cancel() -> bool:
        calls["n"] += 1
        return calls["n"] >= 2

    summary = run_batch(
        ecg_folder, format="muse_xml", now=_NOW, workers=1, should_cancel=cancel
    )
    assert summary.num_processed == 1


def test_detect_num_cores() -> None:
    assert detect_num_cores() >= 1


def test_cli_batch(ecg_folder: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The CLI ``batch`` subcommand runs and writes a processed_ecgs CSV."""
    rc = cli_main(["batch", str(ecg_folder), "--format", "muse_xml"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Processed 4/4 ECGs" in out
    assert list(ecg_folder.glob("processed_ecgs_*.csv"))


def test_cli_analyze(capsys: pytest.CaptureFixture[str]) -> None:
    """The CLI ``analyze`` subcommand prints a header + one row."""
    rc = cli_main(["analyze", str(EXAMPLE_DIR / "example1.xml")])
    assert rc == 0
    lines = capsys.readouterr().out.splitlines()
    header, row = next(csv.reader([lines[0]])), next(csv.reader([lines[1]]))
    assert len(header) == 438 and len(row) == 438
    assert row[0] == "example1.xml"


def test_cli_batch_bad_format(
    ecg_folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc = cli_main(["batch", str(ecg_folder), "--format", "not_a_format"])
    assert rc == 2
    assert "error" in capsys.readouterr().err.lower()
