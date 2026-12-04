"""Load and validate the data folder (items and word tables) into a Catalog.

Loading never raises for bad data. Every problem becomes a ValidationIssue, and
invalid records are left out, so the rest of the app can trust everything that is
in the Catalog.
"""

import csv
import os
from pathlib import Path
from typing import Any

from app.models import FLASKS, USAGE_DICE, Catalog, Item, ValidationIssue, Word, WordTable
from app.name_templates import TABLE_ID, check_syntax, is_template, matching_items, references, variety
from app.weights import FILE as WEIGHTS_FILE, load_weights

ITEM_COLUMNS = (
    "id", "name", "category", "subtype", "rarity", "value_gp",
    "requires_attunement", "equippable", "usable_by", "tags",
)
ITEM_OPTIONAL = ("plural", "weight_lb", "notes", "usage_die", "flask", "effects")
WORD_COLUMNS = ("text", "weight")
WORD_OPTIONAL = ("value_gp", "value_multiplier", "notes", "effects")

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def data_dir_from_env() -> Path:
    return Path(os.environ.get("DATA_DIR") or DEFAULT_DATA_DIR)


def load_catalog(data_dir: Path | str | None = None) -> Catalog:
    """Load the data folder; defaults to $DATA_DIR, then ./data in the project."""
    return _Loader(Path(data_dir) if data_dir else data_dir_from_env()).load()


# --- small parsing helpers (raise ValueError with a readable message) ---


def _split(value: str) -> list[str]:
    return [part.strip() for part in value.split(";") if part.strip()]


def _bool(value: str, column: str) -> bool:
    text = value.strip().lower()
    if text in ("true", "yes", "1"):
        return True
    if text in ("false", "no", "0"):
        return False
    raise ValueError(f"'{column}' must be true or false, got {value!r}")


def _int(value: str, column: str) -> int:
    try:
        return int(value)
    except ValueError:
        raise ValueError(f"'{column}' must be an integer, got {value!r}") from None


def _float(value: str, column: str, default: float | None = None) -> float:
    if value.strip() == "" and default is not None:
        return default
    try:
        number = float(value)
    except ValueError:
        raise ValueError(f"'{column}' must be a number, got {value!r}") from None
    if number < 0:
        raise ValueError(f"'{column}' cannot be negative, got {value!r}")
    return number


def _usage_dice(value: Any, field: str, allowed=USAGE_DICE) -> list[str] | None:
    """A usage die or list of usage dice, e.g. "d8" or ["d6", "d8"]."""
    if value is None:
        return None
    dice = [value] if isinstance(value, str) else value
    if not isinstance(dice, list) or not dice or any(d not in allowed for d in dice):
        raise ValueError(f"'{field}' must be one of {', '.join(allowed)} or a list of them, got {value!r}")
    return dice




def placeholder_problem(catalog: Catalog, text: str) -> str | None:
    """Why a name or note cannot be filled in from the catalog, or None."""
    try:
        parsed = references(text)
        check_syntax(text)
    except ValueError as exc:
        return str(exc)
    for reference in parsed:
        if reference.table and reference.table not in catalog.word_tables:
            return f"unknown word table '{reference.table}'"
        if reference.filters and not matching_items(catalog, reference):
            filters = " ".join(f"{k}={v}" for k, v in reference.filters)
            return f"no plain items (without placeholders or dice) match [{filters}]"
    return None


def apply_weights(catalog: Catalog, data_dir: Path) -> None:
    """Read data/weights.toml again into a loaded catalog (its problems replace the earlier ones)."""
    catalog.weights, problems = load_weights(data_dir)
    catalog.issues = [i for i in catalog.issues if i.source != WEIGHTS_FILE]
    problems += [f"flasks.dice.{die}: flask dice are {', '.join(FLASKS)}" for die in catalog.weights.flask_dice
                 if die not in FLASKS]
    catalog.issues += [ValidationIssue("error", WEIGHTS_FILE, p) for p in problems]
    catalog.item_weights = {i.id: variety(i, catalog) for i in catalog.items.values()}

