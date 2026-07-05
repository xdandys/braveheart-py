"""Tests for the format registry + dispatch (Stage 7a)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.core import ECG12
from braveheart.io import REGISTRY, load
from braveheart.io.registry import FormatSpec
from tests.golden import REPO_ROOT

EXAMPLE1 = REPO_ROOT / "original" / "Example ECGs" / "example1.xml"


def test_registry_has_implemented_formats() -> None:
    assert set(REGISTRY) == {
        "muse_xml",
        "braveheart_mat",
        "unformatted",
        "generic_csv",
        "physionet_csv",
        "bidmc_txt",
        "edf",
    }
    assert REGISTRY["muse_xml"].extensions == (".xml",)
    assert REGISTRY["braveheart_mat"].extensions == (".mat",)
    assert REGISTRY["unformatted"].extensions == (".txt",)
    assert REGISTRY["edf"].extensions == (".edf",)
    assert all(isinstance(s, FormatSpec) for s in REGISTRY.values())


def test_ambiguous_extensions_require_explicit_format(tmp_path: Any) -> None:
    """.csv (generic vs physionet) and .txt (bidmc vs unformatted) can't autodetect."""
    for ext in (".csv", ".txt"):
        p = tmp_path / f"data{ext}"
        p.write_text("0,0\n")
        with pytest.raises(ValueError, match="ambiguous"):
            load(p)


@pytest.mark.golden
def test_autodetect_matches_explicit(func_goldens_stage3: dict[str, Any]) -> None:
    auto = load(EXAMPLE1)  # infer muse_xml from .xml
    explicit = load(EXAMPLE1, "muse_xml")
    for name in ("I", "II", "V6"):
        assert np.array_equal(getattr(auto, name), getattr(explicit, name))
    assert auto.hz == 500


def test_unknown_format_raises() -> None:
    with pytest.raises(ValueError, match="unknown or unimplemented format"):
        load(EXAMPLE1, "philips_xml")


def test_unknown_extension_raises(tmp_path: Any) -> None:
    p = tmp_path / "data.bogus"
    p.write_text("nothing")
    with pytest.raises(ValueError, match="cannot infer format"):
        load(p)


def test_empties_check(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
    """A loader that returns an empty lead triggers the MATLAB 'no ECG data' error."""

    def empty_loader(_filename: Any) -> ECG12:
        z = np.array([], dtype=float)
        return ECG12.from_all("dummy", "mV", *([z] * 12))  # type: ignore[arg-type]

    from braveheart.io import registry as reg

    spec = FormatSpec("dummy", (".dummy",), 500, empty_loader)
    monkeypatch.setitem(reg.REGISTRY, "dummy", spec)
    p = tmp_path / "x.dummy"
    p.write_text("")
    with pytest.raises(ValueError, match="could not find ECG data"):
        load(p, "dummy")
