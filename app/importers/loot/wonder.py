"""Things of Wonder: items with their whole effect tables."""

import re

from app.importers.equipment import clean, short
from app.importers.loot.common import item, snake
from app.importers.loot.context import Sheets
from app.importers.loot.sheets import wonder_blocks


def wonder_folder(name: str) -> str:
    words = set(re.findall(r"[a-z]+", name.lower()))
    for folder, hints in (("weapons", {"weapon", "bow"}), ("armor", {"armor", "shield"}), ("clothing", {"coat"}),
                          ("jewelry_and_art", {"ring"})):
        if words & hints:
            return folder
    return "wondrous"


# A name ending in a generic word gets a random Varlyn base item ("Chaos Weapon" -> "Chaos Greataxe"); the tables
# are written by the Varlyn equipment import.
BASES = {"Weapon": "varlyn_weapon", "Bow": "varlyn_weapon_bow", "Armor": "varlyn_armor", "Shield": "varlyn_armor_shield"}


def with_base(name: str) -> str:
    return re.sub(rf"\b({'|'.join(BASES)})$", lambda m: f"[{BASES[m.group(1)]}]", name)


def wonder_items(sheets: Sheets) -> None:
    """Things of wonder: the item, its description and its whole effects table."""
    wonder_names = []
    for tab, raw in sheets.tabs.get("wonder", []):
        for name, desc, effects in wonder_blocks(tab, raw):
            table_id = f"wonder_{snake(name)}"[:60]
            sheets.word_tables[table_id] = [[sheets.convert(e, "wonder", tab), 1, "", "", ""] for e in effects]
            # The description is a word's note, not the item's, so its keywords and choices are rolled.
            text_id = f"{table_id[:55]}_text"
            notes = short(sheets.convert(desc, "wonder", tab)) if desc else ""
            sheets.word_tables[text_id] = [[with_base(clean(name)), 1, "", "", notes]]
            sheets.add(f"{wonder_folder(name)}/import_things_of_wonder.csv", item(
                table_id, f"[{text_id}]", "magic_item", "rare", 2000, "", "wonder", "wondrous", effects=table_id))
            wonder_names.append(set(re.findall(r"[a-z]+", name.lower())) - {"of", "set", "the"})
    # The magic sheet repeats some of them with only "See Table of Wonder for effects"; keep the full ones.
    for table_id, rows in sheets.word_tables.items():
        if table_id.startswith("magic_"):
            sheets.word_tables[table_id] = [r for r in rows if not ("Wonder" in r[4] and any(
                names <= set(re.findall(r"[a-z]+", r[0].lower())) for names in wonder_names))]
