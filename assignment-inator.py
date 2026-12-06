"""Source-checkout entry point for running Assignment-Inator."""

import sys
from pathlib import Path


# Make the source-layout package importable without installation or PYTHONPATH setup.
SOURCE_ROOT = Path(__file__).resolve().parent / "src"
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))

from assignment_inator.cli import main


if __name__ == "__main__":
    raise SystemExit(main())
