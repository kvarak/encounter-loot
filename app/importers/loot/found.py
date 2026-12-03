"""Found (nonmagical) loot: one entry item per loot type."""

from app.importers.loot.common import item, key
from app.importers.loot.context import Sheets


# A guess per loot type (the sheet has no prices). Texts have none: their worth depends too much on what they say and
# who wants them, so they are tagged unpriced and shown as "value varies".
CATEGORY_VALUES = {"armor": 10, "clothing": 1, "container": 1, "jewelery": 10, "text": 0, "weapon": 5, "other": 1}
UNPRICED = {"text"}


# Items go to data/items/<kind>/, so a quick-items pill covers one kind of item from every source.
FOUND_KINDS = {  # loot type -> (folder, category)
    "armor": ("armor", "armor"), "weapon": ("weapons", "weapon"), "clothing": ("clothing", "clothing"),
    "jewelery": ("jewelry_and_art", "treasure"), "text": ("books_and_letters", "gear"),
    "container": ("gear", "gear"), "other": ("trinkets_and_junk", "curiosity"),
}


def found_items(sheets: Sheets) -> None:
    """Nonmagical loot: one item per loot type, in the folder of its kind."""
    type_block = sheets.find("loot", "Loot", "Type")
    for entry in type_block.entries if type_block else []:
        kind = key(entry.text)
        target = sheets.resolver.find(entry.text.strip("[]"), "loot", "Loot")
        if target and kind in FOUND_KINDS:
            folder, category = FOUND_KINDS[kind]
            sheets.add(f"{folder}/import_found.csv", item(
                f"found_{kind}", f"[{target.id}]", category, "standard", CATEGORY_VALUES.get(kind, 1),
                *(("Found loot: odd and specific.", "found;unpriced") if kind in UNPRICED
                  else ("Found loot: odd, specific and usually worth little.", "found"))))

