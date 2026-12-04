"""Things of Wonder: effects tables for the magic items that name them.

The Things of Wonder sheet is not a list of items of its own: the Magic Items sheet names its items ("Deck of Many
Things: See DMG or <link>"). Such a row gets the item's whole effects table and, if it only points elsewhere, the
item's description.
"""

import re

from app.importers.loot.common import Block, key, snake
from app.importers.loot.context import Sheets
from app.importers.loot.sheets import wonder_blocks

# Magic sheet names that differ from the Things of Wonder name of the same item.
ALIASES = {key("Cursed Armor of Glamor"): key("Cursed set of Glamor Armor"),
           key("Transforming Weapon"): key("Transforming Bow")}
POINTER = re.compile(r"\bsee\b.*(href|dmg|wonder|pdf)", re.IGNORECASE)  # a description that only points elsewhere


def link_wonders(sheets: Sheets, blocks: list[Block]) -> None:
    """Add the effects tables and link the magic sheet's rows to them (before the rows become words)."""
    wonders = {}
    for tab, raw in sheets.tabs.get("wonder", []):
        for name, desc, effects in wonder_blocks(tab, raw):
            table_id = f"wonder_{snake(name)}"[:60]
            sheets.word_tables[table_id] = [[sheets.convert(e, "wonder", tab), 1, "", "", ""] for e in effects]
            wonders.setdefault(key(name), (table_id, desc))
    for block in blocks:
        if block.sheet != "magic":
            continue
        for entry in block.entries:
            if found := wonders.get(ALIASES.get(key(entry.text), key(entry.text))):
                entry.effects = found[0]
                if not entry.desc or POINTER.search(entry.desc):  # "See DMG or <link>": the table is right here now
                    entry.desc = found[1]
