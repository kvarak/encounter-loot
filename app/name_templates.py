"""Item names with [placeholders], filled in at roll time.

`[weapon_prefix] [id=longsword] [weapon_suffix]` rolls the word tables `weapon_prefix` and
`weapon_suffix` and inserts the longsword item. A placeholder is either a word table id or item
filters (`id=`, `category=`, `tag=`, space-separated, all must match). Every part adds its value
and notes to the item; word multipliers apply last.

Inline choices pick one option: `{brass;tin;}` gives brass, tin or nothing, and options can nest
(`{[metal];bone}`). A number range `{2-20}` rolls a number. Text that says `worth 50 gp` adds that
value. A result of several sentences keeps the first as the name; the rest goes to the notes.

Dice in the item's own name are rolled too: `Barley (1d4 lb)` becomes `Barley (3 lb)`, and `value_gp`
counts per unit, so the value is multiplied by the roll (at least 1). Dice that come from word tables
are left as written, since they are usually rules text ("deals 1d6 fire damage").
"""

import random
import re
from contextvars import ContextVar
from dataclasses import dataclass, field

from app.dice import parse_dice, roll_dice, weighted_choice
from app.models import Catalog, Item

PLACEHOLDER = re.compile(r"\[([^\[\]]*)\]")
FILTER_KEYS = ("id", "category", "tag")
TABLE_ID = re.compile(r"[a-z0-9_]+")
NAME_DICE = re.compile(r"\b\d+d\d+(?:\s*[+-]\s*\d+)?\b")
RANGE = re.compile(r"\s*(\d+)\s*-\s*(\d+)\s*")
MAX_RANGE = 1_000_000
WORTH = re.compile(r"\bworth\s+(?:about\s+)?(\d[\d,]*)\s*(gp|sp|cp|gold|silver|copper)\b", re.IGNORECASE)
COIN_GP = {"gp": 1, "gold": 1, "sp": 0.1, "silver": 0.1, "cp": 0.01, "copper": 0.01}
MAX_DEPTH = 8  # word tables may refer back to themselves ("[metal] and [metal]"); deeper parts are left empty
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])")


@dataclass(frozen=True)
class Reference:
    table: str | None = None  # word table id
    filters: tuple[tuple[str, str], ...] = ()  # item filters, e.g. (("category", "weapon"),)


def is_template(text: str) -> bool:
    """A name that changes per roll: placeholders, inline choices or dice."""
    return any(c in text for c in "{}[]") or bool(NAME_DICE.search(text))


def check_syntax(text: str) -> None:
    """Raise ValueError for unbalanced braces, bad number ranges or dice that cannot be rolled."""
    depth = 0
    for char in text:
        depth += {"{": 1, "}": -1}.get(char, 0)
        if depth < 0:
            raise ValueError("'}' without a matching '{'")
    if depth:
        raise ValueError("'{' without a matching '}'")
    if re.search(r"\[[^\]]*\[|\][^\[]*\]", f"]{text}[") or text.count("[") != text.count("]"):
        raise ValueError("'[' and ']' must come in pairs and cannot nest")
    for inner in re.findall(r"\{([^{}]*)\}", text):
        if (match := RANGE.fullmatch(inner)) and not int(match.group(1)) <= int(match.group(2)) <= MAX_RANGE:
            raise ValueError(f"number range {{{inner}}} must be low-high, at most {MAX_RANGE}")
    for expression in NAME_DICE.findall(text):
        parse_dice(expression)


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
    """Items an item-filter placeholder can insert. Only plain names, so items never nest and dice are never rolled twice."""
    def matches(item: Item) -> bool:
        return all(
            item.id == value if key == "id" else item.category == value if key == "category" else value in item.tags
            for key, value in reference.filters
        )
    return sorted((i for i in catalog.items.values() if not is_template(i.name) and matches(i)), key=lambda i: i.id)


@dataclass
class FilledName:
    name: str
    value_gp: float
    notes: str
    spells: list[str] = field(default_factory=list)  # spells rolled from the spells_level_N tables
    effects: str = ""  # effects table brought by a rolled word, if any


@dataclass
class _Parts:
    added_gp: float = 0.0
    multiplier: float = 1.0
    notes: list[str] = field(default_factory=list)
    spells: list[str] = field(default_factory=list)
    effects: str = ""


SPELL_TABLE_PREFIX = "spells_level_"  # the Spells sheet: the words are spell names, linked to the dnd site


_VARIANT: ContextVar[str] = ContextVar("table_variant", default="")


def fill(item: Item, catalog: Catalog, rng: random.Random, variant: str = "") -> FilledName:
    """The item's name, value and notes with all placeholders and dice rolled. Plain items are returned as they are.
    With a `variant` ("flask"), a table <id>_<variant> is used instead of <id> where there is one."""
    if not is_template(item.name):
        return FilledName(item.name, item.value_gp, item.notes)
    token = _VARIANT.set(variant)
    try:
        return _fill(item, catalog, rng)
    finally:
        _VARIANT.reset(token)


