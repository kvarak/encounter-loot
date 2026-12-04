"""Single-use magic items, like Robert's singleuse(): a subtype by the Single-use tab's "Item" table, then an item of
it. Candles become the rolled candle variant ("Vision Candle" -> "Vision Torch"), potions take a form (a potion, a
ceramic tile, a holy wafer...) from his "Form of generic item" table, and each comes with his look and storage texts."""

import re

from app.importers.loot.context import Sheets
from app.importers.loot.magic.types import Base, Group, TypeSpec, appearance, same, table_bases, type_tables

BOX_PAPER_POUCH = ("[containerHardDesc] box;folded {piece of paper;leaf;{;[clothingGenericDesc]} [_w_Color] [clothDesc] "
                   "piece of cloth};{;[clothingGenericDesc]} {[_w_Color] [clothDesc];leather} pouch")
JAR_TUBE = ("{;[containerDesc] }{glass;clay;[metal]} jar;{;[metalDesc]} {[metal];[metal];[idolMaterial]} tube sealed with "
            "{wax;a {cork;[metal];[idolMaterial]}} stopper")
LIQUID_STORAGE = "{;[containerDesc]} {glass;clay} flask;{;[containerDesc]} glass vial;{;[containerDesc]} [potionStorage]"
LIQUID = ("a [_q_liquidTexture] {colorless;[_w_Color]} @KIND, with [_q_liquidAppearance]. It smells {;;faintly;strongly} "
          "[_w_Smell] and has a {sweet;salty;spicy;sour;[_w_Smell]} taste. The vial {is unlabeled.;has a label showing "
          "[_q_liquidLabel]}")
# Potion form -> (what it looks like, where it is stored), from his singleuse().
FORMS = {
    "ceramic": ("{;[genericDesc]} {white;[_w_Color]} ceramic {stick;tile}{; depicting [idolMotive]; [genericB]}. Inscribed "
                "with magic which is instantly released when snapped or broken.",
                BOX_PAPER_POUCH + ";{leather cord;string} that goes through a drilled hole in the item and used as a "
                "necklace;pocket"),
    "food": ("{infused [food];a large edible gelatin ball;a juicy bug or grub (eat whole or just suck out guts)}. It takes "
             "1d6+1 minutes until the magic starts to take effect.",
             "{;[containerDesc] }{glass;clay;[metal]} jar;[containerHardDesc] box;folded leaf;{;[clothingGenericDesc]} "
             "leather bag"),
    "holy wafer": ("a thin wafer stamped with the holy symbol of [deity]. Magic effects start at the end of your next "
                   "turn.", BOX_PAPER_POUCH),
    "infused": ("{infused [foodFruit];{2-10} small, colorful pills infused with the potion}. It takes 1d6+1 rounds until "
                "the magic starts to take effect.",
                "{;[containerDesc]} {glass;clay;[metal]} jar;loose in pocket, bag or backpack;folded {leaf;"
                "{;[clothingGenericDesc]} [_w_Color] [clothDesc] piece of cloth};{;[clothingGenericDesc]} "
                "{[_w_Color] [clothDesc];leather} pouch"),
    "perfume": ("a tiny amount of liquid in a {;[containerDesc]} {glass;[metal]} vial, topped with a device that "
                "atomizes the perfume into a fine mist. Magic effects start at the end of your next turn. Contains "
                "enough for {2-8} uses. The liquid has no effect if drunk, nor does a regular potion if used in this "
                "device.", LIQUID_STORAGE),
    "potion": (LIQUID.replace("@KIND", "potion"), LIQUID_STORAGE),
    "powder": ("{white;[_w_Color]} powder that {takes immediate effect when snorted;needs to be mixed with tobacco and "
               "smoked. It takes 1d6+1 rounds until the magic starts to take effect}.", BOX_PAPER_POUCH + ";" + JAR_TUBE),
    "powdered form": ("{white;[_w_Color]} {{opaque;transluscent} crystals;powder} that need to be dissolved in a liquid "
                      "and drunk within 5 minutes.", BOX_PAPER_POUCH + ";" + JAR_TUBE),
    "skull": ("a tiny animal skull, inscribed with magic which is instantly released when skull is crushed.",
              BOX_PAPER_POUCH),
    "spice": ("infused [foodHerbs]. This usually requires some preparation before use and then it takes 1d6+1 minutes "
              "until the magic starts to take effect.", BOX_PAPER_POUCH + ";" + JAR_TUBE),
    "syrup": (LIQUID.replace("@KIND", "syrup") + " This takes 1d4 round to drink, but takes effect directly after it is "
              "consumed.", "{;[containerDesc]} clay {flask;jar;jug};{;[containerDesc]} glass {bottle;flask;jar}"),
    "wine": ("[foodBeverage]. It has been infused with magic, granting it magic powers. {A mouthful is enough, but only "
             "has effect on a person once per day. This will last for {5-20} sips;There is an entire pint here, and it "
             "needs to be completely finished before any magic happens;There is only enough for a sip, but furtunately "
             "that is enough}. The container {is unlabeled.;has a label showing [_q_liquidLabel]}",
             "{;[containerDesc]} clay {flask;jar;jug};{;[containerDesc]} glass {bottle;flask;jar};wine skin"),
}
FORMS["salt crystals"] = FORMS["powdered form"]
# Forms a flask can hold: not perfume (no effect when drunk) nor wine (its text gives a set amount, a sip or a pint).
LIQUID_FORMS = {"potion", "syrup"}
FORMS["tea"] = FORMS["spice"]
STORED = " Stored in a {@STORAGE}.{;; If a liquid, it contains several uses and counts as a d{4;6;8;10;12} flask.}"
# Candle variant -> what it looks like.
CANDLE_LOOKS = {
    "candle": "A {white;[_w_Color]} {stearine;tallow;wax} candle{; [genericB]}{;, infused with scent of "
              "{[foodFruit];[foodHerbs];fragrance;[_w_Smell]}}.",
    "campfire oil": "Stored in a {;[containerDesc] }{glass;clay;[metal]} {flask;jar}.",
    "lamp oil": "Stored in a {;[containerDesc] }{glass;clay;[metal]} {flask;jar}.",
    "torch": "",
}
CANDLE_OTHER = ("Stored in a {{;[containerDesc] }{glass;clay;[metal]} jar;{;[metalDesc]} {[metal];[metal];[idolMaterial]} "
                "tube sealed with {wax;a {cork;[metal];[idolMaterial]} stopper};[containerHardDesc] box;folded {piece of "
                "paper;leaf;{;[clothingGenericDesc]} [_w_Color] [clothDesc] piece of cloth};{;[clothingGenericDesc]} "
                "{[_w_Color] [clothDesc];leather} pouch}.")
