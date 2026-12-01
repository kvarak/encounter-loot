"""Validation issues and the creature/item compatibility rules.

The compatibility rules live here so the loaders (M2) and the loot engine (M3)
share one definition. They only ever produce warnings.
"""

from dataclasses import dataclass
from typing import Literal

from app.models import Creature, Item


@dataclass(frozen=True)
class ValidationIssue:
    level: Literal["error", "warning"]
    source: str
    message: str


# Item (category, subtype prefix) -> creature proficiency that covers it.
PROFICIENCY_FOR = {
    ("weapon", "simple"): "simple weapons",
    ("weapon", "martial"): "martial weapons",
    ("armor", "light"): "light armor",
    ("armor", "medium"): "medium armor",
    ("armor", "heavy"): "heavy armor",
    ("armor", "shield"): "shields",
}


def required_proficiency(item: Item) -> str | None:
    for (category, prefix), proficiency in PROFICIENCY_FOR.items():
        if item.category == category and item.subtype.startswith(prefix):
            return proficiency
    return None


def can_use(creature: Creature, item: Item) -> bool:
    if "any" in item.usable_by:
        return True
    return creature.creature_type in item.usable_by or any(tag in item.usable_by for tag in creature.tags)


def compatibility_warnings(creature: Creature, item: Item) -> list[str]:
    """Plain-language reasons why `creature` might not plausibly use `item`."""
    warnings = []

    if not can_use(creature, item):
        warnings.append(f"{creature.name} ({creature.creature_type}) is not in usable_by for {item.name}")

    proficiency = required_proficiency(item)
    if proficiency:
        known = {p.lower() for p in creature.proficiencies}
        if proficiency not in known and item.name.lower() not in known and item.plural.lower() not in known:
            warnings.append(f"{creature.name} lacks proficiency with {item.name} ({proficiency})")

    if item.requires_attunement:
        warnings.append(f"{item.name} requires attunement; check that {creature.name} can attune to it")

    return warnings