def _fill(item: Item, catalog: Catalog, rng: random.Random) -> FilledName:
    parts = _Parts()

    def roll(match: re.Match) -> str:
        amount = max(1, roll_dice(match.group(0), rng))
        parts.multiplier *= amount
        return str(amount)

    text = _fill_text(NAME_DICE.sub(roll, item.name), catalog, rng, parts)
    for amount, coin in WORTH.findall(text):
        parts.added_gp += int(amount.replace(",", "")) * COIN_GP[coin.lower()]
    name, rest = _split_sentences(_tidy(_to_front(text)))
    notes = [*rest, *([item.notes] if item.notes else []), *parts.notes]
    value = (item.value_gp + parts.added_gp) * parts.multiplier
    if len(notes) == 1 and notes[0] == item.notes:
        return FilledName(name, value, item.notes, parts.spells, parts.effects)  # the item's notes stay as written
    return FilledName(name, value, "\n".join(s for n in notes if (s := _sentence(n))), parts.spells,  # a line each
                      parts.effects)


EFFECT_RANGE = re.compile(r"^(\d{1,3})(?:\s*-\s*(\d{1,3}))?\s*[:.]?\s+")


def effect_rows(effects: list[str]) -> tuple[int, list[tuple[str, str]]]:
    """The die and (label, text) rows of an effects table.

    Entries that start with the range due next ("01-04: Laughter", "91-100. A wild surge") keep that
    range as their label; the others are numbered in order. "00" means 100.
    """
    rows, next_number = [], 1
    for effect in effects:
        match = EFFECT_RANGE.match(effect)
        low = int(match.group(1)) or 100 if match else None
        if match and low == next_number:
            high = int(match.group(2) or match.group(1)) or 100
            label = match.group(1) if not match.group(2) else f"{match.group(1)}-{match.group(2)}"
            rows.append((label, effect[match.end():]))
            next_number = high + 1
        else:
            rows.append((str(next_number), effect))
            next_number += 1
    return next_number - 1, rows


def effect_list(table_id: str, catalog: Catalog, rng: random.Random) -> list[str]:
    """Every word of an effects table, in order, filled in; a word's notes stand in for an empty text."""
    effects = []
    for word in catalog.word_tables[table_id].words:
        text = word.text or word.notes
        effects.append(_sentence(_fill_text(text, catalog, rng, _Parts())) if is_template(text) else text)
    return effects


def _fill_text(text: str, catalog: Catalog, rng: random.Random, parts: _Parts, depth: int = 0) -> str:
    """Expand inline {choices}, {x-y} ranges and [placeholders], innermost choices first."""
    out, i = [], 0
    while i < len(text):
        if text[i] == "{":
            end = _closing_brace(text, i)
            inner = text[i + 1:end]
            if match := RANGE.fullmatch(inner):
                out.append(str(rng.randint(int(match.group(1)), int(match.group(2)))))
            else:
                out.append(_fill_text(rng.choice(_split_options(inner)), catalog, rng, parts, depth))
            i = end + 1
        elif text[i] == "[":
            end = text.index("]", i)
            out.append(_placeholder(text[i + 1:end], catalog, rng, parts, depth + 1))
            i = end + 1
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def _closing_brace(text: str, start: int) -> int:
    depth = 0
    for i in range(start, len(text)):
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        if depth == 0:
            return i
    raise ValueError("unbalanced braces")  # the loader rejects these, so this never happens at roll time


def _split_options(inner: str) -> list[str]:
    """Split on ';' outside nested braces and brackets."""
    options, depth, current = [], 0, []
    for char in inner:
        if char in "{[":
            depth += 1
        elif char in "}]":
            depth -= 1
        if char == ";" and depth == 0:
            options.append("".join(current))
            current = []
        else:
            current.append(char)
    return [*options, "".join(current)]


def _placeholder(content: str, catalog: Catalog, rng: random.Random, parts: _Parts, depth: int) -> str:
    reference = parse_reference(content)
    if reference.table:
        if depth > MAX_DEPTH:
            return ""
        table_id = reference.table
        if (variant := _VARIANT.get()) and f"{table_id}_{variant}" in catalog.word_tables:
            table_id = f"{table_id}_{variant}"
        word = weighted_choice(catalog.word_tables[table_id].words, rng)
        # A word's own note comes first (a power's description), then the notes of the words in its text (the
        # weapon's appearance). Each is a section of its own; a note keeps the notes of the words inside it
        # ("Quirk: [quirk]." and the quirk's description) in its section.
        in_text = _Parts()
        text = _fill_text(word.text, catalog, rng, in_text, depth)
        if reference.table.startswith(SPELL_TABLE_PREFIX):
            parts.spells.append(text)
        parts.spells.extend(in_text.spells)
        parts.effects = word.effects or in_text.effects or parts.effects
        parts.added_gp += word.value_gp + in_text.added_gp
        parts.multiplier *= word.value_multiplier * in_text.multiplier
        if word.notes and is_template(word.notes):
            inner = _Parts()
            note = _fill_text(word.notes, catalog, rng, inner, depth)
            parts.added_gp += inner.added_gp
            parts.multiplier *= inner.multiplier
            parts.spells.extend(inner.spells)
            parts.notes.append(" ".join(s for n in [note, *inner.notes] if (s := _sentence(n))))
        elif word.notes:
            parts.notes.append(word.notes)
        parts.notes.extend(in_text.notes)
        return text
    item = rng.choice(matching_items(catalog, reference))
    parts.added_gp += item.value_gp
    if item.notes:
        parts.notes.append(item.notes)
    return item.name[:1].lower() + item.name[1:]


