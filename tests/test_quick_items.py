import random
from collections import Counter

import pytest

from app.loaders import load_catalog
from app.quick_items import VALUE_BANDS, WEALTH, describe_wealth, generate, quick_sources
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


def test_sources_are_item_files_that_feed_a_generator(catalog):
    sources = {s.id: s.kinds for s in quick_sources(catalog)}

    assert sources["magic_items"] == ["magic"]
    assert sources["weapons_armor"] == ["mundane"]
    assert "consumables" in sources and "plot" not in " ".join(sources)
    assert next(iter(sources)) == "magic_items"  # magic sources first


def test_generation_only_picks_from_chosen_sources(catalog):
    rng = random.Random(1)
    names = by_text(catalog)
    items = [i for _ in range(20) for i in generate(catalog, rng, "mundane", "average", 3, {"weapons_armor"})]

    assert items and all(names[i.text].source == "weapons_armor" for i in items)
    assert generate(catalog, rng, "magic", "average", 3, {"weapons_armor"}) == []


def test_templates_outweigh_fixed_items_and_tiny_rarities_join_the_one_below(catalog):
    from dataclasses import replace

    from app.quick_items import _magic

    base = catalog.items["cloak_protection"]
    template = replace(base, id="many_cloaks", rarity="rare")
    fixed = replace(base, id="one_ring", rarity="rare")
    tiny = replace(base, id="lone_very_rare", rarity="very_rare")
    weights = {"many_cloaks": 20, "one_ring": 1, "lone_very_rare": 1}
    rng = random.Random(1)

    picks = Counter(_magic([template, fixed, tiny], rng, "rich", lambda i: weights[i.id]).id for _ in range(2000))

    # very rare (weight 1) is under a tenth of rare (21), so it is rolled among the rare items
    assert picks["many_cloaks"] > 15 * picks["lone_very_rare"]
    assert picks["one_ring"] > 0 and picks["lone_very_rare"] > 0
