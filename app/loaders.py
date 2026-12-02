"""Load and validate the data folder into a Catalog.

Loading never raises for bad data. Every problem becomes a ValidationIssue, and
invalid records are left out, so the loot engine can trust everything that is
in the Catalog.
"""

import csv
import os
import tomllib
from pathlib import Path
from typing import Any

from app.dice import parse_amount, parse_dice
from app.models import (
    FLASK_COST,
    USAGE_DICE,
    AmmunitionTemplate,
    Catalog,
    Creature,
    CreatureGroup,
    Encounter,
    EquipmentTemplate,
    Item,
    LootTable,
    LootTableEntry,
    Quantity,
    SceneCache,
    Word,
    WordTable,
)
from app.name_templates import TABLE_ID, check_syntax, is_template, matching_items, references, variety
from app.validation import ValidationIssue, average_damage, compatibility_warnings, is_ranged

ABILITIES = ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma")
CREATURE_INTS = ("armor_class", "hit_points", "speed", *ABILITIES)
CREATURE_COLUMNS = ("id", "name", "cr", "size", "creature_type", *CREATURE_INTS, "proficiencies", "tags")
CREATURE_OPTIONAL = ("notes",)
ITEM_COLUMNS = (
    "id", "name", "category", "subtype", "rarity", "value_gp",
    "requires_attunement", "equippable", "usable_by", "tags",
)
ITEM_OPTIONAL = ("plural", "weight_lb", "notes", "usage_die", "flask", "effects")
WORD_COLUMNS = ("text", "weight")
WORD_OPTIONAL = ("value_gp", "value_multiplier", "notes")

ENTRY_TYPES = ("coins", "item", "magic_item", "random_item", "gems", "none")
EQUIPMENT_TEMPLATES_FILE = "equipment_templates.toml"

# Known TOML keys per record; anything else is a warning, not an error.
TABLE_KEYS = {"id", "name", "rolls"}
ENTRY_KEYS = {
    "id", "weight", "type", "tags", "amount", "item_id", "quantity", "rarity", "count", "value_each_gp",
    "category", "tag", "max_value_gp", "flask", "usage_die",
}
TEMPLATE_KEYS = {"weapon", "backup_weapon", "armor", "shield", "ammunition"}
AMMUNITION_KEYS = {"item_id", "quantity", "chance", "usage_die"}
ENCOUNTER_KEYS = {"id", "name", "party_level", "terrain", "summary"}
GROUP_KEYS = {
    "id", "label", "creature_id", "count", "role",
    "equipment_template", "equipment_budget_gp", "loot_table",
}
CACHE_KEYS = {"id", "label", "loot_table", "lock_dc", "notes"}

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def data_dir_from_env() -> Path:
    return Path(os.environ.get("DATA_DIR") or DEFAULT_DATA_DIR)


def describe_pool(entry: LootTableEntry) -> str:
    if entry.type == "magic_item":
        return f"magic items with rarity '{entry.rarity}'"
    filters = [f"{k} '{v}'" for k, v in (("category", entry.category), ("tag", entry.tag)) if v]
    if entry.max_value_gp is not None:
        filters.append(f"value <= {entry.max_value_gp:g} gp")
    return "items with " + " and ".join(filters)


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


def _quantity(value: Any, field: str) -> Quantity:
    if isinstance(value, bool) or not isinstance(value, int | str):
        raise ValueError(f"'{field}' must be an integer or dice string, got {value!r}")
    if isinstance(value, int):
        if value < 0:
            raise ValueError(f"'{field}' cannot be negative, got {value}")
        return value
    parse_dice(value)
    return value


def _usage_dice(value: Any, field: str, allowed=USAGE_DICE) -> list[str] | None:
    """A usage die or list of usage dice, e.g. "d8" or ["d6", "d8"]."""
    if value is None:
        return None
    dice = [value] if isinstance(value, str) else value
    if not isinstance(dice, list) or not dice or any(d not in allowed for d in dice):
        raise ValueError(f"'{field}' must be one of {', '.join(allowed)} or a list of them, got {value!r}")
    return dice


