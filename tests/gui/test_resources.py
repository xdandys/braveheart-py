"""A1: packaged GUI resources parse and load."""

from __future__ import annotations

from braveheart.gui import resources


def test_ecg_formats_parsed() -> None:
    fmts = resources.ecg_formats()
    assert len(fmts) == 27  # the full catalog in ecg_formats.csv
    muse = fmts[0]
    assert muse.display_name == "MUSE .xml"
    assert muse.key == "muse_xml"
    assert muse.extension == ".xml"
    assert muse.default_hz == 500
    assert all(isinstance(f.default_hz, int) for f in fmts)


def test_available_ecg_formats_match_registry() -> None:
    from braveheart.io.registry import REGISTRY

    available = resources.available_ecg_formats()
    # Only formats with a backing loader are offered, and each maps to the registry.
    assert {f.key for f in available} == set(REGISTRY)
    assert available  # a proper, non-empty subset of the full catalog
    assert len(available) < len(resources.ecg_formats())


def test_transform_mats_parsed() -> None:
    assert resources.transform_mats() == ["Kors", "Dower"]


def test_search_presets_parsed() -> None:
    presets = resources.search_presets()
    assert [p.name for p in presets] == ["Standard", "PVCs", "BBB/Paced", "Bigeminy"]
    standard = presets[0]
    assert standard.pkthresh == 95
    assert standard.max_bpm == 150
    assert standard.st_end == 45


def test_app_version() -> None:
    from braveheart import __upstream_version__, __version__
    from braveheart.pipeline.annoresult import VERSION

    # app_version() is the port's own SemVer; the upstream/parity axis is separate
    # and is the single source of truth for the result-stamped VERSION.
    assert resources.app_version() == __version__
    assert resources.app_upstream_version() == __upstream_version__
    assert __upstream_version__ == VERSION == "1.8.1"


def test_app_icon(qapp: object) -> None:
    icon = resources.app_icon()
    assert not icon.isNull()


def test_logo_pixmaps(qapp: object) -> None:
    from braveheart.gui.theme import Theme

    light = resources.logo_pixmap(Theme.LIGHT)
    dark = resources.logo_pixmap(Theme.DARK)
    assert not light.isNull() and not dark.isNull()
    # Both wordmark bitmaps are 473x65.
    assert (light.width(), light.height()) == (473, 65)
    assert (dark.width(), dark.height()) == (473, 65)
