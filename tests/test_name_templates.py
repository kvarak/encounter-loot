import random
import re

import pytest

from app.loaders import load_catalog
from app.items import describe_item
from app.name_templates import fill
from tests.test_loaders import assert_issue, messages

ITEM_HEADER = "id,name,plural,category,subtype,rarity,value_gp,weight_lb,requires_attunement,equippable,usable_by,tags,notes\n"


def setup(data_dir, tables, items):
    """Write word tables ({id: "text,weight,value_gp,value_multiplier,notes" rows}) and templated items."""
    (data_dir / "word_tables").mkdir(exist_ok=True)
    for table_id, rows in tables.items():
        header = "text,weight,value_gp,value_multiplier,notes" + (",effects" if rows.split("\n")[0].count(",") == 5 else "")
        (data_dir / "word_tables" / f"{table_id}.csv").write_text(header + "\n" + rows)
    (data_dir / "items/templated.csv").write_text(ITEM_HEADER + "".join(row + "\n" for row in items))
    return load_catalog(data_dir)


def item(item_id, name, plural=""):
    return f"{item_id},{name},{plural},magic_item,weapon,uncommon,100,3,false,true,any,usable,Magic weapon"


WORDS = {
    "prefix": "silver,1,50,1,Counts as silver\n",
    "suffix": "of [element],1,0,2,\n",
    "element": "embers,1,10,1,Deals 1d4 extra fire damage\n",
}


def test_templated_item_loads_without_issues(data_dir):
    catalog = setup(data_dir, WORDS, [item("fancy_blade", "[prefix] [id=dagger] [suffix]")])

    assert catalog.issues == []
    assert set(catalog.word_tables) == {"prefix", "suffix", "element"}
    assert "fancy_blade" in catalog.items


def test_fill_rolls_words_and_items_into_name_value_and_notes(data_dir):
    catalog = setup(data_dir, WORDS, [item("fancy_blade", "[prefix] [id=dagger] [suffix]")])

    filled = fill(catalog.items["fancy_blade"], catalog, random.Random(1))

    assert filled.name == "Silver dagger of embers"
    # (item 100 + silver 50 + dagger 2 + embers 10) x 2 from the suffix
    assert filled.value_gp == 324
    assert filled.notes == "Magic weapon.\nCounts as silver.\n1d4 piercing.\nDeals 1d4 extra fire damage."


def test_empty_words_leave_no_gaps_and_the_name_is_capitalized(data_dir):
    catalog = setup(data_dir, {"prefix": ",1,,,\n", "suffix": ",1,,,\n"}, [item("plain", '"[prefix] [id=dagger] [suffix], notched"')])

    assert fill(catalog.items["plain"], catalog, random.Random(1)).name == "Dagger, notched"


def test_plain_items_are_unchanged(data_dir):
    catalog = load_catalog(data_dir)
    dagger = catalog.items["dagger"]

    filled = fill(dagger, catalog, random.Random(1))

    assert (filled.name, filled.value_gp, filled.notes) == (dagger.name, dagger.value_gp, dagger.notes)


def test_a_described_item_uses_the_filled_name(data_dir):
    catalog = setup(data_dir, WORDS, [item("fancy_blade", "[prefix] [id=dagger] [suffix]", plural="ignored")])

    entry = describe_item(catalog.items["fancy_blade"], catalog, random.Random(1))

    assert entry.text == "Silver dagger of embers"
    assert entry.value_gp == 324
    assert entry.notes.startswith("Magic weapon.\nCounts as silver.")
    assert_issue(catalog, "plural is ignored", level="warning", source="items/fancy_blade")


@pytest.mark.parametrize(
    ("name", "fragment"),
    [
        ("[missing] [id=dagger]", "unknown word table 'missing'"),
        ("[category=spaceship]", "no plain items (without placeholders or dice) match [category=spaceship]"),
        ("[colour=red]", "'colour=red' must be one of id=..., category=..., tag=..."),
        ("[Bad Table]", "must be a word table id or item filters"),
    ],
)
def test_unfillable_item_is_dropped(data_dir, name, fragment):
    catalog = setup(data_dir, WORDS, [item("broken", name)])

    assert "broken" not in catalog.items
    assert_issue(catalog, fragment, source="items/broken")


