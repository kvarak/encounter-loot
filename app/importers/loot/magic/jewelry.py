"""Magic jewelry, like Robert's jewelery(): gems and stones, neckwear, rings and other jewelry, where "Jewelery" in a
name becomes a rolled kind of jewelry ("Jewelery of Refreshment" -> "Anklet of Refreshment")."""

from app.importers.loot.context import Sheets
from app.importers.loot.magic.types import Group, TypeSpec, appearance, same, table_bases, type_tables

STORED = ("stored in a {[containerHardDesc] box;{;[clothingGenericDesc]} [_w_Color] [clothDesc] piece of cloth;"
          "{;[clothingGenericDesc]} {[_w_Color] [clothDesc];leather} pouch}")
GEM = ("{;an uncut; a cracked; a low quality cut;a masterfully cut;a round smooth;fake} {[jeweleryHighValueGem];"
       "[jeweleryGem]}, {set in a {;[jeweleryDesc] }{[metal];[idolMaterial]} [jeweleryType]{; [jeweleryB]};" + STORED + "}.")
STONE = ("{{;[jeweleryDesc];polished;irregular} {glass;[idolMaterial];[jeweleryGem]} bead;{;small;smooth;heavy} {piece of "
         "{white;black;gray;pink} granite;stone}{; [genericB]}}{.;, " + STORED + ".}")
NECKWEAR = ("{;[jeweleryDesc] }{[metal];[idolMaterial]} {amulet;ankh;brooch;choker;locket;medal;medallion;necklace;"
            "pendant;talisman}{; [jeweleryB]}.")
RING = "{[jeweleryDesc] {[metal];[idolMaterial]} ring{; [jeweleryB]};{;[jeweleryDesc]} [jeweleryRing]}."


def _gem_looks(name: str) -> str:
    return appearance(GEM if "Gem" in name else STONE)


def _jewelry_looks(kind: str) -> str:
    return appearance(f"[jeweleryDesc] {{[metal];[idolMaterial]}} {kind.lower()}{{; [jeweleryB]}}.")


JEWELRY = TypeSpec("jewelry", "Type", "Jewelery", {
    "gemsstones": ("gems_and_stones", Group(["Gems & Stones"], power_looks=_gem_looks)),
    "neckwear": ("neckwear", Group(["Neckwear"], power_looks=same(NECKWEAR))),
    "ring": ("ring", Group(["Ring (1d1000)"], power_looks=same(RING))),
    "otherjewelery": ("other", Group(["Other Jewelery"], table_bases("Type", _jewelry_looks, having="Amulet"))),
})


def jewelry_tables(sheets: Sheets, tab: str) -> list[list]:
    return type_tables(sheets, tab, JEWELRY)