OIL_LIQUID = ("The liquid smells [_w_Smell] and is stored in a {;[containerDesc] }{glass;clay;[metal]} {flask;jar;vial}."
              "{; It is contains several uses and counts as a d{4;6;8;10;12} flask.}")
OIL_JAR = "Stored in a {;[containerDesc] }{glass;clay;[metal]} jar, this item smells [_w_Smell]."
OTHER_LOOKS = f"Stored in a {{{BOX_PAPER_POUCH}}}."
POWDER_LOOKS = ("a very fine dust resembling {ash;[_w_Color] colored sand;powdered [idolMaterial];sand}. Stored in a "
                "{{;[containerDesc] }{glass;clay;[metal]} jar;{;[metalDesc]} {[metal];[metal];[idolMaterial]} tube "
                "sealed with {wax;a {cork;[metal];[idolMaterial]} stopper};[containerHardDesc] box;"
                "{;[clothingGenericDesc]} [_w_Color] [clothDesc] piece of cloth;{;[clothingGenericDesc]} "
                "{[_w_Color] [clothDesc];leather} pouch}. This container contains enough dust for {5-12} uses.")
SCROLL_LOOKS = ("The scroll is written on {;[genericDesc]} [textBookPages] and {rolled up. It is tied together with "
                "{[_w_Color] [clothDesc] cord;leather cord;string}.;stored in a [containerHardDesc] scroll case.}"
                "{;; The scroll is [scrollExtra].}")
BOOK_LOOKS = ("A {;thin;thick;heavy;palm-sized} book with [textBookPages] pages that are [textBookBinding], and covers "
              "of [textBookCover].{; In addition, the [textBookB].}")


def _form_looks(form: str) -> str:
    looks, storage = FORMS.get(form, ("", BOX_PAPER_POUCH))
    return appearance(looks + STORED.replace("@STORAGE", storage))


def _candle_looks(variant: str) -> str:
    return appearance(CANDLE_LOOKS.get(variant, CANDLE_OTHER))


def _oil_looks(name: str) -> str:
    liquid = any(word in name for word in ("Oil", "Perfume", "Ink", "Liquor"))
    return appearance(OIL_LIQUID if liquid else OIL_JAR)


def _scroll_looks(name: str) -> str:
    return appearance(SCROLL_LOOKS if "Scroll" in name else BOOK_LOOKS)


# Potion names keep their name: the form only brings its look. Candle names take the rolled variant.
SINGLE_USE = TypeSpec("single_use", "Item", "Candle", {
    "candle": ("candle", Group(["Candle"], table_bases("Candle variant", _candle_looks))),
    "potion": ("potion", Group(["Potion"], table_bases("Form of generic item", _form_looks, described=False),
                               in_flask=lambda form: form.lower() in LIQUID_FORMS)),
    "oil": ("oil", Group(["Oils, salves and liquids"], [Base("Oil", 1)], power_looks=_oil_looks)),
    # A "Potion of ..." in his Other table looks like a potion (and can come in a flask like one).
    "other": ("other", Group(["Other"], [Base("Other", 1)],
                             power_looks=lambda name: _form_looks("potion") if re.search(r"\bpotion\b", name, re.I)
                             else appearance(OTHER_LOOKS))),
    "powder": ("powder", Group(["Powder"], [Base("Powder", 1)], power_looks=same(POWDER_LOOKS))),
    "scrollsandbooks": ("scrolls_and_books", Group(["Scrolls and Books"], [Base("Scroll", 1)], power_looks=_scroll_looks)),
})


def single_use_tables(sheets: Sheets, tab: str) -> list[list]:
    """Words for magic_single_use_any, one per entry of his Item table."""
    return type_tables(sheets, tab, SINGLE_USE)