def test_word_tables_in_a_loop_are_dropped_with_everything_using_them(data_dir):
    tables = {**WORDS, "ping": "[pong],1,,,\n", "pong": "[ping],1,,,\n"}
    catalog = setup(data_dir, tables, [item("echo", "[ping] [id=dagger]"), item("fine", "[prefix] [id=dagger]")])

    assert "ping" not in catalog.word_tables and "pong" not in catalog.word_tables
    assert_issue(catalog, "refers back to itself", source="word_tables/ping.csv")
    assert "echo" not in catalog.items and "fine" in catalog.items


def test_bad_words_are_dropped_and_an_empty_table_is_an_error(data_dir):
    tables = {**WORDS, "prefix": "silver,0,,,\n[missing],1,,,\n"}
    catalog = setup(data_dir, tables, [item("blade", "[prefix] [id=dagger]")])

    assert_issue(catalog, "'weight' must be a positive integer", source="word_tables/prefix.csv:2")
    assert_issue(catalog, "unknown word table 'missing'", source="word_tables/prefix.csv:3")
    assert_issue(catalog, "word table has no usable words", source="word_tables/prefix.csv")
    assert "blade" not in catalog.items
    assert len(messages(catalog, "error")) == 4


def test_combined_filters_only_insert_items_matching_all(data_dir):
    catalog = setup(data_dir, WORDS, [item("finesse_blade", "[category=weapon tag=finesse]")])
    finesse = {i.name.lower() for i in catalog.items.values() if i.category == "weapon" and "finesse" in i.tags}
    rng = random.Random(1)

    names = {fill(catalog.items["finesse_blade"], catalog, rng).name.lower() for _ in range(50)}

    assert names <= finesse and len(names) > 1


def food(item_id, name, value_gp=2):
    return f"{item_id},{name},,food,food,standard,{value_gp},1,false,false,any,food,Sold by the pound"


def test_dice_in_a_name_are_rolled_and_the_value_is_per_unit(data_dir):
    catalog = setup(data_dir, {}, [food("barley", "Barley (1d4 lb)")])
    rng = random.Random(1)

    for _ in range(20):
        filled = fill(catalog.items["barley"], catalog, rng)
        amount = int(re.fullmatch(r"Barley \((\d) lb\)", filled.name).group(1))
        assert 1 <= amount <= 4 and filled.value_gp == 2 * amount
        assert filled.notes == "Sold by the pound"


def test_dice_names_are_rolled_when_described_and_are_never_inserted_by_filters(data_dir):
    catalog = setup(data_dir, {}, [food("barley", "Barley (1d4 - 1 lb)"), item("sack", "[category=food]")])

    entry = describe_item(catalog.items["barley"], catalog, random.Random(1))

    amount = int(re.fullmatch(r"Barley \((\d) lb\)", entry.text).group(1))
    assert 1 <= amount <= 3 and entry.value_gp == 2 * amount  # a roll of 0 counts as 1
    assert_issue(catalog, "no plain items (without placeholders or dice) match [category=food]", source="items/sack")


def test_dice_that_cannot_be_rolled_drop_the_item(data_dir):
    catalog = setup(data_dir, {}, [food("silo", "Grain (1d5000 lb)")])

    assert "silo" not in catalog.items
    assert_issue(catalog, "1000", source="items/silo")


def test_inline_choices_ranges_and_nesting(data_dir):
    catalog = setup(data_dir, {"metal": "iron,1,,,\n"}, [item("ring", "{brass;{tin;[metal]}} ring with {2-4} notches{; and a crack}")])
    rng = random.Random(1)

    names = {fill(catalog.items["ring"], catalog, rng).name for _ in range(200)}

    pattern = re.compile(r"(Brass|Tin|Iron) ring with [234] notches( and a crack)?")
    assert all(pattern.fullmatch(n) for n in names), names
    assert {n.split()[0] for n in names} == {"Brass", "Tin", "Iron"}