def _get(data: dict, key: str, kind: type | tuple[type, ...] = str, default: Any = ...) -> Any:
    if key not in data:
        if default is ...:
            raise ValueError(f"missing required field '{key}'")
        return default
    value = data[key]
    if isinstance(value, bool) and kind is not bool:
        raise ValueError(f"'{key}' has the wrong type: {value!r}")
    if not isinstance(value, kind):
        raise ValueError(f"'{key}' has the wrong type: {value!r}")
    if isinstance(value, str) and not value.strip() and default is ...:
        raise ValueError(f"'{key}' cannot be empty")
    return value


def _str_list(data: dict, key: str) -> list[str]:
    value = data.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError(f"'{key}' must be a list of strings")
    return value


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

    def check_keys(self, data: dict, allowed: set[str], source: str) -> None:
        unknown = sorted(set(data) - allowed)
        if unknown:
            self.warning(source, f"unknown field(s) ignored: {', '.join(unknown)}")

    def load(self) -> Catalog:
        if not self.data_dir.is_dir():
            self.error(str(self.data_dir), "data folder not found")
            return self.catalog

        self.load_csv_folder("creatures", CREATURE_COLUMNS, CREATURE_OPTIONAL, self.parse_creature, self.catalog.creatures)
        self.load_csv_folder("items", ITEM_COLUMNS, ITEM_OPTIONAL, self.parse_item, self.catalog.items)
        self.load_word_tables()
        self.check_placeholders()
        self.check_usable_by()
        self.load_equipment_templates()
        for path in sorted((self.data_dir / "loot_tables").glob("*.toml")):
            self.load_loot_table(path)
        for path in sorted((self.data_dir / "encounters").glob("*.toml")):
            self.load_encounter(path)
        self.catalog.item_weights = {i.id: variety(i, self.catalog) for i in self.catalog.items.values()}
        return self.catalog

    def read_toml(self, path: Path) -> dict | None:
        try:
            with path.open("rb") as f:
                return tomllib.load(f)
        except tomllib.TOMLDecodeError as exc:
            self.error(self.rel(path), f"malformed TOML: {exc}")
        except OSError as exc:
            self.error(self.rel(path), f"cannot read file: {exc}")
        return None

    # --- CSV catalogs ---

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
                target[record.id] = record
                sources[record.id] = source

    @staticmethod
    def parse_creature(row: dict[str, str]) -> Creature:
        if not row["id"]:
            raise ValueError("missing id")
        return Creature(
            id=row["id"],
            name=row["name"] or row["id"],
            cr=_float(row["cr"], "cr"),
            size=row["size"],
            creature_type=row["creature_type"],
            proficiencies=_split(row["proficiencies"]),
            tags=_split(row["tags"]),
            notes=row.get("notes", ""),
            **{column: _int(row[column], column) for column in CREATURE_INTS},
        )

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

    def check_usable_by(self) -> None:
        known = {"any"}
        for creature in self.catalog.creatures.values():
            known.add(creature.creature_type)
            known.update(creature.tags)
        for item in self.catalog.items.values():
            unknown = [tag for tag in item.usable_by if tag not in known]
            if unknown:
                self.warning(f"items/{item.id}", f"usable_by has tags no creature uses: {', '.join(unknown)}")

    # --- word tables and [placeholders] ---

    def load_word_tables(self) -> None:
        self.word_sources: dict[int, str] = {}
        # Hand-written tables at the top level come before imported ones in subfolders.
        for path in sorted((self.data_dir / "word_tables").rglob("*.csv"), key=lambda p: (len(p.parts), p)):
            table_id = path.stem
            if not TABLE_ID.fullmatch(table_id):
                self.error(self.rel(path), "word table file names may only use a-z, 0-9 and _")
                continue
            if table_id in self.catalog.word_tables:
                self.error(self.rel(path), f"duplicate word table id '{table_id}' (file names must be unique in all folders)")
                continue
            table = WordTable(id=table_id, words=[])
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
        )

    def placeholder_problem(self, text: str) -> str | None:
        try:
            parsed = references(text)
            check_syntax(text)
        except ValueError as exc:
            return str(exc)
        for reference in parsed:
            if reference.table and reference.table not in self.catalog.word_tables:
                return f"unknown word table '{reference.table}'"
            if reference.filters and not matching_items(self.catalog, reference):
                filters = " ".join(f"{k}={v}" for k, v in reference.filters)
                return f"no plain items (without placeholders or dice) match [{filters}]"
        return None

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
                    if problem := self.placeholder_problem(word.text) or self.placeholder_problem(word.notes):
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
            return {r.table for r in references(text) if r.table in tables}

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

    def require_item(self, item_id: str) -> None:
        if item_id not in self.catalog.items:
            raise ValueError(f"unknown item id '{item_id}'")

    # --- equipment templates ---

    def load_equipment_templates(self) -> None:
        path = self.data_dir / EQUIPMENT_TEMPLATES_FILE
        if not path.exists():
            return
        data = self.read_toml(path)
        if data is None:
            return
        templates = data.get("equipment_templates", {})
        if not isinstance(templates, dict):
            self.error(self.rel(path), "'equipment_templates' must be a table")
            return
        for template_id, body in templates.items():
            source = f"{self.rel(path)} [{template_id}]"
            try:
                self.catalog.equipment_templates[template_id] = self.parse_template(template_id, body, source)
            except ValueError as exc:
                self.error(source, str(exc))

    def parse_template(self, template_id: str, body: Any, source: str) -> EquipmentTemplate:
        if not isinstance(body, dict):
            raise ValueError("template must be a table")
        self.check_keys(body, TEMPLATE_KEYS, source)

        def weapon_list(key: str) -> list[str]:
            value = body.get(key, [])
            items = [value] if isinstance(value, str) else value
            if not isinstance(items, list) or not all(isinstance(w, str) and w for w in items):
                raise ValueError(f"'{key}' must be an item id or a list of item ids")
            return items

        template = EquipmentTemplate(
            id=template_id,
            weapon=weapon_list("weapon"),
            backup_weapon=weapon_list("backup_weapon"),
            armor=_get(body, "armor", default=None),
            shield=_get(body, "shield", default=None),
        )

        if "ammunition" in body:
            ammo = _get(body, "ammunition", dict)
            self.check_keys(ammo, AMMUNITION_KEYS, f"{source} ammunition")
            chance = _get(ammo, "chance", (int, float), default=1.0)
            if not 0 <= chance <= 1:
                raise ValueError(f"ammunition 'chance' must be between 0 and 1, got {chance}")
            template.ammunition = AmmunitionTemplate(
                item_id=_get(ammo, "item_id"),
                quantity=_quantity(ammo.get("quantity", 1), "quantity"),
                chance=float(chance),
                usage_die=_usage_dice(ammo.get("usage_die"), "usage_die"),
            )

        for item_id in template.item_ids():
            self.require_item(item_id)
        self.check_weapon_pair(template, source)
        return template

    def check_weapon_pair(self, template: EquipmentTemplate, source: str) -> None:
        """Armed templates carry a preferred weapon and a weaker backup of the other kind (melee/ranged)."""
        if not template.weapon and not template.backup_weapon:
            return
        if not template.weapon or not template.backup_weapon:
            raise ValueError("needs both 'weapon' (preferred) and 'backup_weapon' (the other kind)")
        primary = [self.catalog.items[i] for i in template.weapon]
        backup = [self.catalog.items[i] for i in template.backup_weapon]
        kinds = {is_ranged(i) for i in primary}
        if len(kinds) > 1:
            raise ValueError("'weapon' mixes melee and ranged weapons; use one kind")
        ranged = kinds.pop()
        wrong = [i.id for i in backup if is_ranged(i) == ranged]
        if wrong:
            other = "melee" if ranged else "ranged"
            raise ValueError(f"'backup_weapon' must be {other} to complement the {'ranged' if ranged else 'melee'} weapon: {', '.join(wrong)}")
        weakest = min(average_damage(i) for i in primary)
        strongest = max(backup, key=average_damage)
        if average_damage(strongest) >= weakest:
            self.warning(source, f"backup weapon {strongest.name} is not weaker than the preferred weapon "
                                 f"({average_damage(strongest):g} vs {weakest:g} average damage)")

    # --- loot tables ---

    def load_loot_table(self, path: Path) -> None:
        data = self.read_toml(path)
        if data is None:
            return
        source = self.rel(path)
        try:
            header = _get(data, "table", dict)
            self.check_keys(header, TABLE_KEYS, f"{source} [table]")
            table = LootTable(
                id=_get(header, "id"),
                name=_get(header, "name"),
                rolls=_quantity(header.get("rolls", 1), "rolls"),
                entries=[],
            )
            raw_entries = _get(data, "entries", list)
        except ValueError as exc:
            self.error(source, str(exc))
            return

        if table.id in self.catalog.loot_tables:
            self.error(source, f"duplicate loot table id '{table.id}'")
            return

        for index, raw in enumerate(raw_entries, start=1):
            entry_source = f"{source} [entries #{index}]"
            try:
                entry = self.parse_entry(raw, entry_source)
            except ValueError as exc:
                self.error(entry_source, str(exc))
                continue
            if any(e.id == entry.id for e in table.entries):
                self.error(entry_source, f"duplicate entry id '{entry.id}'")
                continue
            if entry.type in ("magic_item", "random_item") and not self.catalog.item_pool(entry):
                self.warning(entry_source, f"no items match {describe_pool(entry)}; entry will roll nothing")
            table.entries.append(entry)

        if not table.entries:
            self.error(source, "loot table has no valid entries")
            return
        self.catalog.loot_tables[table.id] = table

    def parse_entry(self, raw: Any, source: str) -> LootTableEntry:
        if not isinstance(raw, dict):
            raise ValueError("entry must be a table")
        self.check_keys(raw, ENTRY_KEYS, source)
        weight = _get(raw, "weight", int)
        if weight <= 0:
            raise ValueError(f"'weight' must be positive, got {weight}")
        entry_type = _get(raw, "type")
        if entry_type not in ENTRY_TYPES:
            raise ValueError(f"unknown entry type '{entry_type}'; use one of {', '.join(ENTRY_TYPES)}")
        entry = LootTableEntry(id=_get(raw, "id"), weight=weight, type=entry_type, tags=_str_list(raw, "tags"))
        entry.flask = _get(raw, "flask", bool, default=False)
        entry.usage_die = _usage_dice(raw.get("usage_die"), "usage_die", FLASK_COST if entry.flask else USAGE_DICE)
        if (entry.flask or entry.usage_die) and entry_type not in ("item", "random_item"):
            raise ValueError("'flask' and 'usage_die' only apply to item and random_item entries")

        match entry_type:
            case "coins":
                entry.amount = _get(raw, "amount")
                parse_amount(entry.amount)
            case "item":
                entry.item_id = _get(raw, "item_id")
                entry.quantity = _quantity(raw.get("quantity", 1), "quantity")
                self.require_item(entry.item_id)
                if entry.flask and not self.catalog.items[entry.item_id].flask:
                    raise ValueError(f"item '{entry.item_id}' cannot come in a flask")
            case "magic_item":
                entry.rarity = _get(raw, "rarity")
            case "random_item":
                entry.category = _get(raw, "category", default=None)
                entry.tag = _get(raw, "tag", default=None)
                if entry.category is None and entry.tag is None:
                    raise ValueError("random_item needs 'category' and/or 'tag'")
                max_value = _get(raw, "max_value_gp", (int, float), default=None)
                if max_value is not None and max_value <= 0:
                    raise ValueError("'max_value_gp' must be positive")
                entry.max_value_gp = None if max_value is None else float(max_value)
                entry.quantity = _quantity(raw.get("quantity", 1), "quantity")
            case "gems":
                entry.count = _quantity(_get(raw, "count", (int, str)), "count")
                entry.value_each_gp = float(_get(raw, "value_each_gp", (int, float)))
                if entry.value_each_gp <= 0:
                    raise ValueError("'value_each_gp' must be positive")
        return entry

    # --- encounters ---

    def load_encounter(self, path: Path) -> None:
        data = self.read_toml(path)
        if data is None:
            return
        source = self.rel(path)
        problems: list[str] = []

        try:
            header = _get(data, "encounter", dict)
            self.check_keys(header, ENCOUNTER_KEYS, f"{source} [encounter]")
            encounter = Encounter(
                id=_get(header, "id"),
                name=_get(header, "name"),
                party_level=_get(header, "party_level", int),
                terrain=_get(header, "terrain", default=""),
                summary=_get(header, "summary", default=""),
                creature_groups=[],
                scene_caches=[],
            )
            raw_groups = _get(data, "creature_groups", list, default=[])
            raw_caches = _get(data, "scene_caches", list, default=[])
        except ValueError as exc:
            self.error(source, str(exc))
            return

        for index, raw in enumerate(raw_groups, start=1):
            try:
                encounter.creature_groups.append(self.parse_group(raw, f"{source} [creature_groups #{index}]"))
            except ValueError as exc:
                problems.append(f"[creature_groups #{index}] {exc}")
        for index, raw in enumerate(raw_caches, start=1):
            try:
                encounter.scene_caches.append(self.parse_cache(raw, f"{source} [scene_caches #{index}]"))
            except ValueError as exc:
                problems.append(f"[scene_caches #{index}] {exc}")

        owner_ids = [g.id for g in encounter.creature_groups] + [c.id for c in encounter.scene_caches]
        for owner_id in sorted({o for o in owner_ids if owner_ids.count(o) > 1}):
            problems.append(f"duplicate creature group or scene cache id '{owner_id}'")

        if encounter.id in self.catalog.encounters:
            problems.append(f"duplicate encounter id '{encounter.id}'")

        if problems:
            for problem in problems:
                self.error(source, problem)
            return
        if not owner_ids:
            self.warning(source, "encounter has no creature groups or scene caches")
        self.check_compatibility(encounter, source)
        self.catalog.encounters[encounter.id] = encounter

    def check_compatibility(self, encounter: Encounter, source: str) -> None:
        for group in encounter.creature_groups:
            if not group.equipment_template:
                continue
            creature = self.catalog.creatures[group.creature_id]
            template = self.catalog.equipment_templates[group.equipment_template]
            for item_id in dict.fromkeys(template.item_ids()):
                for message in compatibility_warnings(creature, self.catalog.items[item_id]):
                    self.warning(f"{source} [{group.id}]", message)

    @staticmethod
    def check_owner_id(owner_id: str) -> None:
        if "#" in owner_id:
            raise ValueError(f"id '{owner_id}' cannot contain '#'")

    def require_loot_table(self, table_id: str) -> None:
        if table_id not in self.catalog.loot_tables:
            raise ValueError(f"unknown loot table '{table_id}'")

    def parse_group(self, raw: Any, source: str) -> CreatureGroup:
        if not isinstance(raw, dict):
            raise ValueError("creature group must be a table")
        self.check_keys(raw, GROUP_KEYS, source)
        group = CreatureGroup(
            id=_get(raw, "id"),
            label=_get(raw, "label", default=""),
            creature_id=_get(raw, "creature_id"),
            count=_quantity(raw.get("count", 1), "count"),
            loot_table=_get(raw, "loot_table", default=None),
            role=_get(raw, "role", default=""),
            equipment_template=_get(raw, "equipment_template", default=None),
        )
        self.check_owner_id(group.id)
        if parse_dice(str(group.count)).minimum < 1:
            raise ValueError(f"'count' must always be at least 1, but {group.count!r} can be lower")

        creature = self.catalog.creatures.get(group.creature_id)
        if creature is None:
            raise ValueError(f"unknown creature id '{group.creature_id}'")
        group.label = group.label or creature.name

        if group.equipment_template and group.equipment_template not in self.catalog.equipment_templates:
            raise ValueError(f"unknown equipment template '{group.equipment_template}'")
        if group.loot_table:
            self.require_loot_table(group.loot_table)

        budget = raw.get("equipment_budget_gp")
        if budget is not None:
            group.equipment_budget_gp = str(_quantity(budget, "equipment_budget_gp"))
        return group

    def parse_cache(self, raw: Any, source: str) -> SceneCache:
        if not isinstance(raw, dict):
            raise ValueError("scene cache must be a table")
        self.check_keys(raw, CACHE_KEYS, source)
        cache = SceneCache(
            id=_get(raw, "id"),
            label=_get(raw, "label"),
            loot_table=_get(raw, "loot_table"),
            lock_dc=_get(raw, "lock_dc", int, default=None),
            notes=_get(raw, "notes", default=""),
        )
        self.check_owner_id(cache.id)
        self.require_loot_table(cache.loot_table)
        return cache
