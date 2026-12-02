"""One generated item as shown: placeholders and dice rolled, a usage die for stacks and kits."""

import random
from dataclasses import dataclass, field

from app.models import AVERAGE_USES, USAGE_DICE, Catalog, Item
from app.name_templates import effect_list, fill


@dataclass
class ItemDescription:
    text: str  # e.g. "Silvered longsword of embers" or "Arrows (usage die d8)"
    value_gp: float
    notes: str
    effects: list[str] = field(default_factory=list)  # the item's whole effect table, if it has one


def describe_item(item: Item, catalog: Catalog, rng: random.Random) -> ItemDescription:
    filled = fill(item, catalog, rng)
    text, value = filled.name, filled.value_gp
    if item.usage_die:
        # Stacks and kits: the price buys a full usage die; a smaller die is worth fewer uses (Varlyn usage dice).
        die = rng.choice(USAGE_DICE[: USAGE_DICE.index(item.usage_die) + 1])
        value = value * AVERAGE_USES[die] / AVERAGE_USES[item.usage_die]
        text = f"{text} (usage die {die})"
    effects = effect_list(item.effects, catalog, rng) if item.effects else []
    return ItemDescription(text, round(value, 2), filled.notes, effects)
