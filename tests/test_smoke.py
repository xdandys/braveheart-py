"""Stage-1 smoke tests: prove the scaffold, package data, and harness work.

No BraveHeart logic is exercised here — these keep the suite non-empty and green
and verify the plumbing (imports, ONNX load, preset CSV load, the golden helper,
the CLI stub) that every later stage depends on.
"""

from __future__ import annotations

import subprocess
import sys
from importlib.resources import as_file

import numpy as np
import pytest

import braveheart
from braveheart import cli
from braveheart.data import NNET_V2_FILENAME, net_path, preset_path
from tests.golden import assert_close

PRESET_CSVS = [
    "Annoparams.csv",
    "Qualparams.csv",
    "ecg_formats.csv",
    "generic_csv_params.csv",
    "quality_presets.csv",
    "search_presets.csv",
    "transform_mats.csv",
    "batch_settings.csv",
]


def test_package_imports_and_version() -> None:
    assert isinstance(braveheart.__version__, str)
    assert braveheart.__version__


def test_nnet_v2_loads_from_package_data() -> None:
    ort = pytest.importorskip("onnxruntime")
    with as_file(net_path(NNET_V2_FILENAME)) as onnx_path:
        assert onnx_path.is_file()
        sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    # The V2 net is a single-input sequence model.
    assert len(sess.get_inputs()) == 1
    assert len(sess.get_outputs()) >= 1


@pytest.mark.parametrize("name", PRESET_CSVS)
def test_preset_csv_resolves_and_reads(name: str) -> None:
    resource = preset_path(name)
    assert resource.is_file()
    text = resource.read_text(encoding="utf-8", errors="replace")
    assert text.strip(), f"{name} is empty"


def test_missing_asset_raises() -> None:
    with pytest.raises(FileNotFoundError):
        preset_path("does_not_exist.csv")


def test_assert_close_passes_within_tol() -> None:
    a = np.array([1.0, 2.0, 3.0])
    b = a + 1e-9
    max_delta = assert_close(a, b, tol=1e-6, name="within-tol")
    assert max_delta <= 1e-6


def test_assert_close_treats_matching_nan_as_equal() -> None:
    a = np.array([1.0, np.nan, 3.0])
    b = np.array([1.0, np.nan, 3.0])
    assert_close(a, b, tol=0.0, name="nan-match")


def test_assert_close_raises_past_tol() -> None:
    with pytest.raises(AssertionError, match=r"max\|Δ\|"):
        assert_close(np.array([0.0]), np.array([1.0]), tol=1e-3)


def test_cli_main_no_args_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    # No subcommands yet: an argument-less run prints help and exits 0.
    rc = cli.main([])
    assert rc == 0
    out = capsys.readouterr().out
    assert "braveheart" in out.lower()


def test_cli_help_flag_exits_zero() -> None:
    # argparse's --help action prints usage and raises SystemExit(0).
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["--help"])
    assert excinfo.value.code == 0


def test_cli_subprocess_help() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "braveheart.cli", "--help"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "usage" in result.stdout.lower()
