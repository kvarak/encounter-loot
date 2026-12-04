import pytest

from app.importers.equipment import (clean, convert, gear_name, convert_poisons, convert_rule_items, natural_name, parse_price,
                                     skill_names, write_word_tables)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("5 gp", (5.0, "")),
        ("5 sp", (0.5, "")),
        ("4 cp", (0.04, "")),
        ("1,500 gp", (1500.0, "")),
        ("2 sp - 50 gp", (0.2, "price 2 sp - 50 gp")),
        ("10\u2013100 gp", (10.0, "price 10-100 gp")),
        ("1 cp - 20gp", (0.01, "price 1 cp - 20gp")),
    ],
)
def test_parse_price(text, expected):
    assert parse_price(text) == expected


@pytest.mark.parametrize("text", ["varies", "+5 gp", "x4", "2 gp per day", "1 sp/sq. yd", "10%", "see desc", ""])
def test_parse_price_without_fixed_value(text):
    assert parse_price(text)[0] is None


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Outfit, Entertainer's", "Entertainer's outfit"),
        ("Pelt, beaver", "Beaver pelt"),
        ("Holy symbol, gold", "Gold holy symbol"),
        ("Ale, mug", "Mug of ale"),
        ("Cage, Small or Medium creature", "Cage (small or medium creature)"),
        ("Barbed wire (50 ft.)", "Barbed wire (50 ft.)"),
        ("Tent", "Tent"),
    ],
)
def test_natural_name(name, expected):
    assert natural_name(name) == expected


def row(item, category, price, weight="", description=""):
    return {"Item": item, "Category": category, "Price": price, "Weight": weight, "Description": description}


def test_convert_combines_sheet_prices_with_weapon_mechanics():
    files, skipped = convert([
        row("Longsword", "Weapon", "15 gp"),
        row("Leather Armor", "Armor, Light", "10 gp", "10"),
        row("Arrows", "Ammunition", "1 gp", "", "Usage die d12"),
        row("Lantern, bullseye", "Light", "10 gp", "2", "Casts a cone of light"),
        row("Inn stay, Poor", "Service", "1 sp"),
        row("Cloak", "Clothing", "varies"),
        row("Gold", "Trade goods", "50 gp", "", "price / lb"),
    ])

    longsword = files["weapons_armor.csv"][0]
    assert (longsword["id"], longsword["value_gp"], longsword["subtype"]) == ("longsword", "15", "martial")
    assert longsword["notes"] == "1d8 slashing"
    assert longsword["usable_by"] == "humanoid;armed" and longsword["equippable"] == "true"
    assert files["weapons_armor.csv"][1]["tags"] == "armor;light"
    assert files["weapons_armor.csv"][1]["notes"] == "Light armor, AC 11 + Dex."
    arrows = files["ammunition.csv"][0]
    assert (arrows["id"], arrows["name"], arrows["value_gp"], arrows["usage_die"]) == ("arrows", "Arrows", "1", "d12")
    lantern = files["adventuring_gear.csv"][0]
    assert (lantern["id"], lantern["name"], lantern["tags"], lantern["weight_lb"]) == ("lantern_bullseye", "Bullseye lantern", "light", "2")
    assert files["trade_goods.csv"][0]["name"] == "Gold (1 lb)"
    assert files["trade_goods.csv"][0]["notes"] == "Trade good, sold by the pound (50 gp)."
    assert "Inn stay, Poor: category Service is not loot" in skipped
    assert "Cloak: no fixed price (varies)" in skipped
    assert "Dagger: expected in the sheet but missing" in skipped


def test_convert_skips_duplicate_ids_and_keeps_stable_ids():
    files, skipped = convert([
        row("Hempen rope", "Outdoor gear", "1 gp"),
        row("Sculptor's Tools", "Tools", "10 gp"),
        row("Sculptor's Tools", "Tools", "12 gp"),
    ])

    assert files["adventuring_gear.csv"][0]["id"] == "rope_hemp"
    assert len(files["tools.csv"]) == 1
    assert "Sculptor's Tools: duplicate id sculptors_tools" in skipped


RULES = """
-   #### Antitoxin

    Price: 30 gp, can be purchased in a <a href="a_index.html#internal-Flasks">flask</a>

    A creature that drinks this vial gains advantage on saving throws against poison.

-   #### Alkali salt

    Price: 10 gp

    Sprinkled on a wound to stop bleeding.

-   #### Potion of Healing

    Can be purchased in a <a href="a_index.html#internal-Flasks">flask</a>.

    This red potion feels warm. You regain hit points when you drink it.

    | Quality | Recovery | Cost |
    |:--------|:---------|:-----|
    | Lesser | 2 [hit die] + 2 | 25 gp
    | Greater | 4 [hit die] + 4 | 60 gp

-   #### Facemold Paste

    No price given.
"""


