import random

import pytest

from app.loaders import load_catalog
from app.quick_items import VALUE_BANDS, WEALTH, describe_wealth, generate
from tests.conftest import DATA


@pytest.fixture(scope="module")
def catalog():
    return load_catalog(DATA)


def by_text(catalog):
    return {item.name: item for item in catalog.items.values()}


@pytest.mark.parametrize(("wealth", "allowed"), [("poor", {"common", "uncommon"}), ("rich", {"uncommon", "rare", "very_rare"})])
def test_magic_items_are_lasting_magic_items_of_the_wealth_rarities(catalog, wealth, allowed):
    rng = random.Random(1)
    items = [i for _ in range(30) for i in generate(catalog, rng, "magic", wealth, 3)]

    assert items and all(i.category == "magic_item" and i.rarity in allowed for i in items)


def test_poor_magic_is_mostly_common(catalog):
    rng = random.Random(1)
    rarities = [i.rarity for _ in range(100) for i in generate(catalog, rng, "magic", "poor", 1)]

    assert rarities.count("common") > 70


@pytest.mark.parametrize("wealth", WEALTH)
def test_mundane_items_stay_in_the_value_band(catalog, wealth):
    low, high = VALUE_BANDS[wealth]
    names = by_text(catalog)
    rng = random.Random(1)
    items = [i for _ in range(20) for i in generate(catalog, rng, "mundane", wealth, 3)]

    for item in items:
        base = names[item.text] if item.text in names else None
        assert item.category not in ("magic_item", "magic_consumable")
        if base:  # usage-die items get a die in their text
            assert low <= base.value_gp <= high and "plot_item" not in base.tags


def test_a_batch_does_not_repeat_items_when_it_can_avoid_it(catalog):
    for seed in range(20):
        items = generate(catalog, random.Random(seed), "magic", "average", 3)
        assert len({i.text for i in items}) == 3


def test_hints_describe_the_wealth_level():
    assert describe_wealth("magic", "poor") == "mostly common"
    assert describe_wealth("mundane", "average") == "5 to 50 gp"
    assert describe_wealth("mundane", "rich") == "100 gp and up"
