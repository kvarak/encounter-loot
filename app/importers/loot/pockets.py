"""Pocket loot: one entry item per wealth table."""

from app.importers.loot.common import item
from app.importers.loot.context import Sheets


def pocket_items(sheets: Sheets) -> None:
    """One item per kind of person whose pockets are searched."""
    for header, item_id, value in (("Poor / Common People", "pocket_find_poor", 0.1),
                                   ("Rich / Important people", "pocket_find_rich", 1),
                                   ("Savage", "pocket_find_savage", 0.1)):
        if block := sheets.find("pockets", "Loot", header):
            sheets.add("trinkets_and_junk/import_pocket_finds.csv", item(
                item_id, f"[{block.id}]", "pocket_find", "standard", value,
                f"Found in the pockets of {header.split(' / ')[0].lower()} people.", "trinket"))
