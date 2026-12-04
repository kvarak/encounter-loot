"""One generated item as shown: placeholders and dice rolled, a usage die for stacks and kits, a flask for potions."""

import math
import random
import re
from dataclasses import dataclass, field

from app.dice import weighted_choice
from app.models import AVERAGE_USES, FLASKS, USAGE_DICE, Catalog, Item
from app.name_templates import effect_list, fill


POTION = re.compile(r"\b([Pp])otion\b")


@dataclass
class ItemDescription:
    text: str  # e.g. "Silvered longsword of embers" or "Arrows (usage die d8)"
    value_gp: float
    notes: str
    effects: list[str] = field(default_factory=list)  # the item's whole effect table, if it has one
    spells: list[str] = field(default_factory=list)  # spells rolled into its name or notes
    flask: bool = False  # came in a flask, so it is not one use


def describe_item(item: Item, catalog: Catalog, rng: random.Random, max_value: float = math.inf) -> ItemDescription:
    """`max_value`: a flask only if it costs at most this (the wealth band of mundane picks)."""
    # Whether a potion comes in a flask is rolled first, so its look can be one a flask holds (a liquid).
    in_flask = rng.randrange(100) < catalog.weights.flask_chance
    filled = fill(item, catalog, rng, "flask" if in_flask else "")
    text, value = filled.name, filled.value_gp
    notes, flask = filled.notes, False
    if in_flask and (item.flask or POTION.search(text)) and (die := _flask_die(catalog, rng, value, max_value)):
        # Varlyn flasks: a potion in a flask with a flask die instead of one dose; the price grows with the die.
        uses, cost = FLASKS[die]
        value *= cost
        text, flask = _flask_name(text, die), True
        notes = "\n".join(filter(None, [notes, f"A flask, about {uses} uses: roll the flask die at each drink; on a 1 "
                                                "or 2 the die gets one size smaller."]))
    if item.usage_die:
        # Stacks and kits: the price buys a full usage die; a smaller die is worth fewer uses (Varlyn usage dice).
        die = rng.choice(USAGE_DICE[: USAGE_DICE.index(item.usage_die) + 1])
        value = value * AVERAGE_USES[die] / AVERAGE_USES[item.usage_die]
        text = f"{text} (usage die {die})"
    effects_id = item.effects or filled.effects
    effects = effect_list(effects_id, catalog, rng) if effects_id else []
    return ItemDescription(text, round(value, 2), notes, effects, filled.spells, flask)


def _flask_die(catalog: Catalog, rng: random.Random, value: float, max_value: float) -> str | None:
    weights = catalog.weights
    dice = [d for d in weights.flask_dice if d in FLASKS and value * FLASKS[d][1] <= max_value]
    return weighted_choice(dice, rng, weight=weights.flask_dice.get) if dice else None


def _flask_name(name: str, die: str) -> str:
    """"Lesser potion of healing" -> "Lesser flask (d8) of healing"; "Antitoxin" -> "Flask (d8) of antitoxin"."""
    if POTION.search(name):
        return POTION.sub(lambda m: f"{'F' if m.group(1) == 'P' else 'f'}lask ({die})", name, count=1)
    return f"Flask ({die}) of {name[:1].lower()}{name[1:]}"
