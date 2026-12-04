import random
from collections import Counter

import pytest

from app.loaders import load_catalog
from app.quick_items import describe_wealth, generate, quick_origins, quick_sources
from app.weights import WEALTH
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
    low, high = catalog.weights.wealth[wealth]
    names = by_text(catalog)
    rng = random.Random(1)
    items = [i for _ in range(20) for i in generate(catalog, rng, "mundane", wealth, 3)]

    for item in items:
        base = names[item.text] if item.text in names else None
        assert item.category not in ("magic_item", "magic_consumable")
        if base and base.source not in catalog.weights.any_wealth:  # usage-die items get a die in their text
            assert low <= base.value_gp <= high and "plot_item" not in base.tags


def test_a_batch_does_not_repeat_items_when_it_can_avoid_it(catalog):
    for seed in range(20):
        items = generate(catalog, random.Random(seed), "magic", "average", 3)
        assert len({i.text for i in items}) == 3


def test_hints_describe_the_value_band(catalog):
    assert describe_wealth("poor", catalog.weights) == "0 to 1 gp"
    assert describe_wealth("average", catalog.weights) == "5 to 50 gp"
    assert describe_wealth("rich", catalog.weights) == "100 gp and up"


def test_sources_are_kinds_of_items_that_feed_a_generator(catalog):
    sources = {s.id: s.kinds for s in quick_sources(catalog)}

    assert sources["magic_items"] == ["magic"]
    assert sources["weapons_armor"] == ["mundane"]
    assert "consumables" in sources and "plot" not in " ".join(sources)
    assert list(sources) == sorted(sources)  # by label


def test_generation_only_picks_from_chosen_sources(catalog):
    rng = random.Random(1)
    names = by_text(catalog)
    items = [i for _ in range(20) for i in generate(catalog, rng, "mundane", "average", 3, {"weapons_armor"})]

    assert items and all(names[i.text].source == "weapons_armor" for i in items)
    assert generate(catalog, rng, "magic", "average", 3, {"weapons_armor"}) == []


def test_templates_outweigh_fixed_items(catalog):
    from dataclasses import replace

    from app.quick_items import _magic_by_kind

    base = catalog.items["cloak_protection"]
    template, fixed = replace(base, id="many_cloaks"), replace(base, id="one_ring")
    weights = {"many_cloaks": 20, "one_ring": 1}
    rng = random.Random(1)

    picks = Counter(_magic_by_kind([template, fixed], rng, catalog.weights, lambda i: weights[i.id]).id for _ in range(2000))

    assert picks["many_cloaks"] > 10 * picks["one_ring"] > 0


def test_fixed_items_are_not_forced_into_a_batch_once_the_templates_were_used(data_dir):
    (data_dir / "items/weapons").mkdir()
    (data_dir / "items/weapons/magic.csv").write_text(
        "id,name,category,subtype,rarity,value_gp,requires_attunement,equippable,usable_by,tags\n"
        "storm_blade,[id=dagger] of {fire;ice;wind;earth;storm;night;dawn;dusk;rain;snow},magic_item,weapon,rare,500,false,true,any,\n"
        "one_blade,One blade,magic_item,weapon,rare,500,false,true,any,\n")
    catalog = load_catalog(data_dir)
    rng = random.Random(1)

    batches = [{i.text for i in generate(catalog, rng, "magic", "average", 5, {"weapons"})} for _ in range(200)]

    # The template (variety 10) outweighs the fixed item 10 to 1: in about a third of the batches, not in all of them.
    assert all(len(b) == 5 for b in batches)
    assert sum("One blade" in b for b in batches) < 140


def test_one_use_magic_items_come_with_magic_items_and_follow_their_pill(data_dir):
    (data_dir / "items/potions_and_consumables").mkdir()
    (data_dir / "items/potions_and_consumables/created_magic_consumables.csv").write_text(
        "id,name,category,subtype,rarity,value_gp,requires_attunement,equippable,usable_by,tags\n"
        "potion_flying,Potion of flying,magic_consumable,potion,rare,500,false,false,any,\n")
    catalog = load_catalog(data_dir)
    rng = random.Random(1)

    with_it = {i.text for _ in range(50) for i in generate(catalog, rng, "magic", "average", 3)}
    without = {i.text for _ in range(50) for i in generate(catalog, rng, "magic", "average", 3, {"magic_items"})}

    assert "Potion of flying" in with_it
    assert "Potion of flying" not in without
    assert {s.id: s.kinds for s in quick_sources(catalog)}["potions_and_consumables"] == ["magic"]


