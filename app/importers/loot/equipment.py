"""Extra equipment from the Equipment sheet."""

import re

from app.importers.equipment import clean, natural_name, parse_price, parse_weight, short, slug
from app.importers.loot.common import base_name, key
from app.importers.loot.context import Sheets


CATEGORY_FOLDERS = {"gear": "gear", "clothing": "clothing", "tool": "tools"}


EQUIPMENT_TABS = {
    "Adventuring gear": ("gear", ""), "Books, Paper & Writing": ("gear", "book"), "Clothing": ("clothing", ""),
    "Containers, furniture & trade goods": ("gear", "container"), "Tools": ("tool", ""),
    "Religion & Arcana": ("gear", "holy"),
}


def equipment_items(sheets: Sheets, existing_names: set[str]) -> None:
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
