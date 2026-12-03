"""Quick items: a handful of random magic or mundane items.

Magic items are any magic item, lasting or one use, picked like Robert's generator: first a kind (weapons, armor,
potions and so on) by MAGIC_KIND_WEIGHTS, then an item of that kind; mundane items come from a value band set by wealth, from
poor to rich, plus books and food, which anyone can have (ANY_WEALTH). Items are weighted by their variety (a template that rolls many names counts for
more than one fixed item). Mundane categories get a share by the square root of their size, so a
band full of poisons still gives varied results without a one-item category taking over. Both can
be limited to some kinds (item folders) and some origins (where the items come from, by file name).
"""

import random
from dataclasses import dataclass, field
from typing import Literal

from app.dice import weighted_choice
from app.items import describe_item
from app.models import Catalog, Item

Kind = Literal["magic", "mundane"]
WEALTH = ("poor", "modest", "average", "wealthy", "rich")
MAX_COUNT = 20
RETRIES = 10  # rolls to find a name that is not already in the batch

VALUE_BANDS = {  # inclusive gp range of the item's base value
    "poor": (0, 1),
    "modest": (0.5, 10),
    "average": (5, 50),
    "wealthy": (25, 250),
    "rich": (100, float("inf")),
}
NOT_MUNDANE = {"magic_item", "magic_consumable"}
ANY_WEALTH = {"books_and_letters", "food_and_spices"}  # kinds (item folders) found at every wealth, whatever their price
# How often each kind of magic item is rolled, whatever its number of items: copied from the Type table of Robert's
# Magic Items sheet (Items tab), which his generator rolls on first. Rods, staffs and wands share wondrous (17 + 8).
MAGIC_KIND_WEIGHTS = {"potions_and_consumables": 29, "wondrous": 25, "clothing": 16, "weapons": 12, "armor": 10,
                      "jewelry_and_art": 8}
LABELS = {"weapons_armor": "Weapons and armor", "trinkets_and_junk": "Trinkets and junk"}


# Where items come from, by file name prefix (first match wins, so Custom comes last): (prefix, id, label, description).
ORIGINS = [
    ("dnd_", "varlyn", "Varlyn", "Varlyn equipment sheet and the alchemical, herbal and poison rules pages on dnd.rigo.nu"),
    ("import_", "loot_sheets", "Loot sheets", "The loot generator sheets by Robertrigo: pocket loot, nonmagical loot, magic items, quirks and things of wonder"),
    ("created_open5e", "open5e", "Open5e", "Open5e: SRD 5.1 and 5.2, Level Up A5e, Vault of Magic, Black Flag, Tome of Heroes and Tal'Dorei"),
    ("created_fcg", "fcg", "FCG", "Fantasy Content Generator by Tom Gray: found loot and magic weapons"),
    ("", "custom", "Custom", "Items written for this app"),
]


@dataclass
class QuickOrigin:
    id: str
    label: str
    description: str


def origin_of(item: Item) -> str:
    return next(oid for prefix, oid, _, _ in ORIGINS if item.origin.startswith(prefix))


def quick_origins(catalog: Catalog) -> list[QuickOrigin]:
    """Origins that feed a generator, by label."""
    found = {origin_of(i) for i in catalog.items.values() if is_magic(i) or is_mundane(i)}
    origins = [QuickOrigin(oid, label, text) for _, oid, label, text in ORIGINS if oid in found]
    return sorted(origins, key=lambda o: o.label.lower())


@dataclass
class QuickSource:
    id: str  # kind folder under items/ (or file name without .csv)
    label: str
    kinds: list[str]  # generators it feeds: "magic" and/or "mundane"


def is_magic(item: Item) -> bool:
    """Lasting magic items and one-use ones (potions, scrolls); the Potions and consumables pill leaves the latter out."""
    return item.category in NOT_MUNDANE


def is_mundane(item: Item) -> bool:
    return item.category not in NOT_MUNDANE and "plot_item" not in item.tags


def quick_sources(catalog: Catalog) -> list[QuickSource]:
    """Kinds of items (folders) that feed a generator, by label."""
    kinds: dict[str, set[str]] = {}
    for item in catalog.items.values():
        for kind, eligible in (("magic", is_magic), ("mundane", is_mundane)):
            if eligible(item):
                kinds.setdefault(item.source, set()).add(kind)
    found = [QuickSource(s, LABELS.get(s, s.replace("_", " ").capitalize()), sorted(k)) for s, k in kinds.items()]
    return sorted(found, key=lambda s: s.label)


@dataclass
class QuickItem:
    text: str
    value_gp: float
    notes: str
    category: str
    effects: list[str] = field(default_factory=list)  # the item's whole effect table, if it has one


def describe_wealth(wealth: str) -> str:
    """Short hint shown under the mundane slider, e.g. "5 to 50 gp"."""
    low, high = VALUE_BANDS[wealth]
    return f"{low:g} gp and up" if high == float("inf") else f"{low:g} to {high:g} gp"


def generate(
    catalog: Catalog, rng: random.Random, kind: Kind, wealth: str, count: int, sources: set[str] | None = None,
    origins: set[str] | None = None,
) -> list[QuickItem]:
    """`sources` limits the kinds (item folders) and `origins` where items come from; None means all."""
    pick = _magic_by_kind if kind == "magic" else _mundane
    candidates = [i for i in catalog.items.values()
                  if (sources is None or i.source in sources) and (origins is None or origin_of(i) in origins)]
    results: list[QuickItem] = []
    for _ in range(count):
        # Templates roll a new item every time, so only the same name counts as a repeat.
        for _ in range(RETRIES):
            item = pick(candidates, rng, wealth, catalog.pick_weight)
            if item is None:
                return results
            quick = _quick(item, catalog, rng)
            if quick.text not in {r.text for r in results}:
                break
        results.append(quick)
    return results


def _magic_by_kind(candidates: list[Item], rng: random.Random, wealth: str, weight=lambda item: 1) -> Item | None:
    """A kind first by MAGIC_KIND_WEIGHTS (other kinds count as the lightest), then a magic item of it by variety;
    wealth does not matter for magic items."""
    by_kind: dict[str, list[Item]] = {}
    for item in _sorted(i for i in candidates if is_magic(i)):
        by_kind.setdefault(item.source, []).append(item)
    if not by_kind:
        return None
    lightest = min(MAGIC_KIND_WEIGHTS.values())
    kind = weighted_choice(sorted(by_kind), rng, weight=lambda k: MAGIC_KIND_WEIGHTS.get(k, lightest))
    return weighted_choice(by_kind[kind], rng, weight=weight)


def _mundane(candidates: list[Item], rng: random.Random, wealth: str, weight=lambda item: 1) -> Item | None:
    low, high = VALUE_BANDS[wealth]
    pool = _sorted(i for i in candidates if is_mundane(i) and (low <= i.value_gp <= high or i.source in ANY_WEALTH))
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
    described = describe_item(item, catalog, rng)
    return QuickItem(described.text, described.value_gp, described.notes, item.category, described.effects)


def _sorted(items) -> list[Item]:
    return sorted(items, key=lambda i: i.id)  # reproducible rolls with a seeded rng