def test_worth_in_the_text_sets_the_value_and_extra_sentences_become_notes(data_dir):
    catalog = setup(data_dir, {}, [item("medal", "A medal worth {5-5}0 gp. It shows a saint. Very shiny.")])

    filled = fill(catalog.items["medal"], catalog, random.Random(1))

    assert filled.name == "Medal worth 50 gp"
    assert filled.value_gp == 100 + 50
    assert filled.notes == "It shows a saint. Very shiny.\nMagic weapon."


def test_dice_from_word_tables_stay_as_rules_text(data_dir):
    catalog = setup(data_dir, {"effect": "of fire (deals 1d6 fire damage),1,,,\n"}, [item("blade", "[id=dagger] [effect]")])

    filled = fill(catalog.items["blade"], catalog, random.Random(1))

    assert filled.name == "Dagger of fire (deals 1d6 fire damage)"
    assert filled.value_gp == 102


@pytest.mark.parametrize(("name", "fragment"), [("{brass;tin ring", "'{' without a matching '}'"), ("brass} ring", "'}' without"), ("{9-2} rings", "low-high"), ("[prefix ring", "must come in pairs")])
def test_bad_inline_syntax_drops_the_item(data_dir, name, fragment):
    catalog = setup(data_dir, {}, [item("ring", name)])

    assert "ring" not in catalog.items
    assert_issue(catalog, fragment, source="items/ring")


def test_word_notes_are_filled_too(data_dir):
    catalog = setup(data_dir, {"power": "of storing,1,,,Absorbs {3-3} points of [energy] damage\n", "energy": "fire,1,,,\n"},
                    [item("rod", "[id=dagger] [power]")])

    assert fill(catalog.items["rod"], catalog, random.Random(1)).notes.endswith("Absorbs 3 points of fire damage.")


def test_word_tables_load_from_subfolders_and_names_must_be_unique(data_dir):
    (data_dir / "word_tables/imported").mkdir(parents=True)
    (data_dir / "word_tables/imported/prefix.csv").write_text("text,weight\ncopper,1\n")
    (data_dir / "word_tables/imported/deep.csv").write_text("text,weight\ndeep,1\n")
    catalog = setup(data_dir, WORDS, [])

    assert "deep" in catalog.word_tables
    assert [w.text for w in catalog.word_tables["prefix"].words] == ["silver"]
    assert_issue(catalog, "duplicate word table id 'prefix'", source="word_tables/imported/prefix.csv")


def test_loops_with_a_way_out_are_allowed_and_stop_nesting(data_dir):
    catalog = setup(data_dir, {"metal": "iron,1,,,\n[metal] and [metal],5,,,\n"}, [item("bar", "[metal] bar")])
    rng = random.Random(1)

    names = [fill(catalog.items["bar"], catalog, rng).name for _ in range(30)]

    assert "metal" in catalog.word_tables and not catalog.issues
    assert all(n.endswith(" bar") for n in names) and any(" and " in n for n in names)


def test_variety_counts_distinct_names_and_is_capped(data_dir):
    from app.name_templates import variety

    catalog = setup(data_dir, {"metal": "iron,1,,,\nbronze,1,,,\n"}, [
        item("plain_ring", "Plain ring"),
        item("metal_ring", "[metal] ring {;with a gem}"),  # 2 metals x 2 options
        item("any_blade", "[metal] [category=weapon] {1-9} notches"),  # ranges and base items do not count
        item("alloy", "[metal] [metal] [metal] [metal] [metal] alloy"),
    ])

    assert variety(catalog.items["plain_ring"], catalog) == 1
    assert variety(catalog.items["metal_ring"], catalog) == 4
    assert variety(catalog.items["any_blade"], catalog) == 2
    assert variety(catalog.items["alloy"], catalog) == catalog.weights.variety_cap == 20
    assert catalog.pick_weight(catalog.items["metal_ring"]) == 4


