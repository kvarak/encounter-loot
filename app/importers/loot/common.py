"""Sheet ids, shared types and small helpers."""

import re
from dataclasses import dataclass, field
from pathlib import Path



DATA = Path(__file__).resolve().parents[2] / "data"


WORD_HEADER = ["text", "weight", "value_gp", "value_multiplier", "notes", "effects"]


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


# Files this importer writes in the kind folders (import_; the dnd site import writes dnd_, custom files are created_).
OUTPUT_FILES = ("import_pocket_finds.csv", "import_found.csv", "import_magic_finds.csv", "import_things_of_wonder.csv",
                "import_more_equipment.csv")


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
    effects: str = ""  # word table of the item's effects (Things of Wonder)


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


def item(item_id: str, name: str, category: str, rarity: str, value: float, notes: str, tags: str = "",
         subtype: str = "imported", attunement: bool = False, effects: str = "") -> list:
    return [item_id, name, "", category, subtype, rarity, value, 0, str(attunement).lower(), "false", "any", tags,
            notes, effects]


Tabs = dict[str, list[tuple[str, list[list[str]]]]]


WordTables = dict[str, list[list]]


Items = dict[str, list[list]]  # path under data/items -> item rows
