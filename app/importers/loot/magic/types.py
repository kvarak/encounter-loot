"""Magic items built like Robert's per-type functions (weapon(), armor() and so on in his Apps Script).

His generator rolls a subtype by the tab's type table, a base item of that subtype (a mace, chain mail) and a power
from the subtype's power lists, replaces the type word in the power's name with the base item ("Weapon of Venom" ->
"Mace of Venom") and shows what the base item looks like. A TypeSpec describes this for one magic tab.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from app.importers.loot.common import Block, key
from app.importers.loot.context import Sheets
from app.importers.loot.text import words_for


@dataclass
class Base:
    """A base item: its name, weight and notes (in template syntax)."""

    name: str
    weight: int
    notes: str = ""


@dataclass
class Group:
    """A subtype: its power lists and base items, or a choice of further subtypes (his "Other")."""

    powers: list[str] = field(default_factory=list)  # power list headers on the tab
    # Base items: fixed, the header of a list of them on the tab, ("loot", table) for a nonmagical loot table, or a
    # function of the sheets and the tab.
    bases: list[Base] | str | tuple[str, str] | Callable[[Sheets, str], list[Base]] = ""
    looks: Callable[[Sheets, str], str] | None = None  # base item name -> its appearance (template syntax)
    extra: str = ""  # his extra text for this subtype, a line of its own
    power_looks: Callable[[str], str] | None = None  # power name -> its look, when it depends on the power
    token: str = ""  # the word replaced by the base item in this subtype only (the spec's token otherwise)
    in_flask: Callable[[str], bool] | None = None  # base items that fit in a flask (the looks of a potion in one)
    parts: dict[str, tuple[int, "Group"]] = field(default_factory=dict)


@dataclass
class TypeSpec:
    slug: str  # table ids: magic_<slug>_<group>, magic_<slug>_list_<group>
    type_table: str  # header of the type table on the tab
    token: str  # the word in power names replaced by the base item
    groups: dict[str, tuple[str, Group]]  # key of a type table entry -> (group name, group)
    specific: dict[str, str] = field(default_factory=dict)  # key of a type table entry -> list of finished items


def type_tables(sheets: Sheets, tab: str, spec: TypeSpec) -> list[list]:
    """Words for the tab's magic_<slug>_any table, one per entry of its type table; empty if the tab has none."""
    types = _block(sheets, tab, spec.type_table, powers=False)
    if types is None:
        return []
    words = []
    for entry in types.entries:
        entry_key = key(entry.text)
        if entry_key in spec.specific:
            if specific := _block(sheets, tab, spec.specific[entry_key], powers=True):
                words.append([f"[{specific.id}]", entry.weight, "", "", ""])
        elif entry_key in spec.groups:
            name, group = spec.groups[entry_key]
            if table_id := _group_table(sheets, tab, spec, name, group):
                words.append([f"[{table_id}]", entry.weight, "", "", ""])
    return words


def _group_table(sheets: Sheets, tab: str, spec: TypeSpec, name: str, group: Group) -> str:
    """Build one subtype's word tables; returns the id of its table, or "" when its lists are missing."""
    table_id = f"magic_{spec.slug}_{name}"
    if group.parts:
        parts = [[f"[{part_id}]", weight, "", "", ""] for part, (weight, sub) in group.parts.items()
                 if (part_id := _group_table(sheets, tab, spec, f"{name}_{part}", sub))]
        sheets.word_tables[table_id] = parts
        return table_id if parts else ""
    bases = _bases(sheets, tab, group)
    if bases is None:
        return ""
    list_id = f"magic_{spec.slug}_list_{name}"
    extra = sheets.convert(group.extra, "loot", "Tables") if group.extra else ""
    def with_extra(look: str) -> str:
        return "\n".join(filter(None, [extra, look]))

    sheets.word_tables[list_id] = [[b.name, b.weight, "", "", with_extra(b.notes)] for b in bases]
    # Powers named without the type word ("Animated Shield") still show the base item's look: an empty word that
    # only brings its notes.
    sheets.word_tables[f"{list_id}_looks"] = ([["", b.weight, "", "", with_extra(b.notes)] for b in bases if b.notes]
                                              or [["", 1, "", "", extra]])
    if group.in_flask and (liquid := [b for b in bases if b.notes and group.in_flask(b.name)]):
        # The roller uses <table>_flask instead of <table> when a potion comes in a flask.
        sheets.word_tables[f"{list_id}_looks_flask"] = [["", b.weight, "", "", with_extra(b.notes)] for b in liquid]
    powers = []
    for header in group.powers:
        if (block := _block(sheets, tab, header, powers=True)) is None:
            continue
        for words, weight, value, mult, notes, *effects in words_for(block, sheets.resolver, sheets.report, {}):
            for words, weight in _bonus_power(sheets, words, weight):
                if (token := group.token or spec.token) and re.search(rf"\b{token}\b", words):
                    words = re.sub(rf"\b{token}\b", f"[{list_id}]", words)
                elif group.power_looks:
                    look = "\n".join(sheets.convert(line, "loot", "Tables")
                                     for line in group.power_looks(words).split("\n"))
                    words = f"{words}[{_looks_table(sheets, list_id, with_extra(look))}]"
                else:
                    words = f"{words}[{list_id}_looks]"
                powers.append([words, weight, value, mult, notes, *effects])
    sheets.word_tables[table_id] = powers
    return table_id


