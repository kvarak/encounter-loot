"""Item names with [placeholders], filled in at roll time.

`[weapon_prefix] [id=longsword] [weapon_suffix]` rolls the word tables `weapon_prefix` and
`weapon_suffix` and inserts the longsword item. A placeholder is either a word table id or item
filters (`id=`, `category=`, `tag=`, space-separated, all must match). Every part adds its value
and notes to the item; word multipliers apply last.
"""

import random
import re
from dataclasses import dataclass, field

from app.dice import weighted_choice
from app.models import Catalog, Item

PLACEHOLDER = re.compile(r"\[([^\[\]]*)\]")
FILTER_KEYS = ("id", "category", "tag")
TABLE_ID = re.compile(r"[a-z0-9_]+")


@dataclass(frozen=True)
class Reference:
    table: str | None = None  # word table id
    filters: tuple[tuple[str, str], ...] = ()  # item filters, e.g. (("category", "weapon"),)


def has_placeholders(text: str) -> bool:
    return bool(PLACEHOLDER.search(text))


def references(text: str) -> list[Reference]:
    return [parse_reference(match) for match in PLACEHOLDER.findall(text)]


def parse_reference(text: str) -> Reference:
    text = text.strip()
    if "=" not in text:
        if not TABLE_ID.fullmatch(text):
            raise ValueError(f"placeholder [{text}] must be a word table id or item filters such as [category=weapon]")
        return Reference(table=text)
    filters = []
    for part in text.split():
        key, _, value = part.partition("=")
        if key not in FILTER_KEYS or not value:
            raise ValueError(f"placeholder [{text}]: '{part}' must be one of {', '.join(k + '=...' for k in FILTER_KEYS)}")
        filters.append((key, value))
    return Reference(filters=tuple(filters))


def matching_items(catalog: Catalog, reference: Reference) -> list[Item]:
    """Items an item-filter placeholder can insert. Only plain names, so items never nest."""
    def matches(item: Item) -> bool:
        return all(
            item.id == value if key == "id" else item.category == value if key == "category" else value in item.tags
            for key, value in reference.filters
        )
    return sorted((i for i in catalog.items.values() if not has_placeholders(i.name) and matches(i)), key=lambda i: i.id)


@dataclass
class FilledName:
    name: str
    value_gp: float
    notes: str


@dataclass
class _Parts:
    added_gp: float = 0.0
    multiplier: float = 1.0
    notes: list[str] = field(default_factory=list)


def fill(item: Item, catalog: Catalog, rng: random.Random) -> FilledName:
    """The item's name, value and notes with all placeholders rolled. Plain items are returned as they are."""
    if not has_placeholders(item.name):
        return FilledName(item.name, item.value_gp, item.notes)
    parts = _Parts(notes=[item.notes] if item.notes else [])
    name = _tidy(_fill_text(item.name, catalog, rng, parts))
    value = (item.value_gp + parts.added_gp) * parts.multiplier
    return FilledName(name, value, " ".join(_sentence(n) for n in parts.notes))


def _fill_text(text: str, catalog: Catalog, rng: random.Random, parts: _Parts) -> str:
    def replace(match: re.Match) -> str:
        reference = parse_reference(match.group(1))
        if reference.table:
            word = weighted_choice(catalog.word_tables[reference.table].words, rng)
            text = _fill_text(word.text, catalog, rng, parts)
            parts.added_gp += word.value_gp
            parts.multiplier *= word.value_multiplier
            if word.notes:
                parts.notes.append(word.notes)
            return text
        item = rng.choice(matching_items(catalog, reference))
        parts.added_gp += item.value_gp
        if item.notes:
            parts.notes.append(item.notes)
        return item.name[:1].lower() + item.name[1:]
    return PLACEHOLDER.sub(replace, text)


def _tidy(name: str) -> str:
    """Collapse the gaps left by empty words and capitalize the first letter."""
    name = re.sub(r"\s+([,.;:])", r"\1", re.sub(r"\s+", " ", name)).strip()
    return name[:1].upper() + name[1:]


def _sentence(note: str) -> str:
    note = note.strip()
    return note if note.endswith((".", "!", "?")) else note + "."
