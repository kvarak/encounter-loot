"""Import Varlyn equipment into data/items/*.csv.

Two sources:
- The equipment Google Sheet behind dnd.rigo.nu/RulesEquipment/equipment.html: weapons, armor, ammunition,
  gear, tools, clothing, food and trade goods. It has no weapon mechanics, so damage, Varlyn category and
  properties come from WEAPONS below (taken from the Varlyn weapon rules).
- The Varlyn rules pages in the dnd repo (docs/_RulesEquipment): alchemical items, herbal remedies and
  poisons, including flask availability and quality tiers.

Run: make import-equipment (re-run whenever a source changes; review the diff before committing), or let
the app import at run time (see app/runtime_import.py), which downloads the rules pages from GitHub.
"""

import csv
import io
import html
import json
import os
import re
import sys
import tempfile
import urllib.request
from collections.abc import Callable
from pathlib import Path

SHEET_TITLE = "Equipment List"  # the sheet behind the dnd site's equipment page
SHEET_URL = (
    "https://docs.google.com/spreadsheets/d/1xUNZ5xcqvfepphKklfj4HQ3CbSyk342a3eIMTnSAKUY"
    "/gviz/tq?tqx=out:json&headers=1"
)
DATA = Path(__file__).resolve().parents[2] / "data"
RULES_DIR = Path(os.environ.get("VARLYN_RULES_DIR", "/varlyn/docs/_RulesEquipment"))
RULES_URL = "https://raw.githubusercontent.com/kvarak/dnd/main/docs/_RulesEquipment"
RULES_PAGES = ("alchemical.md", "herbal.md", "poison.md")
SKILLS_URL = "https://raw.githubusercontent.com/kvarak/dnd/main/docs/_RulesCharacter/skills.md"
SKILL_TABS = ("untrained", "knowledge", "practical", "craft")  # not traits, background traits nor folk skills
HEADER = [
    "id", "name", "plural", "category", "subtype", "rarity", "value_gp", "weight_lb",
    "requires_attunement", "equippable", "usable_by", "tags", "notes", "usage_die", "flask",
]
GP = {"pp": 10.0, "gp": 1.0, "ep": 0.5, "sp": 0.1, "cp": 0.01}

# Sheet categories that are never loot (services, people, animals, vehicles, ships).
SKIP_CATEGORIES = {"Service", "Hireling", "Animals", "Vehicles", "Water"}

# Gear output files: sheet category -> (file, item category, extra tags)
GEAR = {
    "Outdoor gear": ("adventuring_gear.csv", "gear", []),
    "Camping": ("adventuring_gear.csv", "gear", []),
    "Light": ("adventuring_gear.csv", "gear", ["light"]),
    "Containers": ("adventuring_gear.csv", "gear", ["container"]),
    "Misc": ("adventuring_gear.csv", "gear", []),
    "Hunting and Fishing": ("adventuring_gear.csv", "gear", []),
    "Ice and snow": ("adventuring_gear.csv", "gear", []),
    "Animal equipment": ("adventuring_gear.csv", "gear", []),
    "Weapon, Accessory": ("adventuring_gear.csv", "gear", []),
    "Writing supplies": ("adventuring_gear.csv", "gear", []),
    "Book": ("adventuring_gear.csv", "gear", ["book"]),
    "Instrument": ("adventuring_gear.csv", "gear", ["instrument"]),
    "Arcane items": ("adventuring_gear.csv", "gear", ["arcane_focus"]),
    "Holy items": ("adventuring_gear.csv", "gear", ["holy"]),
    "Tools": ("tools.csv", "tool", []),
    "Clothing": ("clothing.csv", "clothing", []),
    "Footwear": ("clothing.csv", "clothing", []),
    "Headwear": ("clothing.csv", "clothing", []),
    "Accessories": ("clothing.csv", "clothing", []),
    "Food": ("food_and_spices.csv", "food", ["food"]),
    "Spice": ("food_and_spices.csv", "spice", ["food"]),
    "Trade goods": ("trade_goods.csv", "trade_goods", ["trade_goods"]),
    "Textile": ("trade_goods.csv", "trade_goods", ["trade_goods"]),
}

