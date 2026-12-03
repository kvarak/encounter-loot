"""Found (nonmagical) loot: one entry item per loot type."""

import re

from app.importers.loot.common import item, key
from app.importers.loot.context import Sheets


# Texts are priced by their words (TEXT_PRICES), the other loot types by a guess (the sheet has no prices).
CATEGORY_VALUES = {"armor": 10, "clothing": 1, "container": 1, "jewelery": 10, "text": 0, "weapon": 5, "other": 1}
# Found texts priced like the Varlyn equipment list item they are: (table, pattern in a word, Varlyn item name). Paper
# counts per sheet, times the average of its {a-b} number of sheets.
TEXT_PRICES = [
    ("loot_text", r"nameless book|book titled|\[loot_text_writing_surface\]", "Book"),
    ("loot_text", r"^a book - ", "Tome of epics"),
    ("loot_text", r"false book", "False book"),
    ("loot_paper", r"sheets of ordinary blank paper", "Paper (one sheet)"),
    ("loot_paper", r"glue paper", "Paper (glue (one sheet))"),
    ("loot_paper", r"sheets of parchment", "Parchment (one sheet)"),
    ("loot_paper", r"sheets of stationery", "Stationery"),
    ("loot_writing_implements", r"^chalkboard", "Chalkboard"),
    ("loot_writing_implements", r"charcoal", "Charcoal (1 stick)"),
    ("loot_writing_implements", r"chalk$", "Chalk (1 piece)"),
    ("loot_writing_implements", r"invisible\} ink", "Invisible ink"),
    ("loot_writing_implements", r"quill pen", "Ink pen"),
    ("loot_writing_implements", r"ink$", "Ink"),
    ("loot_writing_implements", r"sealing wax", "Sealing wax"),
]
UNPRICED_TEXT = 2  # texts the Varlyn list has no price for (paintings, deeds)


# Items go to data/items/<kind>/, so a quick-items pill covers one kind of item from every source.
FOUND_KINDS = {  # loot type -> (folder, category)
    "armor": ("armor", "armor"), "weapon": ("weapons", "weapon"), "clothing": ("clothing", "clothing"),
    "jewelery": ("jewelry_and_art", "treasure"), "text": ("books_and_letters", "gear"),
    "container": ("gear", "gear"), "other": ("trinkets_and_junk", "curiosity"),
}


def found_items(sheets: Sheets, prices: dict[str, float]) -> None:
    """Nonmagical loot: one item per loot type, in the folder of its kind."""
    _price_texts(sheets, prices)
    type_block = sheets.find("loot", "Loot", "Type")
    for entry in type_block.entries if type_block else []:
        kind = key(entry.text)
        target = sheets.resolver.find(entry.text.strip("[]"), "loot", "Loot")
        if target and kind in FOUND_KINDS:
            folder, category = FOUND_KINDS[kind]
            sheets.add(f"{folder}/import_found.csv", item(
                f"found_{kind}", f"[{target.id}]", category, "standard", CATEGORY_VALUES.get(kind, 1),
                "Found loot: odd, specific and usually worth little.", "found"))


def _price_texts(sheets: Sheets, prices: dict[str, float]) -> None:
    """Word values for found texts from Varlyn prices; the rows that pick paper or writing implements add nothing
    themselves."""
    tables = sheets.word_tables
    for table in ("loot_text", "loot_paper", "loot_writing_implements"):
        for row in tables.get(table, []):
            price = next((prices.get(key(name)) for t, pattern, name in TEXT_PRICES
                          if t == table and re.search(pattern, row[0])), None)
            if price is not None:
                row[2] = round(price * _count(row[0]), 2)
            elif table != "loot_text" or not re.search(r"\[loot_(paper|writing_implements)\]", row[0]):
                row[2] = UNPRICED_TEXT


def _count(words: str) -> float:
    """The average of a {a-b} number of things, or 1."""
    match = re.search(r"\{(\d+)-(\d+)\}", words)
    return (int(match.group(1)) + int(match.group(2))) / 2 if match else 1
