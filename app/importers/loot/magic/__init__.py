"""Magic items, one entry item per magic tab, like Robert's generator."""

from app.importers.loot.common import item, key, tab_slug
from app.importers.loot.context import Sheets
from app.importers.loot.magic.extras import GROUP_TYPES, extra_table
from app.importers.loot.magic.armor import armor_tables
from app.importers.loot.magic.clothing import clothing_tables
from app.importers.loot.magic.jewelry import jewelry_tables
from app.importers.loot.magic.rods import rod_tables
from app.importers.loot.magic.singleuse import single_use_tables
from app.importers.loot.magic.weapons import weapon_tables
from app.importers.loot.magic.wondrous import wondrous_tables


# Tabs built like Robert's per-type functions (a base item, a power with the type word replaced, an appearance).
BUILT_TYPES = {
    "weapon": weapon_tables, "armor": armor_tables, "single_use": single_use_tables, "jewelery": jewelry_tables,
    "rod_staff_wand": rod_tables, "clothing": clothing_tables, "wondrous": wondrous_tables,
}
MAGIC_TABS = {  # magic sheet tab -> folder
    "armor": "armor", "weapon": "weapons", "clothing": "clothing", "jewelery": "jewelry_and_art",
    "rod_staff_wand": "wondrous", "wondrous": "wondrous", "single_use": "potions_and_consumables",
}


def magic_items(sheets: Sheets) -> None:
    """Per magic tab: any of its lists of named items, plus a chance of an extra quirk, power or curse."""
    for tab, _ in sheets.tabs.get("magic", []):
        slug = tab_slug(tab)
        if slug == "items":
            continue
        # Lists of named magic items: most entries have a real description.
        leaves = [b for b in sheets.blocks if b.sheet == "magic" and b.tab == tab and key(b.header) != "type"
                  and sum(len(e.desc) > 25 for e in b.entries) >= len(b.entries) / 2]
        any_id = f"magic_{slug}_any"
        if slug in BUILT_TYPES and (built := BUILT_TYPES[slug](sheets, tab)):
            sheets.word_tables[any_id] = built
        elif leaves:
            sheets.word_tables[any_id] = [[f"[{b.id}]", len(b.entries), "", "", ""] for b in leaves]
        else:
            continue
        consumable = slug == "single_use"
        extra = "" if consumable else _extras(sheets, slug, any_id)
        sheets.add(f"{MAGIC_TABS.get(slug, 'wondrous')}/import_magic_finds.csv", item(
            f"magic_find_{slug}", f"[{any_id}]" + (f" [{extra}]" if extra else ""),
            "magic_consumable" if consumable else "magic_item", "uncommon", 100 if consumable else 400, "", "", slug))


def _extras(sheets: Sheets, slug: str, any_id: str) -> str:
    """The extras of the tab's items: one table for the tab (returned, for the item's name), or, where quirks depend
    on the item type (armor or shield, which weapon), one per type, added to each group's word in the tab's table."""
    if slug not in GROUP_TYPES:
        return extra_table(sheets, slug)
    types = GROUP_TYPES[slug]
    for row in sheets.word_tables[any_id]:
        group = next((g for g in types if g and row[0] == f"[magic_{_spec_slug(slug)}_{g}]"), "")
        if extra := extra_table(sheets, slug, types[group]):
            row[0] = f"{row[0]} [{extra}]"
    return ""


def _spec_slug(slug: str) -> str:
    return {"rod_staff_wand": "rods"}.get(slug, slug)