# Weapons: sheet name -> (id, display name, plural, Varlyn subtype, damage, tags, default weight)
# Mechanics from dnd/docs/_RulesEquipment/weapons.md; "est." where the rules give none.
WEAPONS = {
    "Club": ("club", "Club", "clubs", "simple_light", "1d4 bludgeoning", "light;slam", 2),
    "Dagger": ("dagger", "Dagger", "daggers", "simple_light", "1d4 piercing", "light;finesse;thrown;conceal;close_quarters", 1),
    "Sickle": ("sickle", "Sickle", "sickles", "simple_light", "1d4 slashing", "light", 2),
    "Light hammer": ("light_hammer", "Light hammer", "light hammers", "simple_light", "1d4 bludgeoning (est.)", "light;thrown", 2),
    "Handaxe": ("handaxe", "Handaxe", "handaxes", "simple", "1d6 slashing", "thrown", 2),
    "Mace": ("mace", "Mace", "maces", "simple", "1d6 bludgeoning", "", 4),
    "Spear": ("spear", "Spear", "spears", "simple", "1d6 piercing", "thrown;versatile;shove", 3),
    "Greatclub": ("greatclub", "Greatclub", "greatclubs", "simple_two_handed", "1d8 bludgeoning", "two_handed;slam", 10),
    "Quarterstaff": ("quarterstaff", "Quarterstaff", "quarterstaffs", "simple_two_handed", "1d8 bludgeoning", "two_handed;shove", 4),
    "Rapier": ("rapier", "Rapier", "rapiers", "martial_light", "1d6 piercing", "light;finesse", 2),
    "Shortsword": ("shortsword", "Shortsword", "shortswords", "martial_light", "1d6 piercing", "light;finesse;close_quarters", 2),
    "Trident": ("trident", "Trident", "tridents", "martial_light", "1d6 piercing", "light;thrown;versatile;shove", 4),
    "Dagger, Punching": ("punching_dagger", "Punching dagger", "punching daggers", "martial_light", "1d4 piercing", "light;finesse;close_quarters", 1),
    "Battleaxe": ("battleaxe", "Battleaxe", "battleaxes", "martial", "1d8 slashing", "versatile", 4),
    "Flail": ("flail", "Flail", "flails", "martial", "1d8 bludgeoning", "chained", 2),
    "Morningstar": ("morningstar", "Morningstar", "morningstars", "martial", "1d8 piercing", "slam", 4),
    "Longsword": ("longsword", "Longsword", "longswords", "martial", "1d8 slashing", "versatile", 3),
    "Scimitar": ("scimitar", "Scimitar", "scimitars", "martial", "1d8 slashing", "", 3),
    "War pick": ("war_pick", "War pick", "war picks", "martial", "1d8 piercing", "armor_piercer", 2),
    "Warhammer": ("warhammer", "Warhammer", "warhammers", "martial", "1d8 bludgeoning", "versatile", 2),
    "Glaive": ("glaive", "Glaive", "glaives", "martial_two_handed_reach", "1d10 slashing", "two_handed;reach;shove", 6),
    "Halberd": ("halberd", "Halberd", "halberds", "martial_two_handed_reach", "1d10 slashing", "two_handed;reach;shove", 6),
    "Pike": ("pike", "Pike", "pikes", "martial_two_handed_reach", "1d10 piercing", "two_handed;reach;shove", 18),
    "Greataxe": ("greataxe", "Greataxe", "greataxes", "martial_two_handed", "2d6 slashing", "two_handed", 7),
    "Greatsword": ("greatsword", "Greatsword", "greatswords", "martial_two_handed", "2d6 slashing", "two_handed", 6),
    "Maul": ("maul", "Maul", "mauls", "martial_two_handed", "2d6 bludgeoning", "two_handed;slam", 10),
    "Duom": ("duom", "Duom", "duoms", "martial_special", "1d10 piercing", "reach;two_handed;special", 6),
    "Lance": ("lance", "Lance", "lances", "martial_special", "1d12 piercing", "reach;special", 6),
    "Spiked Chain": ("spiked_chain", "Spiked chain", "spiked chains", "martial_special", "2d4 piercing", "chained;reach;two_handed;special", 10),
    "Whip": ("whip", "Whip", "whips", "martial_special", "1d4 slashing", "chained;finesse;reach", 3),
    "Crossbow, light": ("light_crossbow", "Light crossbow", "light crossbows", "simple_ranged", "1d8 piercing, 80/320", "ranged;ammunition;loading;two_handed", 5),
    "Crossbow, heavy": ("heavy_crossbow", "Heavy crossbow", "heavy crossbows", "simple_ranged", "1d10 piercing, 100/400", "ranged;ammunition;heavy;loading;two_handed", 18),
    "Dart": ("dart", "Dart", "darts", "simple_ranged", "1d4 piercing, 20/60", "ranged;thrown;conceal;finesse", 0.25),
    "Javelin": ("javelin", "Javelin", "javelins", "simple_ranged", "1d6 piercing, 30/120", "ranged;thrown", 2),
    "Shortbow": ("shortbow", "Shortbow", "shortbows", "simple_ranged", "1d6 piercing, 80/320", "ranged;ammunition;two_handed", 2),
    "Sling": ("sling", "Sling", "slings", "simple_ranged", "1d4 bludgeoning, 30/120", "ranged;ammunition", 0),
    "Bola": ("bola", "Bola", "bolas", "simple_ranged", "1d4 bludgeoning, 20/60 (est.)", "ranged;thrown;special", 2),
    "Blowgun": ("blowgun", "Blowgun", "blowguns", "martial_ranged", "1 piercing, 25/100", "ranged;ammunition;loading", 1),
    "Boomerang": ("boomerang", "Boomerang", "boomerangs", "martial_ranged", "1d4 bludgeoning, 20/60", "ranged;finesse", 2),
    "Crossbow, hand": ("hand_crossbow", "Hand crossbow", "hand crossbows", "martial_ranged", "1d6 piercing, 30/120", "ranged;ammunition;light;loading", 3),
    "Longbow": ("longbow", "Longbow", "longbows", "martial_ranged", "1d8 piercing, 150/600", "ranged;ammunition;heavy;two_handed", 2),
    "Bow Composite": ("composite_longbow", "Composite longbow", "composite longbows", "martial_ranged", "1d10 piercing, 150/600", "ranged;ammunition;heavy;two_handed;special", 8),
    "Net": ("net", "Net", "nets", "martial_ranged", "restrains, 5/15", "ranged;special", 3),
}