def write_magic(path, *rows, header="id,name,category,subtype,rarity,value_gp,requires_attunement,equippable,usable_by,tags"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(header + "\n" + "".join(f"{r},magic_item,wondrous,rare,0,false,false,any,\n" for r in rows))


def test_origins_come_from_the_file_name_and_can_be_left_out(data_dir):
    write_magic(data_dir / "items/wondrous/created_open5e.csv", "open5e_orb,Vault orb")
    write_magic(data_dir / "items/wondrous/dnd_rules.csv", "varlyn_orb,Varlyn orb")
    write_magic(data_dir / "items/weapons/created_fcg.csv", "fcg_orb,Generated orb")
    catalog = load_catalog(data_dir)
    rng = random.Random(1)

    origins = [o.id for o in quick_origins(catalog)]
    only_open5e = {i.text for _ in range(30) for i in generate(catalog, rng, "magic", "average", 3, origins={"open5e"})}
    without_open5e = {i.text for _ in range(60) for i in generate(catalog, rng, "magic", "average", 3,
                                                               origins=set(origins) - {"open5e"})}

    assert origins == ["custom", "fcg", "open5e", "varlyn"]  # by label; files without a prefix are custom
    assert only_open5e == {"Vault orb"}
    assert "Vault orb" not in without_open5e and "Varlyn orb" in without_open5e



def test_magic_kind_is_picked_first_by_its_weight_not_by_how_many_items_it_has(data_dir):
    write_magic(data_dir / "items/weapons/import_magic_finds.csv", *[f"sword_{n},Sword {n}" for n in range(30)])
    write_magic(data_dir / "items/armor/import_magic_finds.csv", "plate,Magic plate")
    catalog = load_catalog(data_dir)
    rng = random.Random(4)

    kinds = Counter(catalog.items[next(i.id for i in catalog.items.values() if i.name == q.text)].source
                    for _ in range(800) for q in generate(catalog, rng, "magic", "average", 1, {"weapons", "armor"}))

    assert 0.65 < kinds["armor"] / kinds["weapons"] < 1.05  # 10 to 12, although there are 30 swords and 1 armor


def test_food_and_books_are_found_at_every_wealth(data_dir):
    header = "id,name,category,subtype,rarity,value_gp,requires_attunement,equippable,usable_by,tags\n"
    (data_dir / "items/food_and_spices").mkdir(parents=True, exist_ok=True)
    (data_dir / "items/food_and_spices/dnd_food.csv").write_text(header + "bread,Bread,food,food,standard,0.02,false,false,any,\n")
    (data_dir / "items/gear").mkdir(parents=True, exist_ok=True)
    (data_dir / "items/gear/dnd_gear.csv").write_text(header + "rope,Rope,gear,gear,standard,0.02,false,false,any,\n")
    catalog = load_catalog(data_dir)
    rng = random.Random(1)

    rich = {i.text for _ in range(80) for i in generate(catalog, rng, "mundane", "rich", 3)}

    assert "Bread" in rich and "Rope" not in rich


def test_origin_weights_scale_or_leave_out_where_items_come_from(data_dir):
    write_magic(data_dir / "items/wondrous/created_open5e.csv", "open5e_orb,Vault orb")
    write_magic(data_dir / "items/wondrous/created_fcg.csv", "fcg_orb,Generated orb")
    write_magic(data_dir / "items/wondrous/my_orbs.csv", "my_orb,My orb")
    path = data_dir / "weights.toml"
    path.write_text(path.read_text().replace("fcg = 100", "fcg = 300").replace("custom = 100", "custom = 0"))
    catalog = load_catalog(data_dir)
    rng = random.Random(2)

    picks = Counter(q.text for _ in range(400) for q in generate(catalog, rng, "magic", "average", 1, {"wondrous"}))

    assert "My orb" not in picks
    assert 2 < picks["Generated orb"] / picks["Vault orb"] < 4.5


def test_mistakes_in_the_weights_file_are_data_errors(data_dir):
    path = data_dir / "weights.toml"
    path.write_text(path.read_text().replace("weapons = 12", "weapons = -1").replace("[variety]", "[variety]\nlimit = 3"))

    messages = [e.message for e in load_catalog(data_dir).errors]

    assert messages == ["magic_kinds.weapons must be a whole number of at least 0, got -1", "unknown setting 'variety.limit'"]


def test_potions_can_come_in_a_flask_that_fits_the_wealth(data_dir):
    from app.items import describe_item

    (data_dir / "items/herbal_flasks.csv").write_text(
        "id,name,category,subtype,rarity,value_gp,requires_attunement,equippable,usable_by,tags,flask\n"
        "test_healing,Lesser potion of healing,herbal,potion,standard,10,false,false,any,,true\n"
        "test_tonic,Bitter tonic,herbal,potion,standard,10,false,false,any,,true\n")
    path = data_dir / "weights.toml"
    path.write_text(path.read_text().replace("chance = 0", "chance = 100"))
    catalog = load_catalog(data_dir)
    rng = random.Random(1)

    healing = describe_item(catalog.items["test_healing"], catalog, rng)
    cheap = {describe_item(catalog.items["test_tonic"], catalog, rng, max_value=40).text for _ in range(30)}

    die = healing.text.split("(")[1].split(")")[0]
    assert healing.text == f"Lesser flask ({die}) of healing" and "roll the flask die" in healing.notes
    assert healing.flask
    assert healing.value_gp == 10 * {"d4": 1.5, "d6": 3, "d8": 6, "d10": 10, "d12": 15}[die]
    assert cheap == {"Flask (d4) of bitter tonic", "Flask (d6) of bitter tonic"}  # 15 and 30 gp; a d8 flask is 60
