"""Command-line entry point for braveheart.

Stage 1 provides only a stub: ``braveheart --help`` and ``braveheart --version``.
The real single-file / batch-folder subcommands land in Stage 8 (see ``PLAN.md``).
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from braveheart import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="braveheart",
        description=(
            "BraveHeart — ECG/VCG analysis (GEH, lead & VCG-loop morphology). "
            "Analysis subcommands are not implemented yet (see PLAN.md, Stage 8)."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point. Returns a process exit code."""
    parser = build_parser()
    parser.parse_args(argv)
    # No subcommands yet; print help so an argument-less invocation is useful.
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