# Armor: sheet name -> (id, display name, subtype, AC note, default weight)
ARMOR = {
    "Padded Armor": ("padded_armor", "Padded armor", "light", "AC 11 + Dex, stealth disadv.", 8),
    "Leather Armor": ("leather_armor", "Leather armor", "light", "AC 11 + Dex", 10),
    "Studded Leather Armor": ("studded_leather", "Studded leather armor", "light", "AC 12 + Dex", 13),
    "Hide Armor": ("hide_armor", "Hide armor", "medium", "AC 12 + Dex (max 2)", 12),
    "Chain Shirt": ("chain_shirt", "Chain shirt", "medium", "AC 13 + Dex (max 2)", 20),
    "Scale Mail": ("scale_mail", "Scale mail", "medium", "AC 14 + Dex (max 2), stealth disadv.", 45),
    "Breastplate": ("breastplate", "Breastplate", "medium", "AC 14 + Dex (max 2)", 20),
    "Half Plate": ("half_plate", "Half plate", "medium", "AC 15 + Dex (max 2), stealth disadv.", 40),
    "Ring Mail": ("ring_mail", "Ring mail", "heavy", "AC 14, stealth disadv.", 40),
    "Chain Mail": ("chain_mail", "Chain mail", "heavy", "AC 16, Str 13, stealth disadv.", 55),
    "Splint Mail": ("splint_armor", "Splint mail", "heavy", "AC 17, Str 15, stealth disadv.", 60),
    "Plate Mail": ("plate_armor", "Plate mail", "heavy", "AC 18, Str 15, stealth disadv.", 65),
    "Buckler": ("buckler", "Buckler", "shield", "+1 AC", 2),
    "Buckler, Strapped": ("strapped_buckler", "Strapped buckler", "shield", "+1 AC", 3),
    "Shield": ("shield", "Shield", "shield", "+2 AC", 6),
}

# Ammunition: sheet name -> (id, display name, plural, tags, usage die).
# Basic ammunition is a stack tracked with a usage die (Varlyn "Usage Dice"); the sheet price buys a full
# stack. Special arrows and bullets are single pieces.
AMMUNITION = {
    "Arrows": ("arrows", "Arrows", "", "", "d12"),
    "Arrows, Blunt": ("blunt_arrows", "Blunt arrows", "", "", "d12"),
    "Blowgun needles": ("blowgun_needles", "Blowgun needles", "", "", "d20"),
    "Crossbow bolts": ("crossbow_bolts", "Crossbow bolts", "", "", "d12"),
    "Sling bullets": ("sling_bullets", "Sling bullets", "", "", "d12"),
    "Arrow, Blinding": ("blinding_arrow", "Blinding arrow", "blinding arrows", "usable", ""),
    "Arrow, Fire": ("fire_arrow", "Fire arrow", "fire arrows", "usable", ""),
    "Arrow, Frog-crotch": ("frog_crotch_arrow", "Frog-crotch arrow", "frog-crotch arrows", "", ""),
    "Arrow, Signal": ("signal_arrow", "Signal arrow", "signal arrows", "", ""),
    "Arrow, Smoking": ("smoking_arrow", "Smoking arrow", "smoking arrows", "usable", ""),
    "Sling bullet, Acid": ("acid_bullet", "Acid bullet", "acid bullets", "usable", ""),
    "Sling bullet, Flame": ("flame_bullet", "Flame bullet", "flame bullets", "usable", ""),
    "Sling bullet, Priest's": ("priests_bullet", "Priest's bullet", "priest's bullets", "usable", ""),
}

