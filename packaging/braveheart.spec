# PyInstaller build definition for the self-contained BraveHeart bundle.
#
# Produces a onedir bundle under dist/braveheart/ containing two executables that
# share one private Python runtime and one copy of every dependency:
#   * braveheart-gui  — windowed PySide6 app
#   * braveheart      — console CLI / batch runner
# Both are built from packaging/entry.py, which dispatches by executable name, so
# the (heavy) dependency graph is analysed and collected exactly once.
#
# Build:  uv run pyinstaller packaging/braveheart.spec --noconfirm
# See doc/ and the release workflow (.github/workflows/release.yml) for CI usage.

from pathlib import Path

from PyInstaller.utils.hooks import (
    collect_all,
    collect_data_files,
    collect_submodules,
)

# --- Data: the vendored package assets ------------------------------------------
# Everything the app loads via importlib.resources — the 3.3 MB MedianAnnoNetV2.onnx
# net, the preset CSVs (data/*.csv), and the GUI PNGs (gui/resources/*). Without
# this the frozen app crashes the first time it annotates a beat.
datas = collect_data_files("braveheart")

# --- Binaries + hidden imports for packages PyInstaller can't fully auto-collect -
# onnxruntime and imageio_ffmpeg ship native payloads that the import graph does NOT
# discover on its own — the ORT provider .so/.dll and a ~70 MB bundled ffmpeg — so we
# force-collect them. The other C-extension deps (scipy, pyedflib, pywt, shapely,
# numpy) are found via the module graph + PyInstaller's built-in hooks; collect_all on
# scipy in particular is avoided because it also drags in scipy's test tree (~100 MB).
binaries = []
hiddenimports = []
for pkg in ("onnxruntime", "imageio_ffmpeg"):
    pkg_datas, pkg_binaries, pkg_hidden = collect_all(pkg)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden

# PyOpenGL (pulled in by pyqtgraph.opengl for the 3D VCG-loop views) picks its
# platform backend — OpenGL.platform.egl / glx / win32 — by *dynamic* import, so the
# module graph never sees those submodules and PyInstaller bundles none of them,
# leaving the platform loader with nothing to call at startup. Force-collect every
# OpenGL submodule (all platform backends + the arrays format handlers) so the GUI
# starts on any target's display stack.
hiddenimports += collect_submodules("OpenGL")

# Trim clearly-unused stdlib/Qt weight. Keep this conservative — only things we know
# the app never touches. (Qt WebEngine/Quick/3D/Multimedia are not used by the GUI.)
excludes = [
    "tkinter",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtQuick",
    "PySide6.QtQml",
    "PySide6.Qt3DCore",
    "PySide6.QtMultimedia",
]

# Optional Windows exe icon (cosmetic). Present only if generated; build works without.
_icon = Path(SPECPATH) / "braveheart.ico"
icon = str(_icon) if _icon.is_file() else None

a = Analysis(
    ["entry.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=excludes,
    noarchive=False,
)

pyz = PYZ(a.pure)

exe_gui = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="braveheart-gui",
    console=False,  # windowed — no console popup on Windows
    icon=icon,
)

exe_cli = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="braveheart",
    console=True,  # CLI needs a console
    icon=icon,
)

coll = COLLECT(
    exe_gui,
    exe_cli,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="braveheart",
)
