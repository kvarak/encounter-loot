"""Magic rods, staffs and wands, like Robert's rods(): each with his look, and wands with his charges."""

from app.importers.loot.context import Sheets
from app.importers.loot.magic.types import Base, Group, TypeSpec, appearance, type_tables

ROD = ("{[jeweleryDesc] [metal] scepter{; [jeweleryB]};[metalDesc] {metal;bone;[metal]} cylinder{; [genericB]}, "
       "{4;5;6}0 cm long}.{; It can function as a magic {plus}mace.}")
STAFF = ("Staff has a {;[genericDesc]} {[idolMaterial];[metal];wooden;{;gnarled} wooden} base, {16-21}0 centimeters long, "
         "[weaponHaftedB]. The top has been crafted into a [staffTop] made of {[metal];[idolMaterial];the same material "
         "as the rest of the staff}, and decorated with [staffTopdescription]")
WAND = "[jeweleryDesc] wand made from [wandMaterial]{, with [wandDecorated];}."
CHARGES = ("A wand has 7 charges that are used to power it. It regains 1d6+1 expended charges daily at dawn. If you expend "
           "the wand's last charge, roll a d20. On a 1, the wand crumbles into ashes (or something else appropriate) and "
           "is destroyed.")

RODS = TypeSpec("rods", "Type", "", {
    "rod": ("rod", Group(["Rod"], [Base("Rod", 1, appearance(ROD))])),
    "staff": ("staff", Group(["Staffs"], [Base("Staff", 1, appearance(STAFF))])),
    "wand": ("wand", Group(["Wands"], [Base("Wand", 1, appearance(WAND))], extra=CHARGES)),
})


def rod_tables(sheets: Sheets, tab: str) -> list[list]:
    return type_tables(sheets, tab, RODS)
