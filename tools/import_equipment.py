"""Command line for app/importers/equipment.py (`make import-equipment`)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.importers.equipment import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
