"""Command line for app/importers/loot.py (`make import-loot`)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.importers.loot import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
