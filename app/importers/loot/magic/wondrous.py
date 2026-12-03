"""Wondrous magic items, like Robert's wondrous(): "Light" in a name becomes a candle, candle holder, lantern or torch,
"Instrument" a rolled instrument, and each item has his look for its kind (books, containers, umbrellas), or else a
random other thing ([other])."""

from app.importers.loot.context import Sheets
from app.importers.loot.magic.types import Base, Group, TypeSpec, appearance, same, type_tables

OTHER = "[other]"
BOOK = ("{{;thin;thick;heavy;palm-sized} book with [textBookPages] pages that are [textBookBinding], and covers of "
        "[textBookCover]{; In addition, the [textBookB]};[textWritingSurface] [textWritingStorage]{;. The [textB]}}.")
LIQUID = "{;[containerDesc] }[containerLiquid]"
BAG = "{small {;[containerSoftDesc]} [clothDesc] bag;{;[containerSoftDesc];[leatherDesc]} leather pouch}{; [clothingB]}"
PACK = ("{[containerHardDesc] [containerHard];{;[containerSoftDesc] }{;[clothDesc];[leatherDesc] leather} "
        "[containerSoft]{; [clothingB]}}")
BUCKET = "{;[genericDesc]} [containerHardDesc] bucket"
SCENT = "{[foodFruit];[foodHerbs];fragrance;[_w_Smell]}"
LIGHTS = [
    Base("Candle", 1, appearance("A {white;[_w_Color]} {stearine;tallow;wax} candle{; [genericB]}{;;, infused with scent "
                                 f"of {SCENT}}}. A candle sheds bright light in a 5-foot radius and dim light for an "
                                 "additional 5 feet. This candle is enchanted to last for years.")),
    Base("Candle holder", 1, appearance("A {;[jeweleryDesc] }[metal] {{3-5}-candle candelabra;candle holder}"
                                        "{; [genericB]}, which imparts its magic to any candle placed in it, as well as "
                                        "making candles burn without being spent. A candle sheds bright light in a "
                                        "5-foot radius and dim light for an additional 5 feet.")),
    Base("Lantern", 1, appearance("A {;[jeweleryDesc] }[metal] lantern{; [genericB]}. It casts bright light in a 30-foot "
                                  "radius and dim light for an additional 30 feet. Once lit, it burns for 6 hours on a "
                                  "flask (1 pint) of oil. {;;;This is a hooded lantern, so as an action, you can lower "
                                  "the hood, reducing the light to dim light in a 5-foot radius.;This is a bullseye "
                                  "lantern, that casts bright light in a 60-foot cone and dim light for an additional "
                                  "60 feet.}")),
    Base("Torch", 1, appearance("A torch provides bright light in a 20-foot radius and dim light for an additional 20 "
                                "feet. This torch is enchanted to last for years, making it reusable{;, as well as "
                                f"being scented with {SCENT} smell}}.")),
]
UMBRELLA = ("An umbrella made from {a batwing-like membrane;mammal-skin leather;reptile or fish skin leather;lacquered "
            "paper;silk;thin wooden slats;a giant mushroom cap;mushroom leather;woven grass or plant fibre;transparent bug "
            "wings} with a {lacquered bamboo;carved wood;carved bone;horn;tooth or tusk;{ornamental ;}[_i_metal]} handle"
            "{;; that has a concealed {compartment for {drugs;a potion;scroll};one shot compact dart gun;detachable "
            "{dagger;rapier;club;20 foot cable;tiny lamp;lock pick set;holy symbol;tiny spyglass}};that doubles as a "
            "flute}.")


def _container_looks(name: str) -> str:
    for words, look in ((("Bottle", "Flask", "Jug"), LIQUID), (("Bag", "Pouch"), BAG), (("Pack",), PACK),
                        (("Bucket",), BUCKET)):
        if any(word in name for word in words):
            return appearance(look)
    return appearance(OTHER)


def _personal_looks(name: str) -> str:
    return "\n".join([UMBRELLA, appearance(OTHER)]) if "Umbrella" in name else appearance(OTHER)


def _instrument(sheets: Sheets, tab: str) -> list[Base]:
    table = sheets.resolver.find("miscInstrument", "loot", "Tables")
    return [Base(name[:1].upper() + name[1:], e.weight,
                 sheets.convert(appearance("{;[genericDesc] }" + name + "{; [jeweleryB]}"), "loot", "Tables"))
            for e in (table.entries if table else []) if (name := sheets.convert(e.text, table.sheet, table.tab))]


WONDROUS = TypeSpec("wondrous", "Wondrous item", "", {
    "animalrelated": ("animal_related", Group(["Animal Related"], power_looks=same(OTHER))),
    "bookswriting": ("books_and_writing", Group(["Books & Writing"], power_looks=same(BOOK))),
    "container": ("container", Group(["Container"], power_looks=_container_looks)),
    "household": ("household", Group(["Household"], power_looks=same(OTHER))),
    "lightmirrors": ("light_and_mirrors", Group(["Light & MIrrors"], LIGHTS, power_looks=same(OTHER), token="Light")),
    "music": ("music", Group(["Music"], _instrument, token="Instrument")),
    "personaleffects": ("personal_items", Group(["Personal Items"], power_looks=_personal_looks)),
    "transport": ("transport", Group(["Transport"], power_looks=same(OTHER))),
    "wierd": ("weird", Group(["Wierd"], power_looks=same(OTHER))),
})


def wondrous_tables(sheets: Sheets, tab: str) -> list[list]:
    return type_tables(sheets, tab, WONDROUS)
