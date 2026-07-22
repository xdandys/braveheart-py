"""Frozen-bundle entry point — dispatches to the GUI or the CLI by exe name.

A single script backs both executables in the onedir bundle: PyInstaller builds
``braveheart-gui`` and ``braveheart`` from this one ``Analysis`` (so the heavy
dependency graph is analysed and collected exactly once). At launch we pick the
target ``main()`` from the basename of the running executable — ``*gui*`` gets the
PySide6 app, everything else gets the argparse CLI.

This file is only used by the PyInstaller build (``packaging/braveheart.spec``);
the normal source install still exposes ``braveheart`` / ``braveheart-gui`` via the
``[project.scripts]`` console-script entry points in ``pyproject.toml``.
"""

from __future__ import annotations

import os
import sys


def _dispatch() -> int:
    exe_name = os.path.basename(sys.argv[0]).lower()
    if "gui" in exe_name:
        from braveheart.gui.app import main
    else:
        from braveheart.cli import main
    return main()


if __name__ == "__main__":
    raise SystemExit(_dispatch())