# Gear with a usage die (dnd/docs/_RulesExtra/adventuring.md).
GEAR_USAGE_DICE = {"Healer's kit": "d10", "Gear maintenance kit": "d8"}

# Existing ids used by loot tables and templates, kept stable.
GEAR_IDS = {"Hempen rope": "rope_hemp", "Tinderbox": "tinderbox", "Torch": "torch", "Manacles": "manacles"}


def clean(text: str) -> str:
    replacements = {"\u2212": "-", "\u2019": "'", "\u2018": "'", "\u201c": "", "\u201d": "", "\u2014": "-", "\u2013": "-"}
    for old, new in replacements.items():
        text = text.replace(old, new)
    text = re.sub(r"(, [^,.;:()]+), (and|or) ", r"\1 \2 ", text)  # house style: no Oxford comma
    return re.sub(r"\s+", " ", text).strip()


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", clean(text).lower().replace("'", "")).strip("_")


def armor_text(ac: str) -> str:
    return ac.replace("stealth disadv.", "disadvantage on Stealth checks").replace("Str ", "requires Str ").rstrip(".")



def weapon_notes(damage: str) -> str:
    """Damage and damage type only, e.g. '1d8 piercing, 150/600' -> '1d8 piercing'."""
    return re.sub(r", \d+/\d+", "", damage)


MEASURES = {"gallon", "mug", "hunk", "chunk", "loaf"}


def natural_name(name: str) -> str:
    """'Outfit, Entertainer's' -> "Entertainer's outfit"; 'Ale, mug' -> 'Mug of ale';
    'Cage, Small or Medium creature' -> 'Cage (small or medium creature)'."""
    if name.count(", ") != 1:
        return name
    head, qualifier = name.split(", ")
    if qualifier.lower() in MEASURES:
        return f"{qualifier.capitalize()} of {head.lower()}"
    if len(qualifier.split()) > 2:
        return f"{head} ({qualifier.lower()})"
    return f"{qualifier[0].upper()}{qualifier[1:]} {head.lower()}"


# Sheet descriptions that state the unit the price covers -> (name suffix, note phrase).
UNITS = {
    "price / ounce": ("1 oz", "the ounce"), "price / lb": ("1 lb", "the pound"), "1 lb.": ("1 lb", "the pound"),
    "20 lbs.": ("20 lb", "the 20-pound sack"), "1 sq. yard": ("1 sq. yard", "the square yard"),
}
# Food and spices are found in random amounts; the price stays per unit (see app/name_templates.py).
FOOD_AMOUNTS = {"1 lb": "1d4 lb", "1 oz": "1d8 oz", "per day": "for 1d6 days"}
CATEGORY_NOTES = {"gear": "Adventuring gear", "tool": "Tool or kit", "clothing": "Clothing", "food": "Food",
                  "spice": "Spice", "trade_goods": "Trade good"}


def gear_name(name: str, description: str, item_category: str) -> str:
    """Natural name plus the unit the price covers; food and spices get a dice amount, e.g. 'Barley (1d4 lb)'."""
    unit = UNITS[description][0] if description in UNITS else ""
    name = natural_name(name)
    if item_category in ("food", "spice"):
        name = name.replace("(per day)", f"({FOOD_AMOUNTS['per day']})")
        unit = FOOD_AMOUNTS.get(unit, unit)
    return f"{name} ({unit})" if unit else name


def gear_notes(item_category: str, sheet_category: str, description: str, price: float, price_note: str, weight: float) -> str:
    """The sheet description, or a short generated note when the sheet only gives a unit or nothing."""
    cost = f"{price:g} gp" if price >= 1 else f"{price * 10:g} sp" if price >= 0.1 else f"{price * 100:g} cp"
    if description in UNITS:
        return f"{CATEGORY_NOTES[item_category]}, sold by {UNITS[description][1]} ({cost})."
    if description and description != "-":
        return "; ".join(filter(None, [clean(description), price_note]))
    parts = [f"{CATEGORY_NOTES[item_category]} ({clean(sheet_category).lower()})", f"worth {cost}"]
    if weight:
        parts.append(f"weighs {weight:g} lb")
    return clean(", ".join(parts) + "." + (f" {price_note.capitalize()}." if price_note else ""))


