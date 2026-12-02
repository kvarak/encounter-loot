"""Import the loot generator sheets: `make import-loot` (or `python tools/import_loot.py [--cache DIR]`).

Six public Google Sheets hold random tables: pocket loot, a nonmagical loot generator, magic items,
item quirks, things of wonder and extra equipment. Their tables become word tables in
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
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.name_templates import check_syntax  # noqa: E402
from tools.import_equipment import clean, natural_name, parse_price, parse_weight, short, slug  # noqa: E402

DATA = Path(__file__).resolve().parent.parent / "data"
WORDS_OUT = DATA / "word_tables" / "imported"
ITEMS_OUT = DATA / "items"
WORD_HEADER = ["text", "weight", "value_gp", "value_multiplier", "notes"]
ITEM_HEADER = ["id", "name", "plural", "category", "subtype", "rarity", "value_gp", "weight_lb",
               "requires_attunement", "equippable", "usable_by", "tags", "notes", "effects"]

SHEETS = {
    "pockets": "1ohcDnC-1JzWsgt2tRwmVoUrNbSBPoMAF_BH3dQsRg-A",
    "loot": "1GDy6wfVFWugqEJo9HBDtgkGlceQTU3JgSVWYOv3J6Jg",
    "magic": "1FlsEkv36UJjQg0vtre7Ner1afoIuJe_mXHksOtLWGGI",
    "quirk": "1RQTuH98PCK3bA1Yb3TLH794bDLjp1hx5n6GOp6EzJ3E",
    "wonder": "1OMfauj5LzIg9qt4L-hRN9Fb4bSkZe3PJ_v5MU8TeSLg",
    "equipment": "1tMo_M3iqelQ6D77bDMStlcUI-tEU5RLgw09g1ldwAl0",
}

NUM = re.compile(r"^\d+$")
REF = re.compile(r"\[([^\[\]]+)\]")
ROMAN = {"i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5"}
SOURCES = {"here", "dmg", "xanatar", "xgte", "tasha", "-"}

# {keyword}s the sheets use for repeated choices.
KEYWORDS = {
    "plus": "{;+1 ;+1 ;+2 }",
    "frequency": "{once per day;once per short rest;three times per day;once per long rest;once per week}",
    "frequance": "{once per day;once per short rest;three times per day;once per long rest;once per week}",
    "damagetype": "[damage_type]",
    "deity": "{a forgotten god;the god of the dead;a sea goddess;a trickster god;the sun god;a nature spirit}",
    "stat": "{Strength;Dexterity;Constitution;Intelligence;Wisdom;Charisma}",
    "xx": "",
}

# Shared word lists (`[_w_Color]` and friends) live outside the shared sheets; these stand in for them.
FALLBACKS = {
    "color": "red;blue;green;yellow;black;white;grey;purple;orange;brown;crimson;gold;silver;teal;pink",
    "animalsmall": "cat;rat;crow;frog;fox;rabbit;owl;snake;toad;weasel;bat;squirrel;hedgehog;mouse;sparrow",
    "animallarge": "bear;horse;wolf;stag;boar;lion;bull;elk;tiger;eagle;shark;ox;camel;elephant",
    "creature": "goblin;orc;troll;ogre;dragon;giant;ghost;wraith;demon;devil;fairy;mermaid;owlbear;basilisk;harpy",
    "specificcreature": "a goblin chief;a lonely troll;an old red dragon;a hag;a vampire lord;a lich;a unicorn;a fallen angel",
    "creatureaberration": "beholder;mind flayer;aboleth;gibbering mouther;chuul",
    "creaturecelestial": "angel;pegasus;unicorn;couatl;deva",
    "creatureconstruct": "golem;animated armor;homunculus;clockwork soldier;shield guardian",
    "creaturedragon": "red dragon;blue dragon;green dragon;black dragon;white dragon;gold dragon;wyvern",
    "creatureelemental": "fire elemental;water elemental;earth elemental;air elemental;salamander",
    "creaturefey": "pixie;sprite;dryad;satyr;hag;redcap",
    "creaturefiend": "demon;devil;imp;hell hound;succubus;rakshasa",
    "creaturegiant": "hill giant;stone giant;frost giant;fire giant;cloud giant;ettin;ogre",
    "creaturehumanoid": "human;elf;dwarf;halfling;gnome;orc;goblin;kobold;lizardfolk",
    "creaturemonstrosity": "owlbear;manticore;chimera;griffon;basilisk;harpy;minotaur",
    "creatureooze": "gelatinous cube;black pudding;ochre jelly;grey ooze",
    "creatureplant": "treant;shambling mound;myconid;awakened tree;vine blight",
    "creatureundead": "skeleton;zombie;ghoul;ghost;wraith;vampire;lich;mummy",
    "curse": "bad luck;nightmares;a nagging cough;an unquenchable thirst;itching;forgetfulness;sneezing fits",
    "smell": "roses;smoke;old socks;wet dog;lavender;rotten eggs;fresh bread;the sea;pine;vinegar",
    "liquid": "water;wine;oil;ink;blood;milk;honey;vinegar",
    "sound": "a low hum;a bell;whispering;laughter;a wolf's howl;thunder;a heartbeat;singing",
    "deity": "a forgotten god;the god of the dead;a sea goddess;a trickster god;the sun god;a nature spirit",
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
}
NOT_TABLES = {"typespecifictable", "xx"}  # references to tables that are not in the shared sheets
OWN_TABLES = {"damage_type"}  # app word tables the keywords map to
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
# Files this importer writes in the kind folders (import_; the dnd site import writes dnd_, hand-written files are created_).
OUTPUT_FILES = ("import_pocket_finds.csv", "import_found.csv", "import_magic_finds.csv", "import_things_of_wonder.csv",
                "import_more_equipment.csv")


def wonder_folder(name: str) -> str:
    words = set(re.findall(r"[a-z]+", name.lower()))
    for folder, hints in (("weapons", {"weapon", "bow"}), ("armor", {"armor", "shield"}), ("clothing", {"coat"}),
                          ("jewelry_and_art", {"ring"})):
        if words & hints:
            return folder
    return "wondrous"
EQUIPMENT_TABS = {
    "Adventuring gear": ("gear", ""), "Books, Paper & Writing": ("gear", "book"), "Clothing": ("clothing", ""),
    "Containers, furniture & trade goods": ("gear", "container"), "Tools": ("tool", ""),
    "Religion & Arcana": ("gear", "holy"),
}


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
    rest = [c for c in columns if c != att and not all(row[c].lower() in SOURCES or not row[c] for row in run)]
    name = rest[0] if rest else first
    desc = next((c for c in rest[1:] if sum(bool(row[c]) for row in run) >= len(run) / 2), None)
    header = ""
    for h in range(start - 1, -1, -1):  # the nearest short label above the entries
        cells = [rows[h][c] for c in [name, *range(t + 2, first + 5)]]
        label = next((c for c in cells if re.search(r"[A-Za-z]", c) and len(c) < 60 and not c.lower().startswith("att")), "")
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

    def find(self, name: str, sheet: str, tab: str) -> Block | None:
        k = key(re.sub(r"^_[a-z]_(tables)?", "", name))
        if k in ALIASES:
            alias_sheet, alias_tab, alias_header = ALIASES[k]
            return next((b for b in self.blocks if b.sheet == alias_sheet and tab_slug(b.tab) == alias_tab
                         and key(b.header) == key(alias_header)), None)
        for variant in (k, k.rstrip("s"), k + "s", k.removesuffix("es")):
            matches = self.by_key.get(variant, [])
            if matches:
                return min(matches, key=lambda b: (b.tab != tab, b.sheet != sheet))
        return None


# --- text conversion ---


def convert(text: str, block: Block, resolver: Resolver, report: Report) -> str:
    text = clean(html.unescape(re.sub(r"<[^>]+>", "", text.replace("\n", " "))))
    text = re.sub(r"[\[{]([A-Za-z]+)\}", r"{\1}", text)  # sheet typo "[frequency}"
    text = re.sub(r"\{([A-Za-z]+)\}", lambda m: KEYWORDS.get(m.group(1).lower(), m.group(0)), text)

    def ref(match: re.Match) -> str:
        name = match.group(1)
        if "=" in name or name in OWN_TABLES:
            return match.group(0)
        if key(name) in NOT_TABLES:
            return ""
        fallback = key(re.sub(r"^_[a-z]_", "", name))
        if name.startswith("_w_") and fallback in FALLBACKS:
            return f"[sheet_{fallback}]"  # a shared word list, not the sheet table with the same name
        if target := resolver.find(name, block.sheet, block.tab):
            return f"[{target.id}]"
        if fallback in FALLBACKS:
            return f"[sheet_{fallback}]"
        report.missing(name, f"{block.sheet}/{block.tab}")
        return f"({name})"  # a GM note such as [Party Number], kept readable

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
    return [item_id, name, "", category, subtype, rarity, value, 0, str(attunement).lower(), "false", "any", tags, notes,
            effects]


def build(tabs: dict[str, list[tuple[str, list[list[str]]]]], existing_names: set[str]) -> tuple[dict, dict, Report]:
    report = Report()
    blocks = [b for sheet in ("pockets", "loot", "magic", "quirk") for tab, raw in tabs.get(sheet, [])
              for b in find_blocks(sheet, tab, raw) if b.entries]
    resolver = Resolver(blocks, report)
    headers = {(b.sheet, b.tab, key(b.header)): b for b in blocks if b.header}
    for b in blocks:  # "Ring" names "Ring (1d1000)", "Staff" names "Staffs"
        for k in (key(re.sub(r"\(.*\)", "", b.header)), key(b.header).rstrip("s")):
            headers.setdefault((b.sheet, b.tab, k), b)
    word_tables: dict[str, list[list]] = {b.id: words_for(b, resolver, report, headers) for b in blocks}
    for name, words in FALLBACKS.items():
        word_tables[f"sheet_{name}"] = [[w, 1, "", "", ""] for w in words.split(";")]
    items: dict[str, list[list]] = {}

    def find(sheet: str, tab: str, header: str) -> Block | None:
        return next((b for b in blocks if b.sheet == sheet and key(b.tab) == key(tab) and key(b.header) == key(header)), None)

    # Pockets: one item per kind of person.
    pockets = []
    for header, item_id, value in (("Poor / Common People", "pocket_find_poor", 0.1),
                                   ("Rich / Important people", "pocket_find_rich", 1),
                                   ("Savage", "pocket_find_savage", 0.1)):
        if block := find("pockets", "Loot", header):
            pockets.append(item(item_id, f"[{block.id}]", "pocket_find", "standard", value,
                                f"Found in the pockets of {header.split(' / ')[0].lower()} people.", "trinket"))
    items["trinkets_and_junk/import_pocket_finds.csv"] = pockets

    # Nonmagical loot: one item per loot type.
    if type_block := find("loot", "Loot", "Type"):
        for entry in type_block.entries:
            kind = key(entry.text)
            if (target := resolver.find(entry.text.strip("[]"), "loot", "Loot")) and kind in FOUND_KINDS:
                folder, category = FOUND_KINDS[kind]
                items.setdefault(f"{folder}/import_found.csv", []).append(item(
                    f"found_{kind}", f"[{target.id}]", category, "standard", CATEGORY_VALUES.get(kind, 1),
                    "Found loot: odd, specific and usually worth little.", "found"))

    # Magic items: per tab, any table that lists named items with descriptions, plus a chance of an extra quirk.
    extra = find("magic", "Items", "Extra")
    if extra:
        rows = []
        for word in word_tables[extra.id]:
            text = word[0]
            if text.lower() == "roll twice":
                rows.append(["", word[1], "", "", f"[{extra.id}_once] [{extra.id}_once]"])
            elif text.lower() == "none" or not REF.search(text):
                rows.append(["", word[1], "", "", ""])
            else:
                rows.append(["", word[1], "", "", f"Quirk: {text}."])
        word_tables[f"{extra.id}_once"] = [r for r in rows if "_once]" not in r[4]]
        word_tables[extra.id] = rows
    for tab, raw in tabs.get("magic", []):
        if key(tab) in ("items",):
            continue
        # Lists of named magic items: most entries have a real description.
        leaves = [b for b in blocks if b.sheet == "magic" and b.tab == tab and b.entries and key(b.header) != "type"
                  and sum(len(e.desc) > 25 for e in b.entries) >= len(b.entries) / 2]
        if not leaves:
            continue
        any_id = f"magic_{tab_slug(tab)}_any"
        word_tables[any_id] = [[f"[{b.id}]", len(b.entries), "", "", ""] for b in leaves]
        consumable = "single" in key(tab)
        items.setdefault(f"{MAGIC_TABS.get(tab_slug(tab), 'wondrous')}/import_magic_finds.csv", []).append(item(f"magic_find_{tab_slug(tab)}", f"[{any_id}]" + (f"[{extra.id}]" if extra and not consumable else ""),
                          "magic_consumable" if consumable else "magic_item", "uncommon", 100 if consumable else 400,
                          "", "", tab_slug(tab)))

    # Things of wonder: the item, its description and its whole effects table.
    wonder = []
    for tab, raw in tabs.get("wonder", []):
        for name, desc, effects in wonder_blocks(tab, raw):
            table_id = f"wonder_{snake(name)}"[:60]
            block = Block("wonder", tab, name, [])
            word_tables[table_id] = [[convert(e, block, resolver, report), 1, "", "", ""] for e in effects]
            notes = _plain(short(convert(desc, block, resolver, report))) if desc else ""
            row = item(table_id, clean(name), "magic_item", "rare", 2000, notes, "wonder", "wondrous", effects=table_id)
            wonder.append(row)
            items.setdefault(f"{wonder_folder(name)}/import_things_of_wonder.csv", []).append(row)
    # The magic sheet repeats some of them with only "See Table of Wonder for effects"; keep the full ones.
    wonder_names = [set(re.findall(r"[a-z]+", row[1].lower())) - {"of", "set", "the"} for row in wonder]
    for table_id, rows in word_tables.items():
        if table_id.startswith("magic_"):
            word_tables[table_id] = [r for r in rows if not ("Wonder" in r[4] and any(
                names <= set(re.findall(r"[a-z]+", r[0].lower())) for names in wonder_names))]

    # Extra equipment: rows with a name and a price that the equipment list does not have yet.
    for tab, raw in tabs.get("equipment", []):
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
            items.setdefault(f"{CATEGORY_FOLDERS[category]}/import_more_equipment.csv", []).append([f"extra_{slug(natural)}"[:60], natural, "", category, slug(_tab_name(tab)), "standard", price,
                              parse_weight(weight), "false", "false", "any", tag, short(clean(desc)) if desc else note, ""])
    return word_tables, items, report


def _plain(text: str) -> str:
    """Item notes are shown as written, so they must not hold choices: keep the first option of each."""
    while re.search(r"\{[^{}]*\}", text):
        text = re.sub(r"\{([^{};]*)(?:;[^{}]*)?\}", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def _tab_name(tab: str) -> str:
    """Cached tab names use _ for spaces and symbols; match them to the real names."""
    return next((name for name in EQUIPMENT_TABS if key(name) == key(tab)), tab)


def write(word_tables: dict[str, list[list]], items: dict[str, list[list]]) -> None:
    shutil.rmtree(WORDS_OUT, ignore_errors=True)
    WORDS_OUT.mkdir(parents=True)
    for table_id, rows in sorted(word_tables.items()):
        if rows:
            _write_csv(WORDS_OUT / f"{table_id}.csv", WORD_HEADER, rows)
    for old in [p for name in (*OUTPUT_FILES, "found_loot.csv") for p in ITEMS_OUT.rglob(name)]:
        old.unlink()  # earlier output, possibly in another folder
    for file, rows in sorted(items.items()):
        (ITEMS_OUT / file).parent.mkdir(parents=True, exist_ok=True)
        _write_csv(ITEMS_OUT / file, ITEM_HEADER, rows)
        print(f"{file}: {len(rows)} items")
    print(f"{sum(1 for r in word_tables.values() if r)} word tables in {WORDS_OUT.relative_to(DATA.parent)}")


def _write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def existing_item_names() -> set[str]:
    names = set()
    for path in ITEMS_OUT.rglob("*.csv"):
        if path.name in OUTPUT_FILES:
            continue
        names.update(base_name(row["name"]) for row in csv.DictReader(path.open(encoding="utf-8")))
    return names


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--cache", type=Path, help="read <sheet>--<tab>.csv files from this folder instead of Google")
    args = parser.parse_args()
    tabs = {sheet: cached_tabs(args.cache, sheet) if args.cache else fetch_tabs(sheet_id)
            for sheet, sheet_id in SHEETS.items()}
    word_tables, items, report = build(tabs, existing_item_names())
    write(word_tables, items)
    if report.unresolved:
        print(f"{len(report.unresolved)} references not found (left as plain words):")
        for ref, where in sorted(report.unresolved.items()):
            print(f"  [{ref}] in {', '.join(sorted(where))}")
    if report.fixed:
        print(f"{len(report.fixed)} texts with broken syntax were repaired:")
        for line in report.fixed:
            print(f"  {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
