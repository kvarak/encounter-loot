"""Import the loot generator sheets: `make import-loot` (or `python tools/import_loot.py [--cache DIR]`), or at
run time (see app/runtime_import.py).

Public Google Sheets by Robertrigo (https://github.com/Robertrigo) hold random tables: pocket loot, a nonmagical
loot generator, magic items, item quirks, things of wonder and extra equipment, plus the shared word lists
([_w_Color] and friends, in the Wild sheet) and spells by level ({spell,N}, in the Spells sheet). Their tables become word tables in
data/word_tables/imported/ and a few items per sheet become the entry points that loot tables and
quick items can pick (the import_*.csv files in the kind folders of data/items/, such as
weapons/import_magic_finds.csv). Run it again to refresh; do not hand-edit the output.

A sheet tab holds side-by-side blocks of rows `from - to size [weight] text [description] [att]` under
a header row with the table's name. Texts use `[tableName]` references, `{a;b;c}` choices, `{x-y}`
ranges and a few `{keyword}`s, which map almost one to one onto the app's name templates.
"""

import argparse
import codecs
import csv
import html
import io
import re
import shutil
import sys
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from app.importers.equipment import clean, natural_name, parse_price, parse_weight, short, slug
from app.name_templates import check_syntax

DATA = Path(__file__).resolve().parents[2] / "data"
WORD_HEADER = ["text", "weight", "value_gp", "value_multiplier", "notes"]
ITEM_HEADER = ["id", "name", "plural", "category", "subtype", "rarity", "value_gp", "weight_lb",
               "requires_attunement", "equippable", "usable_by", "tags", "notes", "effects"]

SHEET_TITLES = {  # as named in Google Drive
    "pockets": "In the pockets of...", "loot": "Loot - nonmagical", "magic": "Magic Items", "quirk": "Quirk",
    "wonder": "Things of Wonder", "equipment": "Equipment", "wild": "Wild", "spells": "Spells",
}
SHEETS = {
    "pockets": "1ohcDnC-1JzWsgt2tRwmVoUrNbSBPoMAF_BH3dQsRg-A",
    "loot": "1GDy6wfVFWugqEJo9HBDtgkGlceQTU3JgSVWYOv3J6Jg",
    "magic": "1FlsEkv36UJjQg0vtre7Ner1afoIuJe_mXHksOtLWGGI",
    "quirk": "1RQTuH98PCK3bA1Yb3TLH794bDLjp1hx5n6GOp6EzJ3E",
    "wonder": "1OMfauj5LzIg9qt4L-hRN9Fb4bSkZe3PJ_v5MU8TeSLg",
    "equipment": "1tMo_M3iqelQ6D77bDMStlcUI-tEU5RLgw09g1ldwAl0",
    "wild": "1xELm7JdcJkZCXlK9voILs4YzlZMhke91X8cJoQfw6O0",  # the shared word lists ([_w_Color] and friends)
    "spells": "1Lsmu72Ssq48d7Df2zqYDFUoHsdsOb7K1L_u1FshKJWc",  # {spell,N}
}

NUM = re.compile(r"^\d+$")
REF = re.compile(r"\[([^\[\]]+)\]")
ROMAN = {"i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5"}
SOURCE_LENGTH = 15  # columns with shorter texts on average are sources ("Here", "DMG") or labels, not descriptions

# {keyword}s the sheets use for repeated choices.
# Keywords, as Robert's generator (parse() in its Apps Script) fills them in.
KEYWORDS = {
    "plus": "[keyword_plus] ",  # the space after it: word tables cannot keep spaces at the ends of a word
    "frequency": "This power can be used {once;twice;three times} between each {short;long} rest.",
    "frequance": "This power can be used {once;twice;three times} between each {short;long} rest.",
    "damagetype": "{bludgeoning;piercing;slashing;acid;cold;fire;force;lightning;necrotic;poison;psychic;radiant;thunder}",
    "deity": "[deity]",  # his getDeity() is not shared; the Varlyn gods (data/word_tables/deity.csv) stand in
    "stat": "{Strength;Dexterity;Constitution;Intelligence;Wisdom;Charisma}",
    "xx": "",
}
PLUS_WORDS = [["+3", 1], ["+2", 10], ["+1", 100], ["", 389]]  # 1, 10 and 100 in 500
SPELL = re.compile(r"\{spell,(\d)\}", re.I)  # {spell,1}: a random spell of that level from the Spells sheet

