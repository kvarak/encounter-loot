"""The extras of a magic item (quirk, power, curse...), like his quirk()."""

from app.importers.loot.common import key
from app.importers.loot.context import Sheets


# The magic sheet's Extra table names quirk tables; these notes chain them the way the sheet means:
# a sacrifice comes with how often, a corruption with what sets it off and what it does.
ROLL_TWICE = "roll twice"


EXTRA_NOTES = {
    "quirk": "Quirk: [Quirk].",
    "intermittentuse": "Limited use: [Intermittent Use]",
    "requiressacrifice": "Requires [Sacrifice] [Intervall].",
    "bonuspower": "Bonus power: [Bonus power]",
    "corruption": "Corruption, [Corruption] [Corruption effects]",
    "curse": "Curse: [Curse]",
    "rolltwice": ROLL_TWICE,
}


# Robert's generator (quirk() in its Apps Script) differs from the sheet's Extra table here: corruption 3 and curse 2
# in 100, and weapons, wands and staffs have 2 in 100 of being intelligent (taken from None).
EXTRA_ODDS = {"corruption": 3, "curse": 2}


INTELLIGENT_TABS = {"weapon", "rod_staff_wand"}


INTELLIGENT_ODDS = 2


# An intelligent item also gets one more extra (his quirk(itemType, 60)); its tables are on the quirk sheet's Subtables.
INTELLIGENT = ("Intelligent item: INT {4-20}, WIS {4-20}, CHA {4-20}. [Communication] Hearing and normal vision out "
               "to {30;60;90;120} feet. [Characteristics] [Purpose]")


TYPE_QUIRKS = {  # magic sheet tab -> its "type specific" quirk tables in the quirk sheet
    "armor": "{[Armor Extra];[Armor Extra];[Shield Extra]}",
    "weapon": "{[Weapon Quirk All];[Weapon Quirk All];[Metal weapon quirks];[Ranged weapon quirks]}",
    "rod_staff_wand": "{[StaffQuirk];[WandQuirk]}",
}


def extra_table(sheets: Sheets, slug: str) -> str:
    """The magic sheet's Extra table for one kind of item, as notes-only words; returns its id."""
    extra = sheets.find("magic", "Items", "Extra")
    if extra is None:
        return ""
    type_quirks = TYPE_QUIRKS.get(slug, "")
    rows = []
    for entry in extra.entries:
        note = EXTRA_NOTES.get(key(entry.text), "")
        if key(entry.text) == "typespecifictable":
            note = f"Quirk: {type_quirks}." if type_quirks else ""
        weight = EXTRA_ODDS.get(key(entry.text), max(1, entry.weight))
        if key(entry.text) == "none" and slug in INTELLIGENT_TABS:
            weight -= INTELLIGENT_ODDS
        rows.append(["", weight, "", "", sheets.convert(note, "quirk", "Start") if note else ""])
    table_id = f"magic_extra_{slug}"
    once = [r for r in rows if r[4] != ROLL_TWICE]
    sheets.word_tables[f"{table_id}_once"] = once
    if slug in INTELLIGENT_TABS:
        sheets.word_tables[f"{table_id}_power"] = [r for r in once if r[4]]  # an extra, never None
        rows.append(["", INTELLIGENT_ODDS, "", "",
                     f"[{table_id}_power] " + sheets.convert(INTELLIGENT, "quirk", "Subtables")])
    twice = f"[{table_id}_once] [{table_id}_once]"
    sheets.word_tables[table_id] = [r if r[4] != ROLL_TWICE else ["", r[1], "", "", twice] for r in rows]
    return table_id
