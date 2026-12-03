"""Magic armor and shields, like Robert's armor(): a subtype by the Armor tab's "Armor" table, then a power from the
subtype's power lists, with "Armor" in the power's name replaced by the armor ("Armor of Mist" -> "Chain Mail of
Mist"); shields keep their names. Each comes with his appearance text."""

from app.importers.loot.context import Sheets
from app.importers.loot.magic.types import Base, Group, TypeSpec, type_tables

LIGHT, MEDIUM, HEAVY = (["All Armors", f"{weight} Armors"] for weight in ("Light", "Medium", "Heavy"))
METAL_LOOKS = "{;[metalDesc] }[metal] @W {;; [metalB]}"
CLOTHING_TEXT = ("An article of clothing, that functions as an armor. If it grants AC bonus, it is not cumulative with "
                 "other armor.")


def _looks(template: str):
    def looks(sheets: Sheets, base: str) -> str:
        return "Appearance: " + sheets.convert(template.replace("@W", base.lower()), "loot", "Tables") + "."
    return looks


# Armor type table entry -> (group, base armor and its look), from his armor().
GROUPS = {
    "paddedarmor": ("padded", ("Padded Armor", LIGHT, "[clothingGenericDesc] padded armor {;; [clothingB]}")),
    "leather": ("leather", ("Leather Armor", [*LIGHT, "Leather Armors"],
                            "{[clothingGenericDesc];[leatherDesc]} leather armor {;; [clothingB]}")),
    "studdedleather": ("studded_leather", ("Studded Leather", [*LIGHT, "Studded Leather Armors"],
                                           "{[clothingGenericDesc];[leatherDesc]} leather armor {;; [clothingB]}")),
    "hide": ("hide", ("Hide Armor", [*MEDIUM, "Hide Armors"], "[clothingGenericDesc] hide armor {;; [clothingB]}")),
    "chainshirt": ("chain_shirt", ("Chain Shirt", [*MEDIUM, "Chain Shirt Armors"], METAL_LOOKS)),
    "scalemail": ("scale_mail", ("Scale Mail", [*MEDIUM, "Scale Mail Armors"], METAL_LOOKS)),
    "breastplate": ("breastplate", ("Breastplate", [*MEDIUM, "Breastplate Armors"], METAL_LOOKS)),
    "halfplate": ("half_plate", ("Half Plate", [*MEDIUM, "Halfplate Armors"], METAL_LOOKS)),
    "ringmail": ("ring_mail", ("Ring Mail", HEAVY, METAL_LOOKS)),
    "chainmail": ("chain_mail", ("Chain Mail", [*HEAVY, "Chain Mail Armors"], METAL_LOOKS)),
    "splint": ("splint", ("Splint Mail", HEAVY, METAL_LOOKS)),
    "plate": ("plate", ("Plate Armor", [*HEAVY, "Plate Mail Armors"], METAL_LOOKS)),
}


def _groups() -> dict[str, tuple[str, Group]]:
    groups = {}
    for entry, (name, (base, powers, looks)) in GROUPS.items():
        groups[entry] = (name, Group(powers, [Base(base, 1)], _looks(looks)))
    groups["shield"] = ("shield", Group(["Shields"], [Base("Shield", 1)], _looks("[shieldA] {wooden;[metal]} shield{; [shieldB]}")))
    groups["other"] = ("other", Group(parts={
        "clothing": (1, Group(LIGHT, ("loot", "cloth"), _looks("[_w_Color] {;[clothingGenericDesc]} [clothDesc] @W{;; [clothingB]}"),
                              CLOTHING_TEXT)),
        "leather": (1, Group(LIGHT, ("loot", "leather"),
                             _looks("{;[clothingGenericDesc];[leatherDesc]} leather @W{;; [clothingB]}"), CLOTHING_TEXT)),
        "cloak": (1, Group(LIGHT, [Base(name, 1) for name in ("Cloak", "Cape", "Coat")],
                           _looks("{;[clothingGenericDesc] }{[_w_Color] [clothDesc];[leatherDesc] leather;"
                                  "{[_w_AnimalLarge];[_w_AnimalSmall]} fur} @W{;; [cloakB]}. It is of "
                                  "{hip;knee;mid-calf;ankle;ankle} length"), CLOTHING_TEXT)),
        "barding": (1, Group(parts={weight.lower(): (1, Group(powers, [Base("Barding", 1)],
                                                             extra=f"This is a {weight.lower()} barding for a mount."))
                                    for weight, powers in (("Light", LIGHT), ("Medium", MEDIUM), ("Heavy", HEAVY))})),
    }))
    return groups


ARMOR = TypeSpec("armor", "Armor", "Armor", _groups())


def armor_tables(sheets: Sheets, tab: str) -> list[list]:
    """Words for magic_armor_any, one per entry of his Armor table."""
    return type_tables(sheets, tab, ARMOR)