def test_an_item_carries_its_whole_effects_table(data_dir):

    (data_dir / "word_tables").mkdir(exist_ok=True)
    (data_dir / "word_tables/chaos.csv").write_text("text,weight\nYou glow.,1\nYou shrink {2-2} inches.,1\n")
    (data_dir / "items/wonder.csv").write_text(ITEM_HEADER.rstrip() + ",effects\n"
        "chaos_blade,Chaos blade,,magic_item,weapon,rare,2000,3,false,true,any,,Roll a d2 on a hit.,chaos\n"
        "lost_blade,Lost blade,,magic_item,weapon,rare,2000,3,false,true,any,,,missing\n")
    catalog = load_catalog(data_dir)

    described = describe_item(catalog.items["chaos_blade"], catalog, random.Random(1))

    assert described.notes == "Roll a d2 on a hit."
    assert described.effects == ["You glow.", "You shrink 2 inches."]
    assert "lost_blade" not in catalog.items
    assert_issue(catalog, "unknown word table 'missing' in effects", source="items/lost_blade")


def test_a_note_comes_before_the_notes_of_the_words_inside_it(data_dir):
    tables = {"extra": ",1,,,Quirk: [quirk].\n", "quirk": "of locating,1,,,You always know where it is. {;}. Wait...\n"}
    catalog = setup(data_dir, tables, [item("odd_blade", "[id=dagger][extra]")])

    filled = fill(catalog.items["odd_blade"], catalog, random.Random(1))

    assert filled.notes == "Magic weapon.\n1d4 piercing.\nQuirk: of locating. You always know where it is. Wait..."


def test_bonus_powers_go_in_front_or_last_and_notes_keep_their_lines(data_dir):
    tables = {"bonus": "^Druid's^,1,,,\"Bonus power: Druid's. Made of wood.\nIt smells of moss.\"\n"}
    catalog = setup(data_dir, tables, [item("hat", "Hat of Vermin [bonus]")])

    filled = fill(catalog.items["hat"], catalog, random.Random(1))

    assert filled.name == "Druid's Hat of Vermin"
    assert filled.notes == "Magic weapon.\nBonus power: Druid's. Made of wood.\nIt smells of moss."


def test_spells_rolled_from_the_spell_tables_are_remembered(data_dir):
    tables = {"spells_level_5": "Planar Binding,1,,,\n", "spell_word": "a spell,1,,,\n"}
    catalog = setup(data_dir, tables, [item("test_scroll", "Scroll of [spells_level_5] and [spell_word]")])

    filled = fill(catalog.items["test_scroll"], catalog, random.Random(1))

    assert filled.name == "Scroll of Planar Binding and a spell" and filled.spells == ["Planar Binding"]


def test_a_variant_uses_the_tables_made_for_it(data_dir):
    tables = {"form": "powder,1,,,\n", "form_flask": "liquid,1,,,\n"}
    catalog = setup(data_dir, tables, [item("test_potion", "Healing [form]")])

    assert fill(catalog.items["test_potion"], catalog, random.Random(1)).name == "Healing powder"
    assert fill(catalog.items["test_potion"], catalog, random.Random(1), "flask").name == "Healing liquid"


def test_a_word_can_bring_its_effects_table(data_dir):
    from app.items import describe_item

    tables = {"bags": "Bag of Beans,1,,,,bean_effects\n", "bean_effects": "Toads crawl forth.,1,,,\nA tree grows.,1,,,\n"}
    catalog = setup(data_dir, tables, [item("test_bag", "[bags]")])

    described = describe_item(catalog.items["test_bag"], catalog, random.Random(1))

    assert described.text == "Bag of Beans" and described.effects == ["Toads crawl forth.", "A tree grows."]
