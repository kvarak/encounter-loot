"""Keywords, the reference resolver and the conversion of sheet texts to name templates."""

import html
import re

from app.importers.equipment import clean
from app.importers.loot.common import Block, REF, Report, key, snake, tab_slug
from app.name_templates import check_syntax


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


# Sheet tables replaced by Varlyn ones: reference key -> word table (written by the Varlyn equipment import).
VARLYN_TABLES = {"skill": "varlyn_skill"}
OWN_TABLES = {"deity", "keyword_plus", "fcg_first_name", "fcg_last_name"}  # app tables the sheet texts map to
# "xxxx xxxx" in a sheet text is a blank for a name: a first and a family name from FCG's name lists.
NAME_BLANK = re.compile(r"\bx{3,}(\s+x{3,})?\b", re.IGNORECASE)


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


BREAK = re.compile(r"\s*<br\s*/?>\s*", re.IGNORECASE)


def line_breaks(text: str) -> str:
    """HTML line breaks as sentence breaks: "air crystals<br>These crystals..." -> "air crystals. These crystals..."."""
    while match := BREAK.search(text):
        before = text[:match.start()]
        gap = " " if not before or before[-1] in ".!?:;" else ". "
        text = before + gap + text[match.end():]
    return text.strip()


def convert(text: str, block: Block, resolver: Resolver, report: Report) -> str:
    text = clean(html.unescape(re.sub(r"<[^>]+>", "", line_breaks(text.replace("\n", " ")))))
    text = re.sub(r"[\[{]([A-Za-z]+)\}", r"{\1}", text)  # sheet typo "[frequency}"
    text = re.sub(r"\{\.;(?=\w)", "{.; ", text)  # "[animal]{.;mounted on...}": end here or go on, after a space
    text = re.sub(r"\{([A-Za-z]+)\}", lambda m: KEYWORDS.get(m.group(1).lower(), m.group(0)), text)
    text = SPELL.sub(r"[spells_level_\1]", text)
    text = re.sub(r"(?<!\.)\.\.(?!\.)", ".", text)  # a keyword's own full stop before a line break ("rest.. "); not "..."
    text = NAME_BLANK.sub(lambda m: "[fcg_first_name] [fcg_last_name]" if m.group(1) else "[fcg_first_name]", text)

    def ref(match: re.Match) -> str:
        name = match.group(1)
        if "=" in name or name in OWN_TABLES or name.startswith("spells_level_"):
            return match.group(0)
        if key(name) in NOT_TABLES:
            return ""
        if key(re.sub(r"^_[a-z]_", "", name)) in VARLYN_TABLES:
            return f"[{VARLYN_TABLES[key(re.sub(r'^_[a-z]_', '', name))]}]"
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
        rows.append([words, max(1, entry.weight), "", "", notes, *([entry.effects] if entry.effects else [])])
    return rows