def test_rule_items_flask_tiers_and_missing_prices():
    rows, skipped = convert_rule_items(RULES, "herbal")
    by_id = {r["id"]: r for r in rows}

    assert (by_id["antitoxin"]["value_gp"], by_id["antitoxin"]["flask"]) == ("30", "true")
    assert by_id["alkali_salt"]["flask"] == "false"
    assert [(r["id"], r["name"], r["value_gp"]) for r in rows if "healing" in r["id"]] == [
        ("potion_healing", "Lesser potion of healing", "25"),
        ("potion_greater_healing", "Greater potion of healing", "60"),
    ]
    assert by_id["potion_healing"]["flask"] == "true" and "healing" in by_id["potion_healing"]["tags"]
    assert skipped == ["Facemold paste: no price in the rules"]


def test_poisons_take_price_from_table_and_dc_from_description():
    markdown = """
    | Poison | Type | Price per Dose |
    | Serpent venom | Injury | 10 gp |
    | Burnt othur fumes | Inhaled | 500 gp |

-   #### Serpent Venom (Injury)
    A creature must succeed on a DC 11 Constitution saving throw.
"""
    rows = convert_poisons(markdown)

    assert [(r["id"], r["subtype"], r["value_gp"], r["tags"], r["notes"]) for r in rows] == [
        ("serpent_venom", "injury_poison", "10", "poison;usable",
         "Injury poison. A creature must succeed on a DC 11 Constitution saving throw."),
        ("burnt_othur_fumes", "inhaled_poison", "500", "poison", "Inhaled poison."),
    ]


def test_gear_without_description_gets_a_generated_note():
    files, _ = convert([row("Abacus", "Tools", "2 gp", "2"), row("Boots", "Footwear", "3 sp - 50 gp", "2")])

    assert files["tools.csv"][0]["notes"] == "Tool or kit (tools), worth 2 gp, weighs 2 lb."
    assert files["clothing.csv"][0]["notes"] == "Clothing (footwear), worth 3 sp, weighs 2 lb. Price 3 sp - 50 gp."


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("dogs, horses, and oxen", "dogs, horses and oxen"),
        ("wood, horn, or tin. Fork, knife, and spoon", "wood, horn or tin. Fork, knife and spoon"),
        ("bread and cheese, and a candle", "bread and cheese, and a candle"),
    ],
)
def test_clean_drops_the_oxford_comma(text, expected):
    assert clean(text) == expected


@pytest.mark.parametrize(
    ("name", "description", "category", "expected"),
    [
        ("Barley", "price / lb", "food", "Barley (1d4 lb)"),
        ("Saffron", "price / ounce", "spice", "Saffron (1d8 oz)"),
        ("Animal feed (per day)", "", "food", "Animal feed (for 1d6 days)"),
        ("Glass", "1 lb.", "trade_goods", "Glass (1 lb)"),
    ],
)
def test_food_and_spices_get_a_dice_amount(name, description, category, expected):
    assert gear_name(name, description, category) == expected


def test_varlyn_word_tables_per_category_and_subtype(tmp_path):
    (tmp_path / "items/weapons").mkdir(parents=True)
    (tmp_path / "items/weapons/dnd_equipment.csv").write_text(
        "id,name,category,subtype,value_gp,notes\n"
        "mace,Mace,weapon,simple,5,1d6 bludgeoning\n"
        "whip,Whip,weapon,martial_special,2,Reach [see rules]\n"
        "crossbow,Hand crossbow,weapon,martial_special,75,1d6 piercing\n"
        "shield,Shield,armor,shield,10,+2 AC\n"
        "plate,Plate,armor,heavy,1500,AC 18\n"
        "rope,Rope,gear,gear,1,\n")

    write_word_tables(tmp_path, log=lambda m: None)

    tables = {p.stem: p.read_text().splitlines()[1:] for p in (tmp_path / "word_tables/varlyn").glob("*.csv")}
    assert sorted(tables) == ["varlyn_armor", "varlyn_armor_heavy", "varlyn_armor_shield", "varlyn_gear", "varlyn_weapon",
                              "varlyn_weapon_bow", "varlyn_weapon_martial_special", "varlyn_weapon_simple"]
    assert tables["varlyn_armor"] == ["Plate,1,1500,,AC 18"]  # shields have their own table
    assert tables["varlyn_weapon_martial_special"] == ["Whip,1,2,,Reach (see rules)", "Hand crossbow,1,75,,1d6 piercing"]
    assert tables["varlyn_weapon_bow"] == ["Hand crossbow,1,75,,1d6 piercing"]


def test_skills_come_from_the_skill_tabs_without_traits_groups_or_notes():
    page = (
        '<div id="untrained" class="container tab-pane active">\n<details><summary>Acrobatics (Untrained)</summary>\n'
        "<details><summary>Vine Jump (trait)</summary></details>\n<details><summary>Art (Group)</summary>\n"
        "<details><summary>Parkour through magic (→ Arcana)</summary></details></details></details></div>\n"
        '<div id="folk" class="container tab-pane">\n<details><summary>Aasimar</summary></details></div>'
    )

    assert skill_names(page) == ["Acrobatics", "Parkour through magic"]
