"""Magic clothing, like Robert's clothing(): a belt, cloak, footwear, handgear, headgear or robe, whose look comes
from the rolled kind of it (a baldric, a poncho, sandals...)."""

from app.importers.loot.context import Sheets
from app.importers.loot.magic.types import Base, Group, TypeSpec, appearance, table_bases, type_tables

MADE_OF = "{{;;[_w_Color] }[clothDesc];[leatherDesc] leather;{[_w_AnimalLarge];[_w_AnimalSmall]} fur}"
BELTS = {
    "Sash": "A {;[clothingGenericDesc]} [_w_Color] [clothDesc] sash{;; [clothingB]}.",
    "": "A {;[clothingGenericDesc];[leatherDesc]} @KIND{;; [clothingB]}, fastened with a {;[metalDesc]} "
        "{[metal];[metal];[idolMaterial]} buckle{; [metalB]}.",
}
CLOAKS = {
    "Cape": "A {;[clothingGenericDesc]} " + MADE_OF + " cape{;; [cloakB]}. It is of hip length{;, has an attached hood} "
            "and fastens at the neck with a {clasp;button;cord}.",
    "Poncho": "A {;[clothingGenericDesc]} [_w_Color] [clothDesc] poncho{;; [clothingB]}.",
    "": "A {;[clothingGenericDesc]} " + MADE_OF + " cloak{;; [cloakB]}. It fastens at the neck with a {clasp;button;cord} "
        "and is of {knee;mid-calf;ankle;ankle} length. {;The cloak has an attached hood. }{;;;It can be {clasped;buttoned} "
        "down the front, with slits for the hands to pass through.}",
}
FOOTWEAR = {
    **dict.fromkeys(("Moccasins", "Sandals", "Shoes"),
                    "A pair of {;[clothingGenericDesc]} {;[leatherDesc]} @KIND{;; [clothingB]}."),
    "": "A pair of {;[clothingGenericDesc]} {;[bootDesc]} boots{;; [clothingB]}.",
}
HANDGEAR = {
    "Bracers": "A pair of {{;[jeweleryDesc];[metalDesc]} [metal] bracers{;; [jeweleryB]};[leatherDesc] leather "
               "bracers{;; [clothingB]}}",
    "Gauntlets": "A {pair of;single} {{;[metalDesc]} [metal] gauntlet {;; [metalB]};[leatherDesc] metal reinforced "
                 "leather gauntlets{;; [clothingB]}}",
    "": "A pair of {;[clothingGenericDesc]} {{;;[_w_Color] }[clothDesc];[leatherDesc] leather} gloves{;; [clothingB]}.",
}
GARMENT = "{;[clothingGenericDesc] }{[clothDesc];[_w_Color] [clothDesc];[leatherDesc] leather} @KIND{;; [clothingB]}"
OUTFIT = "{;[clothingGenericDesc]} [_w_Color] [clothDesc] [outfitDesc] outfit{;; [clothingB]}"


def _kind(texts: dict[str, str]):
    """Look of a kind of clothing: its own text, or the default ("") with the kind filled in."""
    return lambda kind: appearance(texts.get(kind, texts[""]).replace("@KIND", kind.lower()))


def _robes(sheets: Sheets, tab: str) -> list[Base]:
    """His three equal choices: an outfit, a top (both from the tab) or a generic outfit."""
    outfits = table_bases("Outfit", _kind({"": GARMENT}), described=False)(sheets, tab)
    tops = table_bases("Top", _kind({"": GARMENT}), described=False)(sheets, tab)
    generic = [Base("Outfit", 1, sheets.convert(appearance(OUTFIT), "loot", "Tables"))]
    shares = [(bases, sum(b.weight for b in bases)) for bases in (outfits, tops, generic) if bases]
    return [Base(b.name, max(1, round(b.weight * 1200 / total)), b.notes) for bases, total in shares for b in bases]


CLOTHING = TypeSpec("clothing", "Clothing", "", {
    "belt": ("belt", Group(["Belt"], table_bases("Belts", _kind(BELTS), described=False))),
    "cloak": ("cloak", Group(["Cloak"], table_bases("Cloaks", _kind(CLOAKS), described=False))),
    "footwear": ("footwear", Group(["Footwear"], table_bases("Footwear", _kind(FOOTWEAR), described=False))),
    "handgear": ("handgear", Group(["Handgear"], table_bases("Handgear", _kind(HANDGEAR), described=False))),
    "headgear": ("headgear", Group(["Headgear"], table_bases("Headgear", appearance, described=False))),
    "robesandclothes": ("robes_and_clothes", Group(["Robes and clothes"], _robes)),
})


def clothing_tables(sheets: Sheets, tab: str) -> list[list]:
    return type_tables(sheets, tab, CLOTHING)
