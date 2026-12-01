"""Import the Varlyn equipment list (the Google Sheet behind dnd.rigo.nu/RulesEquipment/equipment.html)
into data/items/*.csv.

The sheet is the source for which items exist and what they cost. It has no weapon mechanics, so damage,
Varlyn category and properties come from WEAPONS below (taken from the Varlyn weapon rules).

Run: make import-equipment (re-run whenever the sheet changes; review the diff before committing).
"""

import csv
import io
import json
import re
import sys
import urllib.request
from pathlib import Path

SHEET_URL = (
    "https://docs.google.com/spreadsheets/d/1xUNZ5xcqvfepphKklfj4HQ3CbSyk342a3eIMTnSAKUY"
    "/gviz/tq?tqx=out:json&headers=1"
)
OUT = Path(__file__).resolve().parent.parent / "data" / "items"
HEADER = [
    "id", "name", "plural", "category", "subtype", "rarity", "value_gp", "weight_lb",
    "requires_attunement", "equippable", "usable_by", "tags", "notes",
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

# Ammunition: sheet name -> (id, display name, plural, tags, bundle size the sheet price covers)
AMMUNITION = {
    "Arrows": ("arrow", "Arrow", "arrows", "", 20),
    "Arrows, Blunt": ("blunt_arrow", "Blunt arrow", "blunt arrows", "", 20),
    "Blowgun needles": ("blowgun_needle", "Blowgun needle", "blowgun needles", "", 50),
    "Crossbow bolts": ("crossbow_bolt", "Crossbow bolt", "crossbow bolts", "", 20),
    "Sling bullets": ("sling_bullet", "Sling bullet", "sling bullets", "", 20),
    "Arrow, Blinding": ("blinding_arrow", "Blinding arrow", "blinding arrows", "usable", 1),
    "Arrow, Fire": ("fire_arrow", "Fire arrow", "fire arrows", "usable", 1),
    "Arrow, Frog-crotch": ("frog_crotch_arrow", "Frog-crotch arrow", "frog-crotch arrows", "", 1),
    "Arrow, Signal": ("signal_arrow", "Signal arrow", "signal arrows", "", 1),
    "Arrow, Smoking": ("smoking_arrow", "Smoking arrow", "smoking arrows", "usable", 1),
    "Sling bullet, Acid": ("acid_bullet", "Acid bullet", "acid bullets", "usable", 1),
    "Sling bullet, Flame": ("flame_bullet", "Flame bullet", "flame bullets", "usable", 1),
    "Sling bullet, Priest's": ("priests_bullet", "Priest's bullet", "priest's bullets", "usable", 1),
}

# Existing ids used by loot tables and templates, kept stable.
GEAR_IDS = {"Hempen rope": "rope_hemp", "Tinderbox": "tinderbox", "Torch": "torch", "Manacles": "manacles"}


def clean(text: str) -> str:
    replacements = {"\u2019": "'", "\u2018": "'", "\u201c": "", "\u201d": "", "\u2014": "-", "\u2013": "-"}
    for old, new in replacements.items():
        text = text.replace(old, new)
    return re.sub(r"\s+", " ", text).strip()


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", clean(text).lower().replace("'", "")).strip("_")


def short(text: str, limit: int = 80) -> str:
    text = clean(text)
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0].rstrip(" ,.;") + "..."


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


# Sheet descriptions that state the unit the price covers -> name suffix.
UNITS = {"price / ounce": "1 oz", "price / lb": "1 lb", "1 lb.": "1 lb", "20 lbs.": "20 lb", "1 sq. yard": "1 sq. yard"}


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
                    usable_by="any", tags="", notes="")
    row = {**defaults, **fields}
    row["value_gp"] = f"{row['value_gp']:g}"
    row["weight_lb"] = f"{row['weight_lb']:g}"
    return row


def convert(rows: list[dict]) -> tuple[dict[str, list[dict]], list[str]]:
    """Sheet rows -> {file name: item rows}, plus a list of skipped items with reasons."""
    files: dict[str, list[dict]] = {}
    skipped: list[str] = []
    seen: set[str] = set()

    def add(file: str, row: dict) -> None:
        if row["id"] in seen:
            skipped.append(f"{row['name']}: duplicate id {row['id']}")
            return
        seen.add(row["id"])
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
                tags=";".join(filter(None, ["weapon", tags])), notes=damage))
        elif name in ARMOR:
            id_, display, subtype, ac, weight = ARMOR[name]
            add("weapons_armor.csv", item_row(
                id=id_, name=display, category="armor", subtype=subtype, value_gp=price or 0,
                weight_lb=parse_weight(r.get("Weight"), weight), equippable="true", usable_by="humanoid;armed",
                tags=f"armor;{subtype}", notes=ac))
        elif name in AMMUNITION:
            id_, display, plural, tags, bundle = AMMUNITION[name]
            note = f"bundle of {bundle} costs {clean(r['Price'])}" if bundle > 1 else short(description)
            add("ammunition.csv", item_row(
                id=id_, name=display, plural=plural, category="ammunition", subtype="ammunition",
                value_gp=round((price or 0) / bundle, 4), weight_lb=0,
                tags=";".join(filter(None, ["ammunition", tags])), notes=note))
        elif category in SKIP_CATEGORIES:
            skipped.append(f"{name}: category {category} is not loot")
        elif category in GEAR:
            if price is None:
                skipped.append(f"{name}: no fixed price ({clean(r.get('Price', ''))})")
                continue
            file, item_category, tags = GEAR[category]
            notes = "; ".join(filter(None, [short(description), price_note]))
            add(file, item_row(
                id=GEAR_IDS.get(name, slug(name)),
                name=natural_name(name) + (f" ({UNITS[description]})" if description in UNITS else ""),
                category=item_category, subtype=slug(category),
                value_gp=price, weight_lb=parse_weight(r.get("Weight")), tags=";".join(tags), notes=notes))
        else:
            skipped.append(f"{name}: unknown category {category}")

    present = {clean(r["Item"]) for r in rows}
    for sheet_name in sorted((set(WEAPONS) | set(ARMOR) | set(AMMUNITION)) - present):
        skipped.append(f"{sheet_name}: expected in the sheet but missing")
    return files, skipped


def write(files: dict[str, list[dict]]) -> None:
    for name, rows in sorted(files.items()):
        out = io.StringIO()
        writer = csv.DictWriter(out, HEADER, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        (OUT / name).write_text(out.getvalue())
        print(f"{name}: {len(rows)} items")


def main() -> int:
    files, skipped = convert(fetch_rows())
    write(files)
    print(f"skipped {len(skipped)}:")
    for line in skipped:
        print(f"  {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