def _bonus_power(sheets: Sheets, words: str, weight: int) -> list[tuple[str, int]]:
    """A bonus power in the name ("Staff *"), like his getBonusPower(): "of ..." powers go after the name ("Staff of
    Sight"), the others before it ("Glowing Staff")."""
    if not words.rstrip().endswith("*"):
        return [(words, weight)]
    name = words.rstrip(" *")
    after = _quirk_split(sheets)
    if after is None:
        return [(f"[quirk_table] {name}", weight)]
    weight_after = max(1, round(weight * after))
    return [(f"[quirk_table_before] {name}", max(1, weight - weight_after)), (f"{name} [quirk_table_after]", weight_after)]


def _quirk_split(sheets: Sheets) -> float | None:
    """Split quirk_table into quirk_table_before and quirk_table_after (once); the share of "of ..." powers."""
    tables = sheets.word_tables
    if "quirk_table" not in tables:
        return None
    if "quirk_table_after" not in tables:
        for side in ("before", "after"):
            tables[f"quirk_table_{side}"] = []
        for row in tables["quirk_table"]:
            sub = row[0][1:-1]
            rows = tables.get(sub, [])
            total = sum(r[1] for r in rows) or 1
            for side in ("before", "after"):
                kept = [r for r in rows if r[0].lower().startswith("of ") == (side == "after")]
                if kept:
                    tables[f"{sub}_{side}"] = kept
                    share = round(row[1] * 100 * sum(r[1] for r in kept) / total)
                    tables[f"quirk_table_{side}"].append([f"[{sub}_{side}]", share, "", "", ""])
    before, after = (sum(r[1] for r in tables[f"quirk_table_{side}"]) for side in ("before", "after"))
    return after / ((before + after) or 1)


def appearance(text: str) -> str:
    return f"Appearance: {text[:1].upper()}{text[1:]}" if text else ""


def same(text: str) -> Callable[[str], str]:
    """The same look for every name."""
    return lambda name: appearance(text)


def table_bases(header: str, looks: Callable[[str], str], described: bool = True,
                having: str = "") -> Callable[[Sheets, str], list[Base]]:
    """Base items from a variant table on the tab ("name: description" or name and description), each with its look.
    "{a;b}" names are separate base items; `having` picks the table with that entry when headers repeat."""
    def bases(sheets: Sheets, tab: str) -> list[Base]:
        table = next((b for b in sheets.blocks if b.sheet == "magic" and b.tab == tab and key(b.header) == key(header)
                      and (not having or any(e.text == having for e in b.entries))
                      and (described or not any(e.desc for e in b.entries))), None)
        out = []
        for entry in table.entries if table else []:
            name, _, desc = entry.text.partition(":")
            desc = (desc or entry.desc).strip() if described else ""
            options = name.strip()[1:-1].split(";") if re.fullmatch(r"\{[^{}]*\}", name.strip()) else [name]
            for option in (o.strip() for o in options):
                notes = [sheets.convert(n, "loot", "Tables") for n in (desc, looks(option)) if n]
                name = sheets.convert(option, "loot", "Tables")  # some variants are templates ("[_w_Color] hat")
                out.append(Base(name[:1].upper() + name[1:], round(entry.weight * 12 / len(options)),
                                "\n".join(notes)))
        return out
    return bases


def _looks_table(sheets: Sheets, list_id: str, note: str) -> str:
    """An empty word that only brings a look, shared by the powers with the same look."""
    looks = [k for k in sheets.word_tables if k.startswith(f"{list_id}_looks_")]
    for table_id in looks:
        if sheets.word_tables[table_id][0][4] == note:
            return table_id
    table_id = f"{list_id}_looks_{len(looks) + 1}"
    sheets.word_tables[table_id] = [["", 1, "", "", note]]
    return table_id


def _bases(sheets: Sheets, tab: str, group: Group) -> list[Base] | None:
    def looks(name: str) -> str:
        return group.looks(sheets, name) if group.looks else ""

    if not group.bases and group.power_looks:  # every power brings its own look
        return []
    if callable(group.bases):
        return group.bases(sheets, tab) or None
    if isinstance(group.bases, list):  # fixed base items: their own notes (sheet text) or the group's looks
        return [Base(b.name, b.weight, sheets.convert(b.notes, "loot", "Tables") if b.notes else looks(b.name))
                for b in group.bases]
    if isinstance(group.bases, tuple):  # base items from a nonmagical loot table, such as [cloth]
        sheet, table = group.bases
        listed = sheets.resolver.find(table, sheet, "Tables")
    else:
        listed = _block(sheets, tab, group.bases, powers=False)
    if listed is None:
        return None
    if not isinstance(group.bases, tuple):
        return [Base(e.text, e.weight, looks(e.text)) for e in listed.entries]
    bases = []
    for entry in listed.entries:
        # "{bandana;veil;scarf}" is three base items, so the name and its appearance name the same thing (weights
        # times 12, so the options can share an entry's weight).
        options = entry.text[1:-1].split(";") if re.fullmatch(r"\{[^{}\[\]]*\}", entry.text) else [entry.text]
        for option in options:
            bases.append(Base(sheets.convert(option, listed.sheet, listed.tab), round(entry.weight * 12 / len(options)),
                              looks(option)))
    return bases


def _block(sheets: Sheets, tab: str, header: str, powers: bool) -> Block | None:
    """A table on the tab: a power list (with descriptions) or a plain list (without)."""
    return next((b for b in sheets.blocks if b.sheet == "magic" and b.tab == tab and key(b.header) == key(header)
                 and any(e.desc for e in b.entries) == powers), None)