# Wild sheet tabs taken whole: word lists the shared lists below refer to ([verbBecomes], [Bodypart] and so on).
WILD_TABS = {"Adjective", "Verb", "Creature", "Substantiv"}
# The shared word lists ([_w_Color] and friends) in the Wild sheet: reference key -> table header there.
WILD_LISTS = {
    "color": "Color", "smell": "Smell", "sound": "Sound", "curse": "Curse", "randomword": "randomWord",
    "creature": "Creature", "specificcreature": "SpecificCreature", "animallarge": "Animal - large",
    "animalsmall": "Animal - small", "creatureoooze": "Ooze",  # sheet typo
    **{f"creature{kind}": kind.capitalize() for kind in (
        "aberration", "celestial", "construct", "dragon", "elemental", "fey", "fiend", "giant", "humanoid",
        "monstrosity", "ooze", "plant", "undead")},
}
# References that name a table differently from its header: reference key -> (sheet, tab slug, header).
ALIASES = {
    "bonuspower": ("quirk", "power", ""),
    "corruption": ("quirk", "curse", "Corruption"),
    "bootdesc": ("loot", "clothing", "Boots desc"),
    "foodherbs": ("loot", "food_fluid", "Herb & spice"),
    "foodmeat": ("loot", "food_fluid", "Meat type"),
    "idolsize": ("loot", "jewelery", "Size"),
    "jewelery": ("loot", "loot", "Jewelery and other valuables"),
    "jewelerydesc": ("loot", "jewelery", "Jewelery description"),
    "jeweleryhighvaluegem": ("loot", "jewelery", "Gems high value"),
    "miscitemsany": ("loot", "misc", "Items - any material"),
    "miscitemsspecific": ("loot", "misc", "Items - specific material"),
    "misckits": ("loot", "misc", "Kits & Packs"),
    "miscpersonalwood": ("loot", "misc", "Personal items - wood"),
    "miscvehiclesland": ("loot", "misc", "Vehicle - Land"),
    "miscvehicleswater": ("loot", "misc", "Vehicle - Water"),
    "textsubject": ("loot", "text", "Book subject"),
    "textwriting": ("loot", "text", "Writing implements"),
    "wanddecorated": ("loot", "magicitems", "Wand - Description"),
    "spellbook": ("magic", "wondrous", "Spellbook magic"),
}
NOT_TABLES = {"xx", "typespecifictable"}  # not tables in the shared sheets (type-specific quirks: see TYPE_QUIRKS)
OWN_TABLES = {"deity", "keyword_plus"}  # word tables the keywords map to (deity is an app table)
CATEGORY_VALUES = {"armor": 10, "clothing": 1, "container": 1, "jewelery": 10, "text": 2, "weapon": 5, "other": 1}
# Items go to data/items/<kind>/, so a quick-items pill covers one kind of item from every source.
FOUND_KINDS = {  # loot type -> (folder, category)
    "armor": ("armor", "armor"), "weapon": ("weapons", "weapon"), "clothing": ("clothing", "clothing"),
    "jewelery": ("jewelry_and_art", "treasure"), "text": ("books_and_letters", "gear"),
    "container": ("gear", "gear"), "other": ("trinkets_and_junk", "curiosity"),
}
MAGIC_TABS = {  # magic sheet tab -> folder
    "armor": "armor", "weapon": "weapons", "clothing": "clothing", "jewelery": "jewelry_and_art",
    "rod_staff_wand": "wondrous", "wondrous": "wondrous", "single_use": "potions_and_consumables",
}
CATEGORY_FOLDERS = {"gear": "gear", "clothing": "clothing", "tool": "tools"}
# Files this importer writes in the kind folders (import_; the dnd site import writes dnd_, custom files are created_).
OUTPUT_FILES = ("import_pocket_finds.csv", "import_found.csv", "import_magic_finds.csv", "import_things_of_wonder.csv",
                "import_more_equipment.csv")


