"""Quick items: a handful of random magic or mundane items, without an encounter.

Wealth runs from poor to rich. For magic items it shifts the rarity weights; for
mundane items it picks a value band. Mundane picks choose a category first, so a
band full of poisons or gear still gives varied results. Both can be limited to
some item files (sources).
"""

import random
from dataclasses import dataclass
from typing import Literal

from app.dice import weighted_choice
from app.loot_engine import describe_item
from app.models import Catalog, Item

Kind = Literal["magic", "mundane"]
WEALTH = ("poor", "modest", "average", "wealthy", "rich")
MAX_COUNT = 20
RETRIES = 5  # attempts to avoid repeating an item within one batch

RARITY_WEIGHTS = {
    "poor": {"common": 85, "uncommon": 15},
    "modest": {"common": 55, "uncommon": 40, "rare": 5},
    "average": {"common": 25, "uncommon": 55, "rare": 17, "very_rare": 3},
    "wealthy": {"common": 10, "uncommon": 45, "rare": 35, "very_rare": 10},
    "rich": {"uncommon": 25, "rare": 45, "very_rare": 30},
}
VALUE_BANDS = {  # inclusive gp range of the item's base value
    "poor": (0, 1),
    "modest": (0.5, 10),
    "average": (5, 50),
    "wealthy": (25, 250),
    "rich": (100, float("inf")),
}
NOT_MUNDANE = {"magic_item", "magic_consumable"}
LABELS = {"weapons_armor": "Weapons and armor"}


@dataclass
class QuickSource:
    id: str  # item file name without .csv
    label: str
    kinds: list[str]  # generators it feeds: "magic" and/or "mundane"


def is_magic(item: Item) -> bool:
    return item.category == "magic_item"


def is_mundane(item: Item) -> bool:
    return item.category not in NOT_MUNDANE and "plot_item" not in item.tags


def quick_sources(catalog: Catalog) -> list[QuickSource]:
    """Item files that feed a generator: magic sources first, then by label."""
    kinds: dict[str, set[str]] = {}
    for item in catalog.items.values():
        for kind, eligible in (("magic", is_magic), ("mundane", is_mundane)):
            if eligible(item):
                kinds.setdefault(item.source, set()).add(kind)
    found = [QuickSource(s, LABELS.get(s, s.replace("_", " ").capitalize()), sorted(k)) for s, k in kinds.items()]
    return sorted(found, key=lambda s: ("magic" not in s.kinds, s.label))


@dataclass
class QuickItem:
    text: str
    value_gp: float
    notes: str
    category: str
    rarity: str


def describe_wealth(kind: Kind, wealth: str) -> str:
    """Short hint shown under the slider, e.g. "mostly uncommon" or "5 to 50 gp"."""
    if kind == "magic":
        weights = RARITY_WEIGHTS[wealth]
        top = max(weights, key=weights.get)
        return f"mostly {top.replace('_', ' ')}"
    low, high = VALUE_BANDS[wealth]
    return f"{low:g} gp and up" if high == float("inf") else f"{low:g} to {high:g} gp"


def generate(
    catalog: Catalog, rng: random.Random, kind: Kind, wealth: str, count: int, sources: set[str] | None = None
) -> list[QuickItem]:
    """`sources` limits the item files to pick from; None means all."""
    pick = _magic if kind == "magic" else _mundane
    candidates = [i for i in catalog.items.values() if sources is None or i.source in sources]
    items: list[Item] = []
    for _ in range(count):
        for _ in range(RETRIES):
            item = pick(candidates, rng, wealth)
            if item is None or item not in items:
                break
        if item:
            items.append(item)
    return [_quick(item, catalog, rng) for item in items]


def _magic(candidates: list[Item], rng: random.Random, wealth: str) -> Item | None:
    pools = {r: _sorted(i for i in candidates if is_magic(i) and i.rarity == r)
             for r in RARITY_WEIGHTS[wealth]}
    rarities = [r for r in pools if pools[r]]
    if not rarities:
        return None
    rarity = weighted_choice(rarities, rng, weight=RARITY_WEIGHTS[wealth].get)
    return rng.choice(pools[rarity])


def _mundane(candidates: list[Item], rng: random.Random, wealth: str) -> Item | None:
    low, high = VALUE_BANDS[wealth]
    pool = _sorted(i for i in candidates if is_mundane(i) and low <= i.value_gp <= high)
    if not pool:
        return None
    category = rng.choice(sorted({i.category for i in pool}))
    return rng.choice([i for i in pool if i.category == category])


def _quick(item: Item, catalog: Catalog, rng: random.Random) -> QuickItem:
    described = describe_item(item, 1, catalog, rng)
    return QuickItem(described.text, described.value_gp, described.notes, item.category, item.rarity)


def _sorted(items) -> list[Item]:
    return sorted(items, key=lambda i: i.id)  # reproducible rolls with a seeded rng