def parse_price(text: str) -> tuple[float | None, str]:
    """Return (gp, note). Ranges use the low end; modifiers, rates and 'varies' return None."""
    text = clean(text).replace(",", "")
    if not text or re.search(r"^[+x]|%|per day|varies|see desc|/", text):
        return None, text
    amounts = re.findall(r"(\d+(?:\.\d+)?)\s*(pp|gp|ep|sp|cp)?", text)
    units = [unit for _, unit in amounts if unit]
    if not amounts or not units:
        return None, text
    value, unit = amounts[0]
    unit = unit or units[0]  # "10-100 gp": the low end shares the unit
    return round(float(value) * GP[unit], 4), (f"price {text}" if len(amounts) > 1 else "")


def parse_weight(text: str, default: float = 0) -> float:
    match = re.search(r"\d+(?:\.\d+)?", text or "")
    return float(match[0]) if match else default


def fetch_rows(url: str = SHEET_URL) -> list[dict]:
    with urllib.request.urlopen(url, timeout=30) as response:
        text = response.read().decode("utf-8")
    data = json.loads(text[text.index("{"): text.rindex("}") + 1])
    labels = [col["label"] for col in data["table"]["cols"]]
    rows = []
    for row in data["table"]["rows"]:
        values = {}
        for label, cell in zip(labels, row["c"]):
            if label:
                values[label] = "" if not cell or cell.get("v") is None else str(cell.get("f") or cell["v"])
        if values.get("Item"):
            rows.append(values)
    return rows


def item_row(**fields) -> dict:
    defaults = dict(plural="", rarity="standard", requires_attunement="false", equippable="false",
                    usable_by="any", tags="", notes="", usage_die="", flask="false")
    row = {**defaults, **fields}
    row["value_gp"] = f"{row['value_gp']:g}"
    row["weight_lb"] = f"{row['weight_lb']:g}"
    return row


def convert(rows: list[dict]) -> tuple[dict[str, list[dict]], list[str]]:
    """Sheet rows -> {file name: item rows}, plus a list of skipped items with reasons."""
    files: dict[str, list[dict]] = {}
    skipped: list[str] = []
    seen: set[str] = set()
    names: set[str] = set()

    def add(file: str, row: dict) -> None:
        if row["id"] in seen:
            skipped.append(f"{row['name']}: duplicate id {row['id']}")
            return
        if row["name"].lower() in names:
            skipped.append(f"{row['name']}: duplicate name")
            return
        seen.add(row["id"])
        names.add(row["name"].lower())
        files.setdefault(file, []).append(row)

    for r in rows:
        name, category = clean(r["Item"]), clean(r["Category"])
        price, price_note = parse_price(r.get("Price", ""))
        description = clean(r.get("Description", "")).strip("-").strip()

        if name in WEAPONS:
            id_, display, plural, subtype, damage, tags, weight = WEAPONS[name]
            add("weapons_armor.csv", item_row(
                id=id_, name=display, plural=plural, category="weapon", subtype=subtype, value_gp=price or 0,
                weight_lb=parse_weight(r.get("Weight"), weight), equippable="true", usable_by="humanoid;armed",
                tags=";".join(filter(None, ["weapon", tags])), notes=weapon_notes(damage)))
        elif name in ARMOR:
            id_, display, subtype, ac, weight = ARMOR[name]
            add("weapons_armor.csv", item_row(
                id=id_, name=display, category="armor", subtype=subtype, value_gp=price or 0,
                weight_lb=parse_weight(r.get("Weight"), weight), equippable="true", usable_by="humanoid;armed",
                tags=f"armor;{subtype}",
                notes=f"Shield, {armor_text(ac)}." if subtype == "shield" else f"{subtype.capitalize()} armor, {armor_text(ac)}."))
        elif name in AMMUNITION:
            id_, display, plural, tags, usage_die = AMMUNITION[name]
            note = f"Ammunition stack, usage die {usage_die} (Varlyn usage dice)." if usage_die else clean(description)
            add("ammunition.csv", item_row(
                id=id_, name=display, plural=plural, category="ammunition", subtype="ammunition",
                value_gp=price or 0, weight_lb=parse_weight(r.get("Weight")),
                tags=";".join(filter(None, ["ammunition", tags])), notes=note, usage_die=usage_die))
        elif category in SKIP_CATEGORIES:
            skipped.append(f"{name}: category {category} is not loot")
        elif category in GEAR:
            if price is None:
                skipped.append(f"{name}: no fixed price ({clean(r.get('Price', ''))})")
                continue
            file, item_category, tags = GEAR[category]
            weight = parse_weight(r.get("Weight"))
            notes = gear_notes(item_category, category, description, price, price_note, weight)
            add(file, item_row(
                id=GEAR_IDS.get(name, slug(name)),
                name=gear_name(name, description, item_category),
                category=item_category, usage_die=GEAR_USAGE_DICE.get(name, ""), subtype=slug(category),
                value_gp=price, weight_lb=parse_weight(r.get("Weight")), tags=";".join(tags), notes=notes))
        else:
            skipped.append(f"{name}: unknown category {category}")

    present = {clean(r["Item"]) for r in rows}
    for sheet_name in sorted((set(WEAPONS) | set(ARMOR) | set(AMMUNITION)) - present):
        skipped.append(f"{sheet_name}: expected in the sheet but missing")
    return files, skipped


