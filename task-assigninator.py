"""Compatibility entry point for running Task Assigninator from a checkout."""

import sys
from pathlib import Path


# Make the source-layout package importable without installation or PYTHONPATH setup.
SOURCE_ROOT = Path(__file__).resolve().parent / "src"
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))

from task_assigninator.cli import main


if __name__ == "__main__":
    raise SystemExit(main())