EQUIPMENT_TABS = {
    "Adventuring gear": ("gear", ""), "Books, Paper & Writing": ("gear", "book"), "Clothing": ("clothing", ""),
    "Containers, furniture & trade goods": ("gear", "container"), "Tools": ("tool", ""),
    "Religion & Arcana": ("gear", "holy"),
}
# The magic sheet's Extra table names quirk tables; these notes chain them the way the sheet means:
# a sacrifice comes with how often, a corruption with what sets it off and what it does.
ROLL_TWICE = "roll twice"
EXTRA_NOTES = {
    "quirk": "Quirk: [Quirk].",
    "intermittentuse": "Limited use: [Intermittent Use]",
    "requiressacrifice": "Requires [Sacrifice] [Intervall].",
    "bonuspower": "Bonus power: [Bonus power]",
    "corruption": "Corruption, [Corruption] [Corruption effects]",
    "curse": "Curse: [Curse]",
    "rolltwice": ROLL_TWICE,
}
# Robert's generator (quirk() in its Apps Script) differs from the sheet's Extra table here: corruption 3 and curse 2
# in 100, and weapons, wands and staffs have 2 in 100 of being intelligent (taken from None).
EXTRA_ODDS = {"corruption": 3, "curse": 2}
INTELLIGENT_TABS = {"weapon", "rod_staff_wand"}
INTELLIGENT_ODDS = 2
# An intelligent item also gets one more extra (his quirk(itemType, 60)); its tables are on the quirk sheet's Subtables.
INTELLIGENT = ("Intelligent item: INT {4-20}, WIS {4-20}, CHA {4-20}. [Communication] Hearing and normal vision out "
               "to {30;60;90;120} feet. [Characteristics] [Purpose]")
TYPE_QUIRKS = {  # magic sheet tab -> its "type specific" quirk tables in the quirk sheet
    "armor": "{[Armor Extra];[Armor Extra];[Shield Extra]}",
    "weapon": "{[Weapon Quirk All];[Weapon Quirk All];[Metal weapon quirks];[Ranged weapon quirks]}",
    "rod_staff_wand": "{[StaffQuirk];[WandQuirk]}",
}


def wonder_folder(name: str) -> str:
    words = set(re.findall(r"[a-z]+", name.lower()))
    for folder, hints in (("weapons", {"weapon", "bow"}), ("armor", {"armor", "shield"}), ("clothing", {"coat"}),
                          ("jewelry_and_art", {"ring"})):
        if words & hints:
            return folder
    return "wondrous"


def key(text: str) -> str:
    return "".join(ROMAN.get(w.lower(), w.lower()) for w in re.findall(r"[A-Za-z0-9]+", text))


def base_name(name: str) -> str:
    """'Barley (1d4 lb)' and 'Barley' are the same item for duplicate checks."""
    return key(re.sub(r"\([^)]*\)", "", name))


def tab_slug(tab: str) -> str:
    """'Food&Fluid' and its cached name 'Food_Fluid' both give 'food_fluid'."""
    return "_".join(re.findall(r"[a-z0-9]+", tab.lower()))


