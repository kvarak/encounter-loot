"""Magic weapons, like Robert's weapon(): a group by the Weapon tab's "Weapon Type" table, a weapon from the group's
list and a power from the group's power lists, with "Weapon" in the power's name replaced by the weapon."""

from app.importers.loot.context import Sheets
from app.importers.loot.magic.types import Base, Group, TypeSpec, type_tables

# Group -> power lists (table headers on the Weapon tab).
WEAPON_POWERS = {
    "bludgeoning": ["All Weapons", "Melee Weapon", "Bludgeoning melee weapon"],
    "piercing": ["All Weapons", "Melee Weapon", "Piercing melee weapon"],
    "piercing_blade": ["All Weapons", "Melee Weapon", "Piercing melee weapon", "Blade"],
    "slashing": ["All Weapons", "Melee Weapon", "Slashing melee weapon"],
    "slashing_blade": ["All Weapons", "Melee Weapon", "Slashing melee weapon", "Slashing Sword"],
    "ranged": ["All Weapons", "Ranged Weapon"],
    "bow": ["All Weapons", "Ranged Weapon", "Piercing ranged weapon", "Bow"],
    "crossbow": ["All Weapons", "Ranged Weapon", "Piercing ranged weapon", "Crossbow"],
    "thrown": ["All Weapons", "Ranged Weapon", "Ammo / Thrown"],
    "ammunition": ["All Weapons", "Ranged Weapon", "Ammo / Thrown"],
    "other_weapon": ["All Weapons", "Melee Weapon", "Bludgeoning melee weapon"],
}


# What each weapon looks like (his extraInfo), @W being the weapon in lowercase.
WEAPON_LOOKS = {
    "bludgeoning": "{;[metalDesc]} {;[metal];[idolMaterial]} @W{;; [weaponHaftedB]}",
    "piercing": "{;[metalDesc]} {;[metal];[metal];[idolMaterial]} @W{;; [weaponHaftedB]}",
    "slashing": "{;[metalDesc]} {;[metal];[metal];[idolMaterial]} @W{;; [weaponHaftedB]}",
    "piercing_blade": "{[metalDesc];[metal];[metalDesc] [metal]} @W{;; [weaponSwordB]}",
    "slashing_blade": "{[metalDesc];[metal];[metalDesc] [metal]} @W{;; [weaponSwordB]}",
    "ranged": "[genericDesc] @W{;; [weaponB]}",
    "bow": "[genericDesc] @W{;; [weaponB]}",
    "crossbow": "[genericDesc] @W{;; [weaponB]}",
    "thrown": "{[metalDesc];[metal];[metalDesc] [metal]} @W{; [genericB]}",
}


SPECIAL_LOOKS = {
    "sling": "{;a[clothingGenericDesc];[leatherDesc]} sling {;; [weaponB]}",
    "sling bullet": "{a single @SB{; in a {;[clothingGenericDesc]} [_w_Color] [clothDesc] pouch};a single @SB, wrapped in a "
                    "piece of {;[clothingGenericDesc]} [_w_Color] [clothDesc] cloth;a {;[clothingGenericDesc]} [_w_Color] "
                    "[clothDesc] pouch contaning {2-19} ordinary sling{bullet;stone}s and one @SB;a {small "
                    "{;[containerSoftDesc]} [clothDesc] bag;{;[containerSoftDesc];[leatherDesc]} leather pouch}{; "
                    "[clothingB]} from which the first {2-10} stones or bullets taken out are magic}",
}


SLING_BULLET = "{;[metalDesc]} magic {[metal];[idolMaterial]} sling stone"


AMMO_LOOKS = ("{a single @A{;, stored in a [containerHardDesc] box};a single @A, wrapped in a piece of "
              "{;[clothingGenericDesc]} [_w_Color] [clothDesc] cloth;a quiver with {2-19} ordinary @Ws and one @A}")


AMMO_ONE = "{;[genericDesc]} magic @W{; [weaponFiredB]}"


# His four "other weapons", with his texts; armor and handgear deal one of three kinds of damage.
WEAPON_DAMAGE = ("{deals 1d{4;6} magic bludgeoning damage.;{can extend a spike when making a fist;are basically spiked "
                 "knuckles} dealing 1d{4;6} magic piercing damage.;can extend {slashing claws from the fingers;a slashing "
                 "blade from the back of the hand}, dealing 1d{4;6} magic slashing damage.}")


OTHER_WEAPONS = [
    *[(armor, 25 / 4, f"A {{plus}}{armor.lower()} with reinforced gauntlets that {WEAPON_DAMAGE} Any AC bonuses are also "
       "applied to the gauntlet attack and damage. The armor can be enhanted with spells as any other weapon.")
      for armor in ("Leather armor", "Studded leather armor", "Half plate armor", "Plate armor")],
    ("Gauntlets", 25 / 2, "A {pair of;single} {{;[metalDesc]} [metal] gauntlet {;; [metalB]};[leatherDesc] metal "
     f"reinforced leather gauntlets{{;; [clothingB]}}}} that {WEAPON_DAMAGE} Can be enhanted with spells as any other "
     "weapon."),
    ("Gloves", 25 / 2, "A pair of {;[clothingGenericDesc]} {{;;[_w_Color] }[clothDesc];[leatherDesc] leather} "
     f"gloves{{;; [clothingB]}}, that {WEAPON_DAMAGE} Can be enhanted with spells as any other weapon."),
    ("Ring", 25, "This ring, also called ring of mighty fists, makes your fists function as magic weapons. They can "
     "also be enhanted with spells as a weapon. Appearance: {[jeweleryDesc] {[metal];[idolMaterial]} ring{; "
     "[jeweleryB]};{;[jeweleryDesc]} [jeweleryRing]}."),
    ("Horseshoes", 25, "These four [metal] horseshoes are affixed like normal horseshoes. While worn, they grant their "
     "magic to the horse when attacking with its hooves. They can also be enhanted with spells as a weapon."),
]


def weapon_tables(sheets: Sheets, tab: str) -> list[list]:
    """Words for magic_weapon_any, one per group of his Weapon Type table."""
    return type_tables(sheets, tab, WEAPONS)


def weapon_looks(sheets: Sheets, group: str, weapon: str) -> str:
    """What a weapon looks like, as Robert's generator describes it."""
    name = weapon.lower()
    if group == "ammunition":
        looks = SPECIAL_LOOKS["sling bullet"].replace("@SB", SLING_BULLET) if name == "sling bullet" else \
            AMMO_LOOKS.replace("@Ws", f"{name}s").replace("@A", AMMO_ONE.replace("@W", name))
    else:
        looks = SPECIAL_LOOKS.get(name) or WEAPON_LOOKS[group].replace("@W", name)
    return "Appearance: " + sheets.convert(looks, "loot", "Tables") + "."


def _group(name: str) -> Group:
    if name == "other_weapon":
        return Group(WEAPON_POWERS[name], [Base(n, max(1, round(4 * w)), text) for n, w, text in OTHER_WEAPONS])
    return Group(WEAPON_POWERS[name], name.replace("_", " ").title(), lambda sheets, weapon: weapon_looks(sheets, name, weapon))


WEAPONS = TypeSpec(
    "weapon", "Weapon Type", "Weapon",
    {name.replace("_", ""): (name, _group(name)) for name in WEAPON_POWERS},
    specific={"specificweapon": "Specific"},
)
