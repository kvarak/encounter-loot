import pytest

from tools.import_equipment import convert, natural_name, parse_price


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
    assert (longsword["id"], longsword["value_gp"], longsword["subtype"], longsword["notes"]) == ("longsword", "15", "martial", "1d8 slashing")
    assert longsword["usable_by"] == "humanoid;armed" and longsword["equippable"] == "true"
    assert files["weapons_armor.csv"][1]["tags"] == "armor;light"
    arrow = files["ammunition.csv"][0]
    assert (arrow["id"], arrow["value_gp"], arrow["notes"]) == ("arrow", "0.05", "bundle of 20 costs 1 gp")
    lantern = files["adventuring_gear.csv"][0]
    assert (lantern["id"], lantern["name"], lantern["tags"], lantern["weight_lb"]) == ("lantern_bullseye", "Bullseye lantern", "light", "2")
    assert files["trade_goods.csv"][0]["name"] == "Gold (1 lb)"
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