# --- Varlyn rules pages: alchemical items, herbal remedies, poisons ---

TIERS = ("Lesser", "Greater", "Superior", "Supreme")
# Stable ids for items that loot tables reference.
RULE_IDS = {
    "Lesser potion of healing": "potion_healing",
    "Greater potion of healing": "potion_greater_healing",
    "Superior potion of healing": "potion_superior_healing",
    "Supreme potion of healing": "potion_supreme_healing",
}
POISON_TYPES = ("Contact", "Injury", "Ingested", "Inhaled")


def sentence_case(name: str) -> str:
    return name[:1].upper() + name[1:].lower()


def strip_html(text: str) -> str:
    return clean(html.unescape(re.sub(r"<[^>]+>", "", text)))


def rule_sections(markdown: str) -> list[tuple[str, str]]:
    """'-   #### Name' sections as (name, body)."""
    parts = re.split(r"^-   #### (.+)$", markdown, flags=re.M)
    return [(clean(parts[i]), parts[i + 1]) for i in range(1, len(parts), 2)]


def paragraphs(body: str, count: int = 1) -> str:
    """The first text paragraphs of a rules section (skipping price lines and tables)."""
    found = []
    for block in re.split(r"\n\s*\n", body):
        text = strip_html(block)
        if text and not text.startswith(("Price", "Can be purchased", "|", "<div", "#")):
            found.append(text)
            if len(found) == count:
                break
    return " ".join(found)


def first_paragraph(body: str) -> str:
    return paragraphs(body, 1)


def classify(text: str) -> tuple[str, list[str]]:
    low = text.lower()
    subtype = (
        "potion" if re.search(r"\bdrink|imbib|tonic|\btea\b|draught|potion|brew", low)
        else "bomb" if re.search(r"\bthrow|splash|shatter", low)
        else "salve" if re.search(r"salve|balm|\bapply|\brub", low)
        else "item"
    )
    tags = []
    if re.search(r"(regain|restore|recover|heal)s? [^.]*hit points|\bheals? ", low):
        tags += ["healing", "usable"]
    elif subtype == "bomb":
        tags.append("usable")
    return subtype, tags


def convert_rule_items(markdown: str, category: str) -> tuple[list[dict], list[str]]:
    rows, skipped = [], []
    for name, body in rule_sections(markdown):
        name = sentence_case(name)
        flask = "purchased in a" in body and "flask" in body.lower()
        description = paragraphs(body, 2)
        subtype, tags = classify(f"{name} {description}")
        base = dict(category=category, subtype=subtype, weight_lb=0.5 if subtype in ("potion", "bomb") else 0.1,
                    tags=";".join([category, *tags]), flask=str(flask).lower())
        header = re.search(r"^\s*\| Quality \| ([^|]+?) \|", body, re.M)
        effect_name = header[1].lower() if header else "effect"
        tiers = re.findall(r"^\s*\| (" + "|".join(TIERS) + r") \|(.*)\|\s*([\d,.]+\s*(?:gp|sp|cp))\s*$", body, re.M)
        if tiers:
            for tier, effect, cost in tiers:
                display = f"{tier} {name.lower()}"
                note = clean(f"{tier} quality, {effect_name} {strip_html(effect.split('|')[0])}. {description}")
                rows.append(item_row(id=RULE_IDS.get(display, slug(display)), name=display,
                                     value_gp=parse_price(cost)[0], notes=note, **base))
            continue
        price = re.search(r"Price:\s*([^,<\n]+)", body)
        value = parse_price(price[1])[0] if price else None
        if value is None:
            skipped.append(f"{name}: no price in the rules")
            continue
        rows.append(item_row(id=RULE_IDS.get(name, slug(name)), name=name, value_gp=value, notes=clean(description), **base))
    return rows, skipped