FRONT = re.compile(r"\^([^^]*)\^")


def _to_front(name: str) -> str:
    """Text between carets goes first in the name: "Hat of Vermin ^Druid's^" -> "Druid's Hat of Vermin"."""
    fronts = [f.strip() for f in FRONT.findall(name)]
    return " ".join([*fronts, FRONT.sub("", name)]) if fronts else name


def _tidy(name: str) -> str:
    """Collapse the gaps left by empty words, drop a leading article and capitalize the first letter."""
    name = re.sub(r"\s+([,.;:!?])", r"\1", re.sub(r"\s+", " ", name)).strip()
    name = re.sub(r"^(?:a|an)\s+(?=\S)", "", name, flags=re.IGNORECASE)
    return name[:1].upper() + name[1:]


def _split_sentences(text: str) -> tuple[str, list[str]]:
    """The first sentence (without its full stop) as the name; the other sentences as notes."""
    first, *rest = SENTENCE_END.split(text, maxsplit=1)
    rest = [_tidy(r) for r in rest if r.strip()]
    return first.rstrip(".").strip() or text, rest


def _sentence(note: str) -> str:
    """A tidy note ending in a full stop, or "" if nothing is left; each of its lines on its own."""
    return "\n".join(s for line in note.split("\n") if (s := _line(line)))


def _line(note: str) -> str:
    note = re.sub(r"\s+([,.;:!?])", r"\1", re.sub(r"\s+", " ", note)).strip()
    note = re.sub(r"(?<!\.)\.\.(?!\.)", ".", note)  # "rest. ." from an empty choice, but keep "..."
    note = note.lstrip(".,;: ")  # ". Quirk: ..." after an empty choice
    if not re.search(r"\w", note):
        return ""
    return note if note.endswith((".", "!", "?")) else note + "."


# Tables of base items: "Chaos [varlyn_weapon]" is one magic item in many forms, so like item filters they add no variety.
BASE_TABLE_PREFIX = "varlyn_"


def variety(item: Item, catalog: Catalog) -> int:
    """How many distinct names an item can roll, at most the variety cap of data/weights.toml; 1 for a plain item.

    Random picks weight items by this, so a fixed "Pipe of smoke monsters" is not as likely as a
    template that rolls hundreds of different weapons.
    """
    if not is_template(item.name):
        return 1
    return max(1, min(catalog.weights.variety_cap, _variety(item.name, catalog, frozenset())))


MAX_POSSIBILITIES = 10**15


def possibilities(item: Item, catalog: Catalog) -> int:
    """How many different names an item can roll, base items included ("Chaos [varlyn_weapon]" is one per weapon);
    at most MAX_POSSIBILITIES."""
    if not is_template(item.name):
        return 1
    return max(1, _variety(item.name, catalog, frozenset(), MAX_POSSIBILITIES, bases=True, memo={}))


def _variety(text: str, catalog: Catalog, seen: frozenset[str], limit: int = 10_000, bases: bool = False,
             memo: dict[str, int] | None = None) -> int:
    """Distinct results of a text: choices and tables add up, parts next to each other multiply. Base items count
    only with `bases`; `memo` remembers tables already counted."""
    total, i = 1, 0
    while i < len(text) and total < limit:
        if text[i] == "{":
            end = _closing_brace(text, i)
            inner = text[i + 1:end]
            if not RANGE.fullmatch(inner):  # a number range does not make a different item
                total *= max(1, sum(_variety(option, catalog, seen, limit, bases, memo)
                                    for option in set(_split_options(inner))))
            i = end + 1
        elif text[i] == "[":
            end = text.index("]", i)
            total *= _reference_variety(text[i + 1:end], catalog, seen, limit, bases, memo)
            i = end + 1
        else:
            i += 1
    return min(total, limit)


def _reference_variety(content: str, catalog: Catalog, seen: frozenset[str], limit: int = 10_000,
                       bases: bool = False, memo: dict[str, int] | None = None) -> int:
    reference = parse_reference(content)
    if reference.filters:
        return max(1, len(matching_items(catalog, reference))) if bases else 1
    if not bases and reference.table.startswith(BASE_TABLE_PREFIX):
        return 1
    if reference.table in seen or reference.table not in catalog.word_tables:
        return 1
    if memo is not None and reference.table in memo:
        return memo[reference.table]
    texts = {word.text for word in catalog.word_tables[reference.table].words}
    count = min(limit, max(1, sum(_variety(text, catalog, seen | {reference.table}, limit, bases, memo)
                                  for text in texts)))
    if memo is not None:
        memo[reference.table] = count
    return count
