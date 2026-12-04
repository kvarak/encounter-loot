"""Quick items: a handful of random magic or mundane items.

Magic items are any magic item, lasting or one use, picked like Robert's generator: first a kind (weapons, armor,
potions and so on) by its weight, then an item of that kind; mundane items come from a value band set by wealth, from
poor to rich, plus kinds anyone can have (books, food). The weights, bands and the weight of each origin are set in
data/weights.toml. Items are weighted by their variety (a template that rolls many names counts for
more than one fixed item). Mundane categories get a share by the square root of their size, so a
band full of poisons still gives varied results without a one-item category taking over. Both can
be limited to some kinds (item folders) and some origins (where the items come from, by file name).
"""

import math
import random
from dataclasses import dataclass, field
from typing import Literal

from app.dice import weighted_choice
from app.items import describe_item
from app.models import Catalog, Item
from app.name_templates import MAX_POSSIBILITIES, possibilities
from app.weights import Weights

Kind = Literal["magic", "mundane"]
MAX_COUNT = 20
RETRIES = 10  # rolls to find a name that is not already in the batch

NOT_MUNDANE = {"magic_item", "magic_consumable"}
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
    unpriced: bool = False  # its worth depends on too much to name (books and letters): "value varies"
    spells: list[str] = field(default_factory=list)  # spells rolled into it, linked to the dnd site
    flask: bool = False  # a potion that came in a flask: not one use


def describe_wealth(wealth: str, weights: Weights) -> str:
    """Short hint shown under the mundane slider, e.g. "5 to 50 gp"."""
    low, high = weights.wealth[wealth]
    return f"{low:g} gp and up" if high == float("inf") else f"{low:g} to {high:g} gp"


def generate(
    catalog: Catalog, rng: random.Random, kind: Kind, wealth: str, count: int, sources: set[str] | None = None,
    origins: set[str] | None = None,
) -> list[QuickItem]:
    """`sources` limits the kinds (item folders) and `origins` where items come from; None means all."""
    weights, weight = catalog.weights, _item_weight(catalog)
    candidates = _candidates(catalog, sources, origins)
    results: list[QuickItem] = []
    for _ in range(count):
        # Templates roll a new item every time, so only the same name counts as a repeat.
        for _ in range(RETRIES):
            item = (_magic_by_kind(candidates, rng, weights, weight) if kind == "magic"
                    else _mundane(candidates, rng, weights, wealth, weight))
            if item is None:
                return results
            quick = _quick(item, catalog, rng, weights.wealth[wealth][1] if kind == "mundane" else math.inf)
            if quick.text not in {r.text for r in results}:
                break
        results.append(quick)
    return results


def _item_weight(catalog: Catalog):
    def weight(item: Item) -> int:  # its variety times its origin's percent
        return catalog.pick_weight(item) * catalog.weights.origin(origin_of(item))
    return weight


def _candidates(catalog: Catalog, sources: set[str] | None, origins: set[str] | None) -> list[Item]:
    weights = catalog.weights
    return [i for i in catalog.items.values()
            if (sources is None or i.source in sources) and (origins is None or origin_of(i) in origins)
            and weights.origin(origin_of(i)) > 0]


@dataclass
class Possibilities:
    magic: int
    mundane: int
    # An item reached MAX_POSSIBILITIES, so the true number is higher.
    magic_capped: bool = False
    mundane_capped: bool = False


def count_possibilities(catalog: Catalog, wealth: str, sources: set[str] | None = None,
                        origins: set[str] | None = None) -> Possibilities:
    """How many different items the generators can make with these pills and this wealth (names only: flasks,
    usage dice and notes not counted)."""
    if not catalog.possibilities:
        catalog.possibilities = {i.id: possibilities(i, catalog) for i in catalog.items.values()}
    weights, (low, high) = catalog.weights, catalog.weights.wealth[wealth]
    counted = Possibilities(0, 0)
    for item in _candidates(catalog, sources, origins):
        count = catalog.possibilities.get(item.id, 1)
        if is_magic(item) and weights.magic_kinds.get(item.source, weights.other_magic_kinds) > 0:
            counted.magic += count
            counted.magic_capped |= count >= MAX_POSSIBILITIES
        elif is_mundane(item) and (low <= item.value_gp <= high or item.source in weights.any_wealth):
            counted.mundane += count
            counted.mundane_capped |= count >= MAX_POSSIBILITIES
    return counted