def convert_poisons(markdown: str) -> list[dict]:
    effects = {}
    for heading, body in rule_sections(markdown):
        base = re.sub(r"\s*\((?:" + "|".join(POISON_TYPES) + r")\)$", "", heading).lower()
        effects[clean(base)] = first_paragraph(body) if "DC" in first_paragraph(body) else strip_html(body)
    rows = []
    pattern = r"^\s*\| ([^|]+?) \| (" + "|".join(POISON_TYPES) + r") \| ([^|]+?) \|"
    for name, kind, cost in re.findall(pattern, markdown, re.M):
        name = clean(name)
        name = name[0].upper() + name[1:]
        effect = effects.get(name.lower(), "")
        rows.append(item_row(
            id=slug(name), name=name, plural=f"doses of {name.lower()}", category="poison",
            subtype=f"{kind.lower()}_poison", value_gp=parse_price(cost)[0] or 0, weight_lb=0,
            tags="poison;usable" if kind == "Injury" else "poison",
            notes=clean(f"{kind} poison. {effect}" if effect else f"{kind} poison.")))
    return rows


def read_rules(path: Path) -> str:
    return path.read_text().replace("\xa0", " ")  # the rules pages use non-breaking spaces in tables


def convert_rules(rules_dir: Path) -> tuple[dict[str, list[dict]], list[str]]:
    files, skipped = {}, []
    alchemical, s1 = convert_rule_items(read_rules(rules_dir / "alchemical.md"), "alchemical")
    herbal, s2 = convert_rule_items(read_rules(rules_dir / "herbal.md"), "herbal")
    taken = {r["id"] for r in alchemical + herbal}
    poisons = []
    for row in convert_poisons(read_rules(rules_dir / "poison.md")):
        if row["id"] in taken:
            skipped.append(f"{row['name']}: already imported as an alchemical or herbal item")
        else:
            poisons.append(row)
    files.update({"alchemical.csv": alchemical, "herbal.csv": herbal, "poisons.csv": poisons})
    return files, s1 + s2 + skipped


# Items live in data/items/<kind>/. Files from the dnd site (this sheet and the rules pages) start with dnd_,
# files from the loot generator sheets with import_ and custom ones with created_.
PATHS = {
    "ammunition.csv": "ammunition/dnd_equipment.csv", "adventuring_gear.csv": "gear/dnd_equipment.csv",
    "tools.csv": "tools/dnd_equipment.csv", "clothing.csv": "clothing/dnd_equipment.csv",
    "food_and_spices.csv": "food_and_spices/dnd_equipment.csv", "trade_goods.csv": "trade_goods/dnd_equipment.csv",
    "alchemical.csv": "alchemical/dnd_alchemical.csv", "herbal.csv": "herbal/dnd_herbal.csv",
    "poisons.csv": "poisons/dnd_poisons.csv",
}


def output_path(name: str, row: dict) -> str:
    if name == "weapons_armor.csv":
        return "weapons/dnd_equipment.csv" if row["category"] == "weapon" else "armor/dnd_equipment.csv"
    return PATHS[name]


