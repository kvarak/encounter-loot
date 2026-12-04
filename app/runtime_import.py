"""Run-time import: fetch the source sheets while the app runs, and keep the last good import in a cache.

The data folder holds the custom data (created_* items, word tables). Imported data (dnd_* and
import_* item files, word_tables/imported) comes from the sheets:

- At start, the app combines the data folder with the last good import in IMPORT_CACHE_DIR, if any.
  Without a cache it uses the data folder as it is.
- With IMPORT_AT_RUNTIME=1, a background thread imports the equipment sheet, the rules pages
  (downloaded from GitHub) and the loot generator sheets into a scratch copy, every IMPORT_EVERY_HOURS
  hours (default 24): the first time soon after start, or when the cached import gets that old.
  The reload link does the same on demand.
- New data is used, and saved to the cache, only if it loads without errors; otherwise the current
  data stays and the error is shown in the data status.
"""

import logging
import os
import shutil
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from app.importers import equipment, loot
from app.loaders import load_catalog
from app.models import Catalog

logger = logging.getLogger("encounter_loot.import")
FIRST_DELAY_SECONDS = 5  # let the app finish starting before the first import
COOLDOWN_SECONDS = 300  # a reload asked for sooner after the last attempt is ignored (the site is public)
IMPORTED_ITEMS = ("dnd_*.csv", "import_*.csv")
IMPORTED_WORDS = (Path("word_tables") / "imported", Path("word_tables") / "varlyn")
STAMP = "imported_at"
VERSION_FILE = "version"
# Raise when the importers' output changes, so caches written by older importers are ignored.
IMPORT_VERSION = "12"

# The loot generator's Google Sheets, counted in the data status (the Varlyn equipment sheet is the Varlyn source).
SHEET_SOURCES = list(loot.SHEET_TITLES.values())


@dataclass
class DataStatus:
    source: str  # "repository", "cache" or "live import"
    loaded_at: datetime
    items: int
    sources: list[str] = field(default_factory=lambda: list(SHEET_SOURCES))  # loot sheet names
    last_attempt: datetime | None = None
    last_error: str = ""
    running: bool = False


class ImportFailed(Exception):
    """The fresh data could not be fetched or does not load cleanly; the current data stays."""


def cache_dir_from_env() -> Path | None:
    value = os.environ.get("IMPORT_CACHE_DIR", "")
    return Path(value) if value else None


def imported_files(data: Path) -> list[Path]:
    """Imported files in a data folder, relative to it."""
    items = [p for pattern in IMPORTED_ITEMS for p in (data / "items").rglob(pattern)]
    words = [p for folder in IMPORTED_WORDS for p in (data / folder).rglob("*.csv")]
    return sorted(p.relative_to(data) for p in items + words)