Groups = dict[str, tuple[int, list[Item]]]  # group -> (its weight, its items)


def _magic_groups(candidates: list[Item], weights: Weights) -> Groups:
    """Magic items by kind, each kind with its weight; wealth does not matter for magic items."""
    by_kind: dict[str, list[Item]] = {}
    for item in _sorted(i for i in candidates if is_magic(i)):
        by_kind.setdefault(item.source, []).append(item)
    kinds = {k: (weights.magic_kinds.get(k, weights.other_magic_kinds), items) for k, items in by_kind.items()}
    return {k: group for k, group in sorted(kinds.items()) if group[0] > 0}


def _mundane_groups(candidates: list[Item], weights: Weights, wealth: str, weight) -> Groups:
    """Mundane items of the wealth band by category, each with a share by the square root of its size."""
    low, high = weights.wealth[wealth]
    by_category: dict[str, list[Item]] = {}
    for item in _sorted(i for i in candidates
                        if is_mundane(i) and (low <= i.value_gp <= high or i.source in weights.any_wealth)):
        by_category.setdefault(item.category, []).append(item)
    return {c: (round(100 * sum(weight(i) for i in items) ** 0.5), items) for c, items in sorted(by_category.items())}


def _pick(groups: Groups, rng: random.Random, weight) -> Item | None:
    if not groups:
        return None
    group = weighted_choice(list(groups), rng, weight=lambda g: groups[g][0])
    return weighted_choice(groups[group][1], rng, weight=weight)


def _magic_by_kind(candidates: list[Item], rng: random.Random, weights: Weights, weight) -> Item | None:
    """A kind first by its weight, then a magic item of it by `weight`."""
    return _pick(_magic_groups(candidates, weights), rng, weight)


def _mundane(candidates: list[Item], rng: random.Random, weights: Weights, wealth: str, weight) -> Item | None:
    return _pick(_mundane_groups(candidates, weights, wealth, weight), rng, weight)


@dataclass
class Stats:
    """What the generators can make with some pills and a wealth, and the chances of each kind and source."""
    possibilities: Possibilities
    magic_kinds: list[tuple[str, float]]  # (label, percent), most likely first
    magic_origins: list[tuple[str, float]]
    mundane_categories: list[tuple[str, float]]
    mundane_origins: list[tuple[str, float]]


def stats(catalog: Catalog, wealth: str, sources: set[str] | None = None, origins: set[str] | None = None) -> Stats:
    weights, weight = catalog.weights, _item_weight(catalog)
    candidates = _candidates(catalog, sources, origins)
    magic = _magic_groups(candidates, weights)
    mundane = _mundane_groups(candidates, weights, wealth, weight)
    return Stats(count_possibilities(catalog, wealth, sources, origins),
                 _group_chances(magic, _kind_label), _origin_chances(magic, weight),
                 _group_chances(mundane, lambda c: c.replace("_", " ").capitalize()), _origin_chances(mundane, weight))


def _kind_label(kind: str) -> str:
    return LABELS.get(kind, kind.replace("_", " ").capitalize())


def _group_chances(groups: Groups, label) -> list[tuple[str, float]]:
    total = sum(w for w, _ in groups.values())
    return sorted(((label(g), 100 * w / total) for g, (w, _) in groups.items()), key=lambda c: -c[1])


def _origin_chances(groups: Groups, weight) -> list[tuple[str, float]]:
    """Each origin's share of the picks: its share of each group's items times the group's chance."""
    total = sum(w for w, _ in groups.values())
    shares: dict[str, float] = {}
    for group_weight, items in groups.values():
        items_total = sum(weight(i) for i in items)
        for item in items:
            origin = origin_of(item)
            shares[origin] = shares.get(origin, 0) + 100 * group_weight / total * weight(item) / items_total
    labels = {oid: label for _, oid, label, _ in ORIGINS}
    return sorted(((labels[o], p) for o, p in shares.items()), key=lambda c: -c[1])


def _quick(item: Item, catalog: Catalog, rng: random.Random, max_value: float) -> QuickItem:
    described = describe_item(item, catalog, rng, max_value)
    return QuickItem(described.text, described.value_gp, described.notes, item.category, described.effects,
                     "unpriced" in item.tags, described.spells, described.flask)


def _sorted(items) -> list[Item]:
    return sorted(items, key=lambda i: i.id)  # reproducible rolls with a seeded rng
