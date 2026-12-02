"""Quick items: a handful of random magic or mundane items, without an encounter.

Wealth runs from poor to rich. For magic items it shifts the rarity weights; for
mundane items it picks a value band. Items are weighted by their variety (a
template that rolls many names counts for more than one fixed item). Mundane
categories get a share by the square root of their size, so a band full of
poisons still gives varied results without a one-item category taking over.
Both can be limited to some item files (sources).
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
RARITIES = ("common", "uncommon", "rare", "very_rare", "legendary")
SMALL_POOL = 10  # a rarity with under a tenth of the variety of the rarity below is rolled with it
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
            item = pick(candidates, rng, wealth, catalog.pick_weight)
            if item is None or item not in items:
                break
        if item:
            items.append(item)
    return [_quick(item, catalog, rng) for item in items]


def _magic(candidates: list[Item], rng: random.Random, wealth: str, weight=lambda item: 1) -> Item | None:
    """A rarity by the wealth's weights, then an item by variety.

    A rarity with far less variety than the one below it (two fixed very rare items next to many
    rare templates) is rolled together with that one, so each of its items is not picked half the time.
    """
    pools: list[tuple[int, list[Item]]] = []  # (rarity weight, items), lowest rarity first
    for rarity in RARITIES:
        share = RARITY_WEIGHTS[wealth].get(rarity, 0)
        items = _sorted(i for i in candidates if is_magic(i) and i.rarity == rarity)
        if not share or not items:
            continue
        if pools and sum(map(weight, items)) * SMALL_POOL < sum(map(weight, pools[-1][1])):
            pools[-1] = (pools[-1][0] + share, pools[-1][1] + items)
        else:
            pools.append((share, items))
    if not pools:
        return None
    _, items = weighted_choice(pools, rng, weight=lambda pool: pool[0])
    return weighted_choice(items, rng, weight=weight)


def _mundane(candidates: list[Item], rng: random.Random, wealth: str, weight=lambda item: 1) -> Item | None:
    low, high = VALUE_BANDS[wealth]
    pool = _sorted(i for i in candidates if is_mundane(i) and low <= i.value_gp <= high)
    if not pool:
        return None
    by_category: dict[str, list[Item]] = {}
    for item in pool:
        by_category.setdefault(item.category, []).append(item)
    categories = sorted(by_category)
    share = {c: round(100 * sum(weight(i) for i in by_category[c]) ** 0.5) for c in categories}
    category = weighted_choice(categories, rng, weight=share.get)
    return weighted_choice(by_category[category], rng, weight=weight)


def _quick(item: Item, catalog: Catalog, rng: random.Random) -> QuickItem:
    described = describe_item(item, 1, catalog, rng)
    return QuickItem(described.text, described.value_gp, described.notes, item.category, item.rarity)


def _sorted(items) -> list[Item]:
    return sorted(items, key=lambda i: i.id)  # reproducible rolls with a seeded rng