def snake(text: str) -> str:
    """'containerSoftDesc' -> 'container_soft_desc', 'Herb & spice' -> 'herb_spice'."""
    return "_".join(re.findall(r"[a-z0-9]+", re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", text).lower()))


@dataclass
class Entry:
    weight: int
    text: str
    desc: str = ""
    att: bool = False
    row: int = 0


@dataclass
class Block:
    sheet: str
    tab: str
    header: str
    entries: list[Entry]
    first_row: int = 0
    last_row: int = 0
    id: str = ""


@dataclass
class Report:
    unresolved: dict[str, set[str]] = field(default_factory=dict)
    fixed: list[str] = field(default_factory=list)

    def missing(self, ref: str, where: str) -> None:
        self.unresolved.setdefault(ref, set()).add(where)


# --- fetching ---


def fetch(url: str) -> str:
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.read().decode("utf-8")


def fetch_tabs(sheet_id: str) -> list[tuple[str, list[list[str]]]]:
    page = fetch(f"https://docs.google.com/spreadsheets/d/{sheet_id}/htmlview")
    tabs = re.findall(r'items\.push\(\{name: "((?:[^"\\]|\\.)*)", pageUrl: "[^"]*", gid: "(\d+)"', page)
    result = []
    for name, gid in tabs:
        text = fetch(f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}")
        result.append((codecs.decode(name, "unicode_escape"), list(csv.reader(io.StringIO(text)))))
    return result


def cached_tabs(cache: Path, sheet: str) -> list[tuple[str, list[list[str]]]]:
    """Tabs saved as <sheet>--<tab>.csv (tab names with spaces and symbols replaced by _)."""
    return [(path.stem.split("--", 1)[1], list(csv.reader(path.open(encoding="utf-8"))))
            for path in sorted(cache.glob(f"{sheet}--*.csv"))]


# --- block parsing ---


def find_blocks(sheet: str, tab: str, raw: list[list[str]]) -> list[Block]:
    width = max((len(r) for r in raw), default=0) + 8
    rows = [[c.strip() for c in r] + [""] * (width - len(r)) for r in raw]

    def is_entry(r: int, t: int) -> bool:
        row = rows[r]
        sized = NUM.match(row[t + 1]) or (row[t + 1] == "" and NUM.match(row[t + 2]))
        if not (NUM.match(row[t]) and sized) or row[t - 1] not in ("-", ""):
            return False
        if row[t - 1] == "" and t >= 2 and NUM.match(row[t - 2]):
            return False
        return bool(row[t + 2] or row[t + 3])

    blocks = []
    for t in range(1, width - 8):
        r = 0
        while r < len(rows):
            if not is_entry(r, t):
                r += 1
                continue
            start = r
            while r < len(rows) and is_entry(r, t):
                r += 1
            blocks.append(_block(sheet, tab, rows, t, start, r))
    return blocks


def _block(sheet: str, tab: str, rows: list[list[str]], t: int, start: int, end: int) -> Block:
    run = rows[start:end]
    first = t + 3 if sum(bool(NUM.match(row[t + 2])) for row in run) > len(run) / 2 else t + 2
    columns = []
    for c in range(first, first + 5):
        values = [row[c] for row in run]
        if any(v == "-" for v in values) and any(NUM.match(v) for v in values) or (
                c > first and all(NUM.match(v) or not v for v in values) and any(values)):
            break  # the next block's range columns
        columns.append(c)
    header_row = next((h for h in range(start - 1, -1, -1)
                       if any(rows[h][c] and not NUM.match(rows[h][c]) for c in range(t + 2, first + 5))), None)
    labels = {c: rows[header_row][c] for c in columns} if header_row is not None else {}
    att = next((c for c in columns if labels.get(c, "").lower().startswith("att")), None)
    if att is None:
        att = next((c for c in columns[1:] if any(row[c] == "Yes" for row in run)
                    and all(row[c] in ("Yes", "-", "") for row in run)), None)
    rest = [c for c in columns if c != att]
    name = rest[0] if rest else first
    desc = _description_column(run, rest[1:])
    header = ""
    for h in range(start - 1, -1, -1):  # the nearest short label above the entries
        cells = [rows[h][c] for c in [name, *range(t + 2, first + 5)]]
        label = next((c for c in cells if re.search(r"[A-Za-z]", c) and len(c) < 60
                      and not c.lower().startswith("att")), "")
        if label:
            header = label
            break
    entries = []
    for offset, row in enumerate(run):
        low = int(row[t - 2]) if row[t - 1] == "-" else int(row[t])
        if row[name]:
            entries.append(Entry(int(row[t]) - low + 1, row[name], row[desc] if desc else "",
                                 att is not None and row[att] == "Yes", start + offset))
    return Block(sheet, tab, header, entries, start, end - 1)


def _description_column(run: list[list[str]], columns: list[int]) -> int | None:
    """The column with the longest texts, if most rows fill it; short columns ("Here", "DMG", "Table A") are sources."""
    filled = [c for c in columns if sum(bool(row[c]) for row in run) >= len(run) / 2]
    if not filled:
        return None
    best = max(filled, key=lambda c: sum(len(row[c]) for row in run))
    return best if sum(len(row[best]) for row in run) / len(run) > SOURCE_LENGTH else None


def wonder_blocks(tab: str, raw: list[list[str]]) -> list[tuple[str, str, list[str]]]:
    """Things of Wonder: a column per item with its name, a description and numbered effects."""
    width = max(len(r) for r in raw)
    rows = [r + [""] * (width - len(r)) for r in raw]
    found = []
    for c in range(1, width):
        name = rows[0][c].strip()
        if not name or name.startswith("-") or name.lower().startswith("d") and NUM.match(name[1:]):
            continue  # dice labels and second columns of the same deck ("-- Discarding")
        card = c - 1 if tab == "Decks" else None
        effects = []
        for row in rows[1:]:
            text = row[c].strip()
            if not text or (card is None and NUM.match(text)):
                continue
            label = row[card].strip() if card is not None else ""
            effects.append(f"{label}: {text}" if label and not NUM.match(label) else text)
        desc = effects.pop(0) if tab != "Decks" and effects and not NUM.match(rows[1][c - 1].strip() or "x") else ""
        if len(effects) >= 2:
            found.append((name.split("\n")[0].split(" -- ")[0].strip(" -"), desc, effects))
    return found


# --- ids and references ---


class Resolver:
    def __init__(self, blocks: list[Block], report: Report):
        self.blocks, self.report = blocks, report
        self.by_key: dict[str, list[Block]] = {}
        used: set[str] = set()
        for block in blocks:
            base = snake(block.header) or "table"
            candidates = [f"{block.sheet}_{base}", f"{block.sheet}_{tab_slug(block.tab)}_{base}"]
            block.id = next((c for c in candidates if c not in used), None) or self._numbered(candidates[-1], used)
            block.id = re.sub(r"[^a-z0-9_]", "", block.id)[:60]
            used.add(block.id)
            tab_key, short_tab = key(block.tab), key(re.split(r"[^A-Za-z]", block.tab)[0])
            for k in {key(block.header), tab_key + key(block.header), short_tab + key(block.header)}:
                if k:
                    self.by_key.setdefault(k, []).append(block)

    @staticmethod
    def _numbered(base: str, used: set[str]) -> str:
        n = 2
        while f"{base}_{n}" in used:
            n += 1
        return f"{base}_{n}"

    def wild(self, name: str) -> Block | None:
        """The Wild sheet word list a [_w_...] reference names."""
        header = WILD_LISTS.get(key(name.removeprefix("_w_")), "")
        return next((b for b in self.blocks if b.sheet == "wild" and key(b.header) == key(header)), None)

    def find(self, name: str, sheet: str, tab: str) -> Block | None:
        k = key(re.sub(r"^_[a-z]_(tables)?", "", name))
        if k in ALIASES:
            alias_sheet, alias_tab, alias_header = ALIASES[k]
            return next((b for b in self.blocks if b.sheet == alias_sheet and tab_slug(b.tab) == alias_tab
                         and key(b.header) == key(alias_header)), None)
        for variant in (k, k.rstrip("s"), k + "s", k.removesuffix("es")):
            matches = self.by_key.get(variant, [])
            if matches:
                # Same tab first, then same sheet; of two tables with one name, the larger is the list.
                return min(matches, key=lambda b: (b.tab != tab, b.sheet != sheet, -len(b.entries)))
        return None


# --- text conversion ---


def convert(text: str, block: Block, resolver: Resolver, report: Report) -> str:
    text = clean(html.unescape(re.sub(r"<[^>]+>", "", text.replace("\n", " "))))
    text = re.sub(r"[\[{]([A-Za-z]+)\}", r"{\1}", text)  # sheet typo "[frequency}"
    text = re.sub(r"\{([A-Za-z]+)\}", lambda m: KEYWORDS.get(m.group(1).lower(), m.group(0)), text)
    text = SPELL.sub(r"[spells_level_\1]", text)

    def ref(match: re.Match) -> str:
        name = match.group(1)
        if "=" in name or name in OWN_TABLES or name.startswith("spells_level_"):
            return match.group(0)
        if key(name) in NOT_TABLES:
            return ""
        if name.startswith("_w_") and (target := resolver.wild(name)):
            return f"[{target.id}]"  # a shared word list in the Wild sheet, not a table with the same name
        if target := resolver.find(name, block.sheet, block.tab):
            return f"[{target.id}]"
        report.missing(name, f"{block.sheet}/{block.tab}")
        readable = re.sub(r"^_[a-z]_", "", name).lower() if name.startswith("_") else name
        return f"({readable})"  # a GM note such as [Party Number] or a shared list we lack, kept readable

    text = REF.sub(ref, text)
    try:
        check_syntax(text)
    except ValueError as exc:
        text = repair_braces(text)
        report.fixed.append(f"{block.sheet}/{block.tab}/{block.header}: {exc}; repaired to: {text[:90]}")
    return text


def repair_braces(text: str) -> str:
    """Fix unbalanced braces without touching [references].

    A '(' that opens a choice list ("contains ([a];[b]}") becomes '{'; braces still unmatched are dropped.
    """
    chars, open_braces = list(text), []
    for i, char in enumerate(chars):
        if char == "{":
            open_braces.append(i)
        elif char == "}":
            if open_braces:
                open_braces.pop()
                continue
            start = next((j for j in range(i - 1, -1, -1) if chars[j] == "(" and ";" in "".join(chars[j:i])), None)
            if start is not None and ")" not in "".join(chars[start:i]):
                chars[start] = "{"
            else:
                chars[i] = ""
    for i in open_braces:
        chars[i] = ""
    open_bracket = None
    for i, char in enumerate(chars):  # last resort: unpaired square brackets
        if char == "[":
            if open_bracket is not None:
                chars[open_bracket] = ""
            open_bracket = i
        elif char == "]":
            if open_bracket is None:
                chars[i] = ""
            open_bracket = None
    if open_bracket is not None:
        chars[open_bracket] = ""
    return "".join(chars)


def words_for(block: Block, resolver: Resolver, report: Report, headers: dict[str, Block]) -> list[list]:
    rows = []
    for entry in block.entries:
        target = headers.get((block.sheet, block.tab, key(entry.text)))
        if target is not None and target is not block and target.header != entry.text:
            # A Type entry naming another table in the same tab ("Ring") means "roll on that table".
            words = f"[{target.id}]"
        else:
            words = convert(entry.text, block, resolver, report)
            if target is not None and target is not block:
                # A table headed by this very entry adds details to it.
                words = f"{words} [{target.id}]"
        notes = convert(entry.desc, block, resolver, report) if entry.desc else ""
        if entry.att:
            notes = f"Requires attunement. {notes}".strip()
        rows.append([words, max(1, entry.weight), "", "", notes])
    return rows


# --- items per sheet ---


def item(item_id: str, name: str, category: str, rarity: str, value: float, notes: str, tags: str = "",
         subtype: str = "imported", attunement: bool = False, effects: str = "") -> list:
    return [item_id, name, "", category, subtype, rarity, value, 0, str(attunement).lower(), "false", "any", tags,
            notes, effects]


Tabs = dict[str, list[tuple[str, list[list[str]]]]]
WordTables = dict[str, list[list]]
Items = dict[str, list[list]]  # path under data/items -> item rows


@dataclass
class Sheets:
    """Everything parsed from the table sheets, shared by the per-sheet item builders."""

    tabs: Tabs
    blocks: list[Block]
    resolver: Resolver
    report: Report
    word_tables: WordTables = field(default_factory=dict)
    items: Items = field(default_factory=dict)

    def find(self, sheet: str, tab: str, header: str) -> Block | None:
        return next((b for b in self.blocks if b.sheet == sheet and key(b.tab) == key(tab)
                     and key(b.header) == key(header)), None)

    def add(self, path: str, row: list) -> None:
        self.items.setdefault(path, []).append(row)

    def convert(self, text: str, sheet: str, tab: str) -> str:
        return convert(text, Block(sheet, tab, "", []), self.resolver, self.report)


def build(tabs: Tabs, existing_names: set[str]) -> tuple[WordTables, Items, Report]:
    report = Report()
    blocks = [b for sheet in ("pockets", "loot", "magic", "quirk") for tab, raw in tabs.get(sheet, [])
              for b in find_blocks(sheet, tab, raw) if b.entries]
    wild_headers = {key(h) for h in WILD_LISTS.values()}
    blocks += [b for tab, raw in tabs.get("wild", []) for b in find_blocks("wild", tab, raw)
               if b.entries and (tab in WILD_TABS or key(b.header) in wild_headers)]
    sheets = Sheets(tabs, blocks, Resolver(blocks, report), report)
    sheets.word_tables = {b.id: words_for(b, sheets.resolver, report, _headers(blocks)) for b in blocks}
    sheets.word_tables["keyword_plus"] = [[text, weight, "", "", ""] for text, weight in PLUS_WORDS]
    sheets.word_tables.update(spell_tables(tabs.get("spells", [])))
    _pocket_items(sheets)
    _found_items(sheets)
    _magic_items(sheets)
    _wonder_items(sheets)
    _equipment_items(sheets, existing_names)
    return sheets.word_tables, sheets.items, report


def spell_tables(tabs: list[tuple[str, list[list[str]]]]) -> WordTables:
    """spells_level_0 ... spells_level_9 from the Spells tab of the Spells sheet (columns Name and Level)."""
    rows = next((raw for tab, raw in tabs if tab == "Spells"), [])
    if not rows:
        return {}
    name, level = rows[0].index("Name"), rows[0].index("Level")
    tables: WordTables = {}
    for row in rows[1:]:
        if len(row) > max(name, level) and row[name].strip() and row[level].strip().isdigit():
            tables.setdefault(f"spells_level_{row[level].strip()}", []).append([clean(row[name]), 1, "", "", ""])
    return tables


def _headers(blocks: list[Block]) -> dict[tuple[str, str, str], Block]:
    """Tables by (sheet, tab, header key). Two tables with one name in a tab: the larger one is the list."""
    headers: dict[tuple[str, str, str], Block] = {}
    for b in sorted(blocks, key=lambda b: len(b.entries)):
        if b.header:
            headers[(b.sheet, b.tab, key(b.header))] = b
    for b in blocks:  # "Ring" names "Ring (1d1000)", "Staff" names "Staffs"
        for k in (key(re.sub(r"\(.*\)", "", b.header)), key(b.header).rstrip("s")):
            headers.setdefault((b.sheet, b.tab, k), b)
    return headers


def _pocket_items(sheets: Sheets) -> None:
    """One item per kind of person whose pockets are searched."""
    for header, item_id, value in (("Poor / Common People", "pocket_find_poor", 0.1),
                                   ("Rich / Important people", "pocket_find_rich", 1),
                                   ("Savage", "pocket_find_savage", 0.1)):
        if block := sheets.find("pockets", "Loot", header):
            sheets.add("trinkets_and_junk/import_pocket_finds.csv", item(
                item_id, f"[{block.id}]", "pocket_find", "standard", value,
                f"Found in the pockets of {header.split(' / ')[0].lower()} people.", "trinket"))


def _found_items(sheets: Sheets) -> None:
    """Nonmagical loot: one item per loot type, in the folder of its kind."""
    type_block = sheets.find("loot", "Loot", "Type")
    for entry in type_block.entries if type_block else []:
        kind = key(entry.text)
        target = sheets.resolver.find(entry.text.strip("[]"), "loot", "Loot")
        if target and kind in FOUND_KINDS:
            folder, category = FOUND_KINDS[kind]
            sheets.add(f"{folder}/import_found.csv", item(
                f"found_{kind}", f"[{target.id}]", category, "standard", CATEGORY_VALUES.get(kind, 1),
                "Found loot: odd, specific and usually worth little.", "found"))


def _magic_items(sheets: Sheets) -> None:
    """Per magic tab: any of its lists of named items, plus a chance of an extra quirk, power or curse."""
    for tab, _ in sheets.tabs.get("magic", []):
        slug = tab_slug(tab)
        if slug == "items":
            continue
        # Lists of named magic items: most entries have a real description.
        leaves = [b for b in sheets.blocks if b.sheet == "magic" and b.tab == tab and key(b.header) != "type"
                  and sum(len(e.desc) > 25 for e in b.entries) >= len(b.entries) / 2]
        if not leaves:
            continue
        any_id = f"magic_{slug}_any"
        sheets.word_tables[any_id] = [[f"[{b.id}]", len(b.entries), "", "", ""] for b in leaves]
        consumable = slug == "single_use"
        extra = "" if consumable else _extra_table(sheets, slug)
        sheets.add(f"{MAGIC_TABS.get(slug, 'wondrous')}/import_magic_finds.csv", item(
            f"magic_find_{slug}", f"[{any_id}]" + (f"[{extra}]" if extra else ""),
            "magic_consumable" if consumable else "magic_item", "uncommon", 100 if consumable else 400, "", "", slug))


def _extra_table(sheets: Sheets, slug: str) -> str:
    """The magic sheet's Extra table for one kind of item, as notes-only words; returns its id."""
    extra = sheets.find("magic", "Items", "Extra")
    if extra is None:
        return ""
    type_quirks = TYPE_QUIRKS.get(slug, "")
    rows = []
    for entry in extra.entries:
        note = EXTRA_NOTES.get(key(entry.text), "")
        if key(entry.text) == "typespecifictable":
            note = f"Quirk: {type_quirks}." if type_quirks else ""
        weight = EXTRA_ODDS.get(key(entry.text), max(1, entry.weight))
        if key(entry.text) == "none" and slug in INTELLIGENT_TABS:
            weight -= INTELLIGENT_ODDS
        rows.append(["", weight, "", "", sheets.convert(note, "quirk", "Start") if note else ""])
    table_id = f"magic_extra_{slug}"
    once = [r for r in rows if r[4] != ROLL_TWICE]
    sheets.word_tables[f"{table_id}_once"] = once
    if slug in INTELLIGENT_TABS:
        sheets.word_tables[f"{table_id}_power"] = [r for r in once if r[4]]  # an extra, never None
        rows.append(["", INTELLIGENT_ODDS, "", "",
                     f"[{table_id}_power] " + sheets.convert(INTELLIGENT, "quirk", "Subtables")])
    twice = f"[{table_id}_once] [{table_id}_once]"
    sheets.word_tables[table_id] = [r if r[4] != ROLL_TWICE else ["", r[1], "", "", twice] for r in rows]
    return table_id


def _wonder_items(sheets: Sheets) -> None:
    """Things of wonder: the item, its description and its whole effects table."""
    wonder_names = []
    for tab, raw in sheets.tabs.get("wonder", []):
        for name, desc, effects in wonder_blocks(tab, raw):
            table_id = f"wonder_{snake(name)}"[:60]
            sheets.word_tables[table_id] = [[sheets.convert(e, "wonder", tab), 1, "", "", ""] for e in effects]
            notes = _plain(short(sheets.convert(desc, "wonder", tab))) if desc else ""
            sheets.add(f"{wonder_folder(name)}/import_things_of_wonder.csv", item(
                table_id, clean(name), "magic_item", "rare", 2000, notes, "wonder", "wondrous", effects=table_id))
            wonder_names.append(set(re.findall(r"[a-z]+", name.lower())) - {"of", "set", "the"})
    # The magic sheet repeats some of them with only "See Table of Wonder for effects"; keep the full ones.
    for table_id, rows in sheets.word_tables.items():
        if table_id.startswith("magic_"):
            sheets.word_tables[table_id] = [r for r in rows if not ("Wonder" in r[4] and any(
                names <= set(re.findall(r"[a-z]+", r[0].lower())) for names in wonder_names))]


def _equipment_items(sheets: Sheets, existing_names: set[str]) -> None:
    """Extra equipment: rows with a name and a price that the other item files do not have yet."""
    for tab, raw in sheets.tabs.get("equipment", []):
        category, tag = EQUIPMENT_TABS.get(_tab_name(tab), (None, ""))
        if category is None:
            continue
        for row in raw:
            row = [c.strip() for c in row] + [""] * 5
            name, price_text, weight, desc = row[1], row[2], row[3], row[4]
            price, note = parse_price(price_text) if price_text else (None, "")
            natural = natural_name(clean(name)) if name else ""
            if not natural or price is None or base_name(natural) in existing_names:
                continue
            existing_names.add(base_name(natural))
            sheets.add(f"{CATEGORY_FOLDERS[category]}/import_more_equipment.csv", [
                f"extra_{slug(natural)}"[:60], natural, "", category, slug(_tab_name(tab)), "standard", price,
                parse_weight(weight), "false", "false", "any", tag, short(clean(desc)) if desc else note, ""])


def _plain(text: str) -> str:
    """Item notes are shown as written, so they must not hold choices: keep the first option of each."""
    while re.search(r"\{[^{}]*\}", text):
        text = re.sub(r"\{([^{};]*)(?:;[^{}]*)?\}", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def _tab_name(tab: str) -> str:
    """Cached tab names use _ for spaces and symbols; match them to the real names."""
    return next((name for name in EQUIPMENT_TABS if key(name) == key(tab)), tab)


def write(word_tables: WordTables, items: Items, data: Path = DATA, log: Callable[[str], None] = print) -> None:
    words_out, items_out = data / "word_tables" / "imported", data / "items"
    shutil.rmtree(words_out, ignore_errors=True)
    words_out.mkdir(parents=True)
    for table_id, rows in sorted(word_tables.items()):
        if rows:
            _write_csv(words_out / f"{table_id}.csv", WORD_HEADER, rows)
    for old in [p for name in (*OUTPUT_FILES, "found_loot.csv") for p in items_out.rglob(name)]:
        old.unlink()  # earlier output, possibly in another folder
    for file, rows in sorted(items.items()):
        (items_out / file).parent.mkdir(parents=True, exist_ok=True)
        _write_csv(items_out / file, ITEM_HEADER, rows)
        log(f"{file}: {len(rows)} items")
    log(f"{sum(1 for r in word_tables.values() if r)} word tables in word_tables/imported")


def _write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def existing_item_names(data: Path = DATA) -> set[str]:
    names = set()
    for path in (data / "items").rglob("*.csv"):
        if path.name in OUTPUT_FILES:
            continue
        names.update(base_name(row["name"]) for row in csv.DictReader(path.open(encoding="utf-8")))
    return names


def run(data: Path = DATA, cache: Path | None = None, log: Callable[[str], None] = print) -> Report:
    """Import all loot generator sheets into data (from Google, or from saved CSVs in cache)."""
    tabs = {sheet: cached_tabs(cache, sheet) if cache else fetch_tabs(sheet_id) for sheet, sheet_id in SHEETS.items()}
    word_tables, items, report = build(tabs, existing_item_names(data))
    write(word_tables, items, data, log)
    if report.unresolved:
        log(f"{len(report.unresolved)} references not found (left as plain words):")
        for ref, where in sorted(report.unresolved.items()):
            log(f"  [{ref}] in {', '.join(sorted(where))}")
    if report.fixed:
        log(f"{len(report.fixed)} texts with broken syntax were repaired:")
        for line in report.fixed:
            log(f"  {line}")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--cache", type=Path, help="read <sheet>--<tab>.csv files from this folder instead of Google")
    run(cache=parser.parse_args().cache)
    return 0


if __name__ == "__main__":
    sys.exit(main())