def write(files: dict[str, list[dict]], data: Path = DATA, log: Callable[[str], None] = print,
          skills: list[str] = ()) -> None:
    outputs: dict[str, list[dict]] = {}
    for name, rows in files.items():
        for row in rows:
            outputs.setdefault(output_path(name, row), []).append(row)
    for path, rows in sorted(outputs.items()):
        out = io.StringIO()
        writer = csv.DictWriter(out, HEADER, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        (data / "items" / path).parent.mkdir(parents=True, exist_ok=True)
        (data / "items" / path).write_text(out.getvalue())
        log(f"{path}: {len(rows)} items")
    write_word_tables(data, log, skills)


WORD_TABLES = Path("word_tables") / "varlyn"
ON_THEIR_OWN = {"shield"}  # subtypes left out of their category's table ("Shield +1" is its own item)
NAME_GROUPS = {"varlyn_weapon_bow": ("weapon", r"bow$")}  # tables by name: bows and crossbows (no tag says so)


def write_word_tables(data: Path = DATA, log: Callable[[str], None] = print, skills: list[str] = ()) -> None:
    """One word table per kind of Varlyn item, for item names in data files ("[varlyn_weapon] +1"):
    varlyn_<category> and, for categories with several subtypes, varlyn_<category>_<subtype>. Each word is an
    item's name, with its value and notes. Plus varlyn_skill, the skills of the Varlyn skills page."""
    tables: dict[str, list[list]] = {"varlyn_skill": [[s, 1, "", "", ""] for s in skills]} if skills else {}
    subtypes: dict[str, dict[str, list[list]]] = {}
    for path in sorted((data / "items").rglob("dnd_*.csv")):
        for row in csv.DictReader(path.open(encoding="utf-8")):
            # Word notes are filled in like names, so brackets in the item's notes ("[hit die]") become parentheses.
            notes = row.get("notes", "").translate(str.maketrans("[]{}", "()()"))
            word = [row["name"], 1, row["value_gp"], "", notes]
            category, subtype = row["category"], row["subtype"]
            if subtype not in ON_THEIR_OWN:
                tables.setdefault(f"varlyn_{category}", []).append(word)
            subtypes.setdefault(category, {}).setdefault(subtype, []).append(word)
            for table_id, (group_category, pattern) in NAME_GROUPS.items():
                if category == group_category and re.search(pattern, row["name"].lower()):
                    tables.setdefault(table_id, []).append(word)
    for category, by_subtype in subtypes.items():
        for subtype, words in by_subtype.items():
            if len(by_subtype) > 1 and subtype != category:
                tables[f"varlyn_{category}_{subtype}"] = words
    folder = data / WORD_TABLES
    for old in folder.glob("*.csv"):
        old.unlink()
    folder.mkdir(parents=True, exist_ok=True)
    for table_id, words in sorted(tables.items()):
        with (folder / f"{table_id}.csv").open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(["text", "weight", "value_gp", "value_multiplier", "notes"])
            writer.writerows(words)
    log(f"{len(tables)} word tables in {WORD_TABLES}")


def download_rules(target: Path) -> Path:
    """The rules pages (and the skills page) from the dnd repo on GitHub, for imports without a local checkout."""
    target.mkdir(parents=True, exist_ok=True)
    for page, url in [*((p, f"{RULES_URL}/{p}") for p in RULES_PAGES), ("skills.md", SKILLS_URL)]:
        with urllib.request.urlopen(url, timeout=30) as response:
            (target / page).write_bytes(response.read())
    return target


def skill_names(markdown: str) -> list[str]:
    """Skills of the Varlyn skills page: the untrained, knowledge, practical and craft tabs, without traits and
    groups (a group is a choice of the skills under it) and without notes in parentheses."""
    parts = re.split(r'<div id="(\w+)" class="container tab-pane[^"]*">', markdown)
    names = []
    for tab, body in zip(parts[1::2], parts[2::2]):
        if tab not in SKILL_TABS:
            continue
        for summary in re.findall(r"<summary>(.*?)</summary>", body):
            if re.search(r"\((trait|group)\)", summary, re.IGNORECASE):
                continue
            name = strip_html(re.sub(r"\s*\([^)]*\)", "", summary)).strip(" *")
            if name and name not in names:
                names.append(name)
    return names


def read_skills(rules_dir: Path) -> list[str]:
    """The skills page next to the rules pages (downloaded) or in the dnd checkout's _RulesCharacter."""
    for path in (rules_dir / "skills.md", rules_dir.parent / "_RulesCharacter" / "skills.md"):
        if path.exists():
            return skill_names(path.read_text(encoding="utf-8"))
    return []


def run(data: Path = DATA, rules_dir: Path | None = RULES_DIR, log: Callable[[str], None] = print) -> None:
    """Import the equipment sheet and the rules pages into data/items/<kind>/dnd_*.csv.

    Without rules_dir, the rules pages are downloaded from GitHub.
    """
    files, skipped = convert(fetch_rows())
    with tempfile.TemporaryDirectory() as scratch:
        if rules_dir is None:
            rules_dir = download_rules(Path(scratch))
        skills = []
        if rules_dir.is_dir():
            rule_files, rule_skipped = convert_rules(rules_dir)
            files.update(rule_files)
            skipped += rule_skipped
            skills = read_skills(rules_dir)
        else:
            log(f"{rules_dir} not found: alchemical, herbal and poison files left unchanged")
        write(files, data, log, skills)
    log(f"skipped {len(skipped)}:")
    for line in skipped:
        log(f"  {line}")


def main() -> int:
    run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