class _Loader:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.catalog = Catalog()

    def error(self, source: str, message: str) -> None:
        self.catalog.issues.append(ValidationIssue("error", source, message))

    def warning(self, source: str, message: str) -> None:
        self.catalog.issues.append(ValidationIssue("warning", source, message))

    def rel(self, path: Path) -> str:
        return str(path.relative_to(self.data_dir))

    def load(self) -> Catalog:
        if not self.data_dir.is_dir():
            self.error(str(self.data_dir), "data folder not found")
            return self.catalog
        self.load_csv_folder("items", ITEM_COLUMNS, ITEM_OPTIONAL, self.parse_item, self.catalog.items)
        self.load_word_tables()
        self.check_placeholders()
        apply_weights(self.catalog, self.data_dir)
        return self.catalog

    def read_csv(self, path: Path, required: tuple[str, ...], optional: tuple[str, ...]) -> list[tuple[str, dict]]:
        """Rows of one CSV file as (source, row) with stripped values; bad files and rows are reported."""
        with path.open(newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            header = [c.strip() for c in reader.fieldnames or []]
            reader.fieldnames = header
            missing = [c for c in required if c not in header]
            if missing:
                self.error(self.rel(path), f"invalid CSV header, missing columns: {', '.join(missing)}")
                return []
            unknown = [c for c in header if c not in required and c not in optional]
            if unknown:
                self.warning(self.rel(path), f"unknown column(s) ignored: {', '.join(unknown)}")
            try:
                rows = list(reader)
            except csv.Error as exc:
                self.error(self.rel(path), f"malformed CSV: {exc}")
                return []
        result = []
        for line, row in enumerate(rows, start=2):
            source = f"{self.rel(path)}:{line}"
            if None in row or None in row.values():
                self.error(source, "wrong number of columns")
                continue
            result.append((source, {key: value.strip() for key, value in row.items()}))
        return result

    def load_csv_folder(
        self, folder: str, required: tuple[str, ...], optional: tuple[str, ...], parse_row, target: dict
    ) -> None:
        sources: dict[str, str] = {}
        base = self.data_dir / folder
        for path in sorted(base.rglob("*.csv"), key=lambda p: (len(p.parts), p)):
            group = path.relative_to(base).parts[0] if len(path.relative_to(base).parts) > 1 else path.stem
            for source, row in self.read_csv(path, required, optional):
                try:
                    record = parse_row(row)
                except ValueError as exc:
                    self.error(source, str(exc))
                    continue
                if record.id in target:
                    self.error(source, f"duplicate id '{record.id}' (first defined in {sources[record.id]})")
                    continue
                if isinstance(record, Item):
                    record.source = group  # the kind folder (items/weapons/...), or the file name at the top level
                    record.origin = path.stem
                target[record.id] = record
                sources[record.id] = source

    @staticmethod
    @staticmethod
    def parse_item(row: dict[str, str]) -> Item:
        if not row["id"]:
            raise ValueError("missing id")
        return Item(
            id=row["id"],
            name=row["name"] or row["id"],
            category=row["category"],
            subtype=row["subtype"],
            rarity=row["rarity"],
            value_gp=_float(row["value_gp"], "value_gp"),
            requires_attunement=_bool(row["requires_attunement"], "requires_attunement"),
            equippable=_bool(row["equippable"], "equippable"),
            usable_by=_split(row["usable_by"]),
            tags=_split(row["tags"]),
            plural=row.get("plural", ""),
            weight_lb=_float(row.get("weight_lb", ""), "weight_lb", default=0.0),
            notes=row.get("notes", ""),
            usage_die=(_usage_dice(row["usage_die"], "usage_die") or [""])[0] if row.get("usage_die") else "",
            flask=_bool(row["flask"], "flask") if row.get("flask") else False,
            effects=row.get("effects", ""),
        )

    # --- word tables and [placeholders] ---

    def load_word_tables(self) -> None:
        self.word_sources: dict[int, str] = {}
        # Custom tables at the top level come before imported ones in subfolders.
        for path in sorted((self.data_dir / "word_tables").rglob("*.csv"), key=lambda p: (len(p.parts), p)):
            table_id = path.stem
            if not TABLE_ID.fullmatch(table_id):
                self.error(self.rel(path), "word table file names may only use a-z, 0-9 and _")
                continue
            if table_id in self.catalog.word_tables:
                self.error(self.rel(path), f"duplicate word table id '{table_id}' (file names must be unique in all folders)")
                continue
            table = WordTable(id=table_id, words=[], source=self.rel(path))
            for source, row in self.read_csv(path, WORD_COLUMNS, WORD_OPTIONAL):
                try:
                    word = self.parse_word(row)
                except ValueError as exc:
                    self.error(source, str(exc))
                    continue
                table.words.append(word)
                self.word_sources[id(word)] = source
            self.catalog.word_tables[table_id] = table

    @staticmethod
    def parse_word(row: dict[str, str]) -> Word:
        weight = _int(row["weight"], "weight")
        if weight < 1:
            raise ValueError(f"'weight' must be a positive integer, got {weight}")
        references(row["text"])
        return Word(
            text=row["text"],
            weight=weight,
            value_gp=_float(row.get("value_gp", ""), "value_gp", default=0.0),
            value_multiplier=_float(row.get("value_multiplier", ""), "value_multiplier", default=1.0),
            notes=row.get("notes", ""),
            effects=row.get("effects", ""),
        )

    def placeholder_problem(self, text: str) -> str | None:
        return placeholder_problem(self.catalog, text)

    def check_placeholders(self) -> None:
        """Drop words and items whose placeholders cannot be filled; loops between word tables are errors."""
        tables = self.catalog.word_tables
        for table_id in sorted(self.word_table_loops()):
            self.error(f"word_tables/{table_id}.csv", "word table can never finish: every word refers back to itself through its placeholders")
            del tables[table_id]
        changed = True
        while changed:  # removing a table can break words in other tables
            changed = False
            for table in list(tables.values()):
                for word in list(table.words):
                    problem = self.placeholder_problem(word.text) or self.placeholder_problem(word.notes)
                    if word.effects and word.effects not in tables:
                        problem = f"unknown word table '{word.effects}' in effects"
                    if problem:
                        self.error(self.word_sources[id(word)], problem)
                        table.words.remove(word)
                if not table.words:
                    self.error(f"word_tables/{table.id}.csv", "word table has no usable words")
                    del tables[table.id]
                    changed = True
        for item in list(self.catalog.items.values()):
            if item.effects and item.effects not in self.catalog.word_tables:
                self.error(f"items/{item.id}", f"unknown word table '{item.effects}' in effects")
                del self.catalog.items[item.id]
                continue
            if not is_template(item.name):
                continue
            if problem := self.placeholder_problem(item.name):
                self.error(f"items/{item.id}", problem)
                del self.catalog.items[item.id]
            elif item.plural:
                self.warning(f"items/{item.id}", "plural is ignored for names with placeholders or dice")

    def word_table_loops(self) -> set[str]:
        """Tables that can never finish: every one of their words leads back into themselves.

        Loops with a way out ("[metal] or iron") are fine; rolls stop nesting after a few levels.
        """
        tables = self.catalog.word_tables

        def links(text: str) -> set[str]:
            try:
                return {r.table for r in references(text) if r.table in tables}
            except ValueError:  # a broken placeholder: check_placeholders reports the word
                return set()

        reach = {table_id: set() for table_id in tables}
        for table_id, table in tables.items():
            todo = [t for w in table.words for t in links(w.text) | links(w.notes)]
            while todo:
                current = todo.pop()
                if current not in reach[table_id]:
                    reach[table_id].add(current)
                    todo.extend(t for w in tables[current].words for t in links(w.text) | links(w.notes))
        return {
            table_id for table_id, table in tables.items()
            if table_id in reach[table_id]
            and all(any(table_id in reach[t] or t == table_id for t in links(w.text) | links(w.notes)) for w in table.words)
        }