def combined(base: Path, imports: Path | None) -> Path:
    """A scratch copy of base whose imported files are replaced by those in imports (if given)."""
    target = Path(tempfile.mkdtemp(prefix="encounter-loot-data-"))
    shutil.copytree(base, target, dirs_exist_ok=True)
    if imports is not None:
        for path in imported_files(target):
            (target / path).unlink()
        for path in imported_files(imports):
            (target / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(imports / path, target / path)
    return target


def save_imports(data: Path, cache: Path, imported_at: datetime) -> None:
    """Copy the imported files to cache/current, replacing the previous import in one step."""
    cache.mkdir(parents=True, exist_ok=True)
    staging, current, old = cache / "next", cache / "current", cache / "old"
    shutil.rmtree(staging, ignore_errors=True)
    for path in imported_files(data):
        (staging / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(data / path, staging / path)
    (staging / STAMP).write_text(imported_at.isoformat())
    (staging / VERSION_FILE).write_text(IMPORT_VERSION)
    shutil.rmtree(old, ignore_errors=True)
    if current.exists():
        current.rename(old)
    staging.rename(current)
    shutil.rmtree(old, ignore_errors=True)


def cache_is_current(current: Path) -> bool:
    version = current / VERSION_FILE
    return version.exists() and version.read_text().strip() == IMPORT_VERSION


def load_starting_data(base: Path, cache: Path | None) -> tuple[Catalog, DataStatus]:
    """The data to start with: the data folder plus the cached import when there is a good one."""
    current = cache / "current" if cache else None
    if current is not None and (current / STAMP).exists() and not cache_is_current(current):
        logger.warning("cached import is from an older importer, starting from the data folder")
    elif current is not None and (current / STAMP).exists():
        folder = combined(base, current)
        try:
            catalog = load_catalog(folder)
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        if not catalog.errors:
            imported_at = datetime.fromisoformat((current / STAMP).read_text().strip())
            return catalog, DataStatus("cache", imported_at, len(catalog.items))
        logger.warning("cached import has data errors, starting from the data folder: %s", catalog.errors[0])
    catalog = load_catalog(base)
    return catalog, DataStatus("repository", datetime.now(timezone.utc), len(catalog.items))


def import_fresh(base: Path, cache: Path | None = None, log: Callable[[str], None] = logger.info) -> Catalog:
    """Import all sheets on top of base, load the result and, if it is good, save it to the cache."""
    folder = combined(base, None)
    try:
        for path in imported_files(folder):  # start clean: only what the sheets hold now
            (folder / path).unlink()
        equipment.run(folder, rules_dir=None, log=log)
        loot.run(folder, log=log)
        catalog = load_catalog(folder)
        if catalog.errors:
            raise ImportFailed(f"{len(catalog.errors)} data errors, first: {catalog.errors[0].message}")
        if cache is not None:
            save_imports(folder, cache, datetime.now(timezone.utc))
        return catalog
    finally:
        shutil.rmtree(folder, ignore_errors=True)


class RuntimeImporter:
    """Refreshes the data now and then, handing each good catalog to `use`."""

    def __init__(self, base: Path, use: Callable[[Catalog], None], status: DataStatus, every_hours: float = 24,
                 cache: Path | None = None):
        self.base, self.use, self.status, self.every_hours, self.cache = base, use, status, every_hours, cache
        self.stopped = threading.Event()
        self.lock = threading.Lock()  # one import at a time

    def refresh(self, importer: Callable[[Path, Path | None], Catalog] = import_fresh) -> bool:
        if not self.lock.acquire(blocking=False):
            return False
        self.status.running, self.status.last_attempt = True, datetime.now(timezone.utc)
        try:
            catalog = importer(self.base, self.cache)
        except Exception as exc:  # network, sheet layout or data errors: keep what we have
            self.status.last_error = f"{type(exc).__name__}: {exc}"[:300]
            logger.warning("run-time import failed, keeping the current data: %s", self.status.last_error)
            return False
        finally:
            self.status.running = False
            self.lock.release()
        self.use(catalog)
        self.status.source, self.status.loaded_at = "live import", datetime.now(timezone.utc)
        self.status.items, self.status.last_error = len(catalog.items), ""
        logger.info("run-time import done: %d items", len(catalog.items))
        return True

    def reload_soon(self) -> bool:
        """Start an import in the background, unless one is running or the last attempt was very recent."""
        last = self.status.last_attempt
        if self.status.running or (last and (datetime.now(timezone.utc) - last).total_seconds() < COOLDOWN_SECONDS):
            return False
        self.status.running = True  # shown at once, before the thread gets going
        threading.Thread(target=self.refresh, name="runtime-import-reload", daemon=True).start()
        return True

    def first_wait(self, now: datetime | None = None) -> float:
        """Seconds until the first import: soon after start, or when a cached import gets old."""
        if self.status.source != "cache":
            return FIRST_DELAY_SECONDS
        age = ((now or datetime.now(timezone.utc)) - self.status.loaded_at).total_seconds()
        return max(FIRST_DELAY_SECONDS, self.every_hours * 3600 - age)

    def start(self) -> threading.Thread:
        def loop() -> None:
            if self.stopped.wait(self.first_wait()):
                return
            while True:
                self.refresh()
                if self.stopped.wait(self.every_hours * 3600):
                    return

        thread = threading.Thread(target=loop, name="runtime-import", daemon=True)
        thread.start()
        return thread
