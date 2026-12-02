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


def test_magic_items_are_any_lasting_magic_item_whatever_the_wealth(catalog):
    rng = random.Random(1)
    magic = {i.id for i in catalog.items.values() if i.category == "magic_item"}
    names = by_text(catalog)

    items = [i for wealth in WEALTH for _ in range(20) for i in generate(catalog, rng, "magic", wealth, 3)]

    assert items and all(i.category == "magic_item" for i in items)
    assert {names[i.text].id for i in items} == magic  # common and uncommon alike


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


def test_hints_describe_the_value_band():
    assert describe_wealth("poor") == "0 to 1 gp"
    assert describe_wealth("average") == "5 to 50 gp"
    assert describe_wealth("rich") == "100 gp and up"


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


def test_templates_outweigh_fixed_items(catalog):
    from dataclasses import replace

    from app.quick_items import _magic

    base = catalog.items["cloak_protection"]
    template, fixed = replace(base, id="many_cloaks"), replace(base, id="one_ring")
    weights = {"many_cloaks": 20, "one_ring": 1}
    rng = random.Random(1)

    picks = Counter(_magic([template, fixed], rng, "poor", lambda i: weights[i.id]).id for _ in range(2000))

    assert picks["many_cloaks"] > 10 * picks["one_ring"] > 0
