"""CLI tests for custom ``--annoparams`` / ``--qualparams`` (and sidecar precedence).

Covers the Stage-8b CLI parameter-customization feature: both ``analyze`` and
``batch`` accept a custom Annoparams/Qualparams CSV, and a co-located
``<basename>.anno`` sidecar always overrides ``--annoparams`` (the load-bearing
precedence rule). A distinctive, easy-to-read signal is the VCG transform matrix:
Kors (default) vs Dower produce clearly different ``svg_x`` (~100 vs ~82 on
``example1``), so the effective transform is observable in the output row.
"""

from __future__ import annotations

import csv
import shutil
from pathlib import Path

import pytest

from braveheart.cli import main as cli_main
from braveheart.core import ECG12, Annoparams
from braveheart.metrics import Qualparams
from braveheart.pipeline import batch_calc
from tests.golden import MUSE_DIR

# svg_x on example1: Kors ~100.1, Dower ~81.7. A midpoint cleanly separates them.
_SPLIT = 90.0


@pytest.fixture
def ecg(tmp_path: Path) -> Path:
    """A temp copy of example1.xml (isolated so we can drop sidecars next to it)."""
    dst = tmp_path / "example1.xml"
    shutil.copy(MUSE_DIR / "example1.xml", dst)
    return dst


def _write_annoparams(path: Path, transform: str) -> Path:
    """A minimal 2-column Annoparams CSV overriding only the transform matrix."""
    path.write_text(f"transform_matrix_str,{transform}\n")
    return path


def _analyze_row(argv: list[str], out: Path) -> dict[str, str]:
    rc = cli_main([*argv, "-o", str(out)])
    assert rc == 0
    rows = list(csv.reader(out.read_text().splitlines()))
    return dict(zip(rows[0], rows[1], strict=True))


# -- analyze --annoparams -----------------------------------------------------


def test_analyze_annoparams_changes_output(ecg: Path, tmp_path: Path) -> None:
    """``--annoparams`` (Dower) shifts svg_x away from the Kors default."""
    default = _analyze_row(
        ["analyze", str(ecg), "--format", "muse_xml"], tmp_path / "def.csv"
    )
    dower = _write_annoparams(tmp_path / "dower.csv", "Dower")
    custom = _analyze_row(
        ["analyze", str(ecg), "--format", "muse_xml", "--annoparams", str(dower)],
        tmp_path / "dow.csv",
    )
    assert float(default["svg_x"]) > _SPLIT  # Kors
    assert float(custom["svg_x"]) < _SPLIT  # Dower


def test_analyze_sidecar_overrides_annoparams(ecg: Path, tmp_path: Path) -> None:
    """A co-located .anno sidecar (Dower) wins over ``--annoparams`` (Kors)."""
    # Sidecar carries Dower params only (no beats).
    Annoparams(transform_matrix_str="Dower").to_file(ecg.with_suffix(".anno"))
    kors = _write_annoparams(tmp_path / "kors.csv", "Kors")
    row = _analyze_row(
        ["analyze", str(ecg), "--format", "muse_xml", "--annoparams", str(kors)],
        tmp_path / "out.csv",
    )
    assert (
        float(row["svg_x"]) < _SPLIT
    )  # Dower from the sidecar, not Kors from the flag
    assert row["note"] == "single"  # no beats in the sidecar -> note unchanged


def test_analyze_sidecar_with_beats_note_manual(ecg: Path, tmp_path: Path) -> None:
    """A sidecar carrying beats routes analyze through the manual path (note=manual)."""
    loaded = ECG12.from_file(ecg)
    bo = batch_calc(loaded, Annoparams(), Qualparams())
    Annoparams().to_file(ecg.with_suffix(".anno"), bo.beats_final)
    row = _analyze_row(
        ["analyze", str(ecg), "--format", "muse_xml"], tmp_path / "out.csv"
    )
    assert row["note"] == "manual"


def test_analyze_bad_annoparams_path(
    ecg: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A missing ``--annoparams`` file exits 2 with an error on stderr."""
    rc = cli_main(
        ["analyze", str(ecg), "--format", "muse_xml", "--annoparams", "nope.csv"]
    )
    assert rc == 2
    assert "error" in capsys.readouterr().err.lower()


# -- batch --annoparams / --qualparams ----------------------------------------


def _batch_folder(tmp_path: Path) -> Path:
    folder = tmp_path / "ecgs"
    folder.mkdir()
    for i in range(1, 5):
        shutil.copy(MUSE_DIR / f"example{i}.xml", folder / f"example{i}.xml")
    return folder


def _processed_rows(folder: Path) -> dict[str, dict[str, str]]:
    (path,) = folder.glob("processed_ecgs_*.csv")
    rows = list(csv.reader(path.read_text().splitlines()))
    header = rows[0]
    return {r[0]: dict(zip(header, r, strict=True)) for r in rows[1:]}


def test_batch_annoparams(tmp_path: Path) -> None:
    """``batch --annoparams`` (Dower) reaches every row as the default params."""
    folder = _batch_folder(tmp_path)
    dower = _write_annoparams(tmp_path / "dower.csv", "Dower")
    rc = cli_main(
        ["batch", str(folder), "--format", "muse_xml", "--annoparams", str(dower),
         "--workers", "1"]
    )  # fmt: skip
    assert rc == 0
    assert float(_processed_rows(folder)["example1.xml"]["svg_x"]) < _SPLIT  # Dower


def test_batch_sidecar_overrides_annoparams(tmp_path: Path) -> None:
    """A per-file .anno sidecar overrides the batch-wide ``--annoparams``."""
    folder = _batch_folder(tmp_path)
    # Sidecar for example1 = Kors; batch-wide --annoparams = Dower.
    Annoparams(transform_matrix_str="Kors").to_file(folder / "example1.anno")
    dower = _write_annoparams(tmp_path / "dower.csv", "Dower")
    rc = cli_main(
        ["batch", str(folder), "--format", "muse_xml", "--annoparams", str(dower),
         "--workers", "1"]
    )  # fmt: skip
    assert rc == 0
    rows = _processed_rows(folder)
    assert float(rows["example1.xml"]["svg_x"]) > _SPLIT  # Kors from the sidecar
    assert float(rows["example2.xml"]["svg_x"]) < _SPLIT  # Dower from the flag


def test_batch_qualparams_flags(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A strict ``--qualparams`` heart-rate window flags the otherwise-clean corpus."""
    folder = _batch_folder(tmp_path)
    strict = tmp_path / "strict.csv"
    strict.write_text("hr,200,201\n")  # no ECG here sits in 200-201 bpm -> all flagged
    rc = cli_main(
        ["batch", str(folder), "--format", "muse_xml", "--qualparams", str(strict),
         "--workers", "1"]
    )  # fmt: skip
    assert rc == 0
    assert "need quality review" in capsys.readouterr().out
    assert list(folder.glob("check_ecg_list_*.csv"))  # flagged file now written


def test_batch_bad_qualparams_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _batch_folder(tmp_path)
    rc = cli_main(
        ["batch", str(folder), "--format", "muse_xml", "--qualparams", "nope.csv"]
    )
    assert rc == 2
    assert "error" in capsys.readouterr().err.lower()
