from pathlib import Path

import pytest

from app.loaders import load_catalog
from tests.conftest import DATA, replace


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)



def messages(catalog, level="error"):
    return [f"{i.source}: {i.message}" for i in catalog.issues if i.level == level]


def assert_issue(catalog, fragment, level="error", source=""):
    found = messages(catalog, level)
    assert any(m.startswith(source) and fragment in m for m in found), f"{source}: {fragment!r} not in {found}"


def test_real_data_loads_without_issues():
    catalog = load_catalog(DATA)

    assert catalog.issues == []
    assert {"dagger", "potion_healing", "cloak_protection"} <= catalog.items.keys()


def test_real_data_is_parsed_into_typed_models():
    catalog = load_catalog(DATA)

    potion = catalog.items["potion_healing"]
    assert potion.value_gp == 50.0
    assert potion.requires_attunement is False
    assert potion.usable_by == ["any"]
    assert potion.plural == "potions of healing"
    assert catalog.items["shortbow"].tags == ["weapon", "ranged", "ammunition", "two_handed"]
    assert catalog.items["scimitar"].name == "Scimitar"
    assert catalog.items["cloak_protection"].requires_attunement is True
    assert catalog.items["shield"].equippable is True


def test_load_catalog_uses_data_dir_env(data_dir, monkeypatch):
    replace(data_dir / "items/weapons_armor.csv", "dagger,Dagger,", "dagger,From DATA_DIR,")
    monkeypatch.setenv("DATA_DIR", str(data_dir))

    catalog = load_catalog()

    assert catalog.items["dagger"].name == "From DATA_DIR"


# --- CSV problems ---


def test_missing_data_folder(tmp_path):
    catalog = load_catalog(tmp_path / "nope")

    assert_issue(catalog, "data folder not found")


def test_bad_csv_header_skips_file_but_loads_others(data_dir):
    write(data_dir / "items/broken.csv", "id,name\nfoo,Foo\n")

    catalog = load_catalog(data_dir)

    assert_issue(catalog, "items/broken.csv: invalid CSV header, missing columns: category")
    assert "foo" not in catalog.items
    assert "dagger" in catalog.items


def test_unknown_csv_column_is_a_warning(data_dir):
    path = data_dir / "items/treasure.csv"
    lines = path.read_text().splitlines()
    path.write_text("\n".join([lines[0] + ",colour"] + [line + ",gold" for line in lines[1:]]) + "\n")

    catalog = load_catalog(data_dir)

    assert catalog.errors == []
    assert_issue(catalog, "unknown column(s) ignored: colour", level="warning", source="items/treasure.csv")
    assert "silver_signet_ring" in catalog.items


def test_duplicate_id_across_files_keeps_first(data_dir):
    header = (data_dir / "items/treasure.csv").read_text().splitlines()[0]
    write(data_dir / "items/zz_extra.csv", f"{header}\ndagger,Fake dagger,,weapon,x,standard,1,1,false,true,any,,\n")

    catalog = load_catalog(data_dir)

    assert_issue(catalog, "duplicate id 'dagger' (first defined in items/weapons_armor.csv")
    assert catalog.items["dagger"].name == "Dagger"


@pytest.mark.parametrize(
    ("old", "new", "fragment"),
    [
        (",50,0.5,false,false", ",fifty,0.5,false,false", "'value_gp' must be a number"),
        (",50,0.5,false,false", ",-5,0.5,false,false", "'value_gp' cannot be negative"),
        (",50,0.5,false,false", ",50,0.5,maybe,false", "'requires_attunement' must be true or false"),
        ('"2d4+2 healing"', '"2d4+2 healing",extra', "wrong number of columns"),
    ],
)
def test_bad_csv_row_is_skipped(data_dir, old, new, fragment):
    replace(data_dir / "items/consumables.csv", old, new)

    catalog = load_catalog(data_dir)

    assert_issue(catalog, f"items/consumables.csv:2: {fragment}")
    assert "potion_healing" not in catalog.items
    assert "arrow" in catalog.items


def test_usage_die_and_flask_columns_are_parsed():
    catalog = load_catalog(DATA)

    assert (catalog.items["arrows"].usage_die, catalog.items["arrows"].flask) == ("d12", False)
    assert (catalog.items["flask_tonic"].usage_die, catalog.items["flask_tonic"].flask) == ("", True)
    assert catalog.items["dagger"].usage_die == "" and catalog.items["dagger"].flask is False


def test_bad_usage_die_column_is_an_error(data_dir):
    replace(data_dir / "items/dice_and_flasks.csv", "full stack,d12,false", "full stack,d13,false")

    catalog = load_catalog(data_dir)

    assert_issue(catalog, "'usage_die' must be one of", source="items/dice_and_flasks.csv:2")


def test_items_in_kind_folders_take_the_folder_as_source(data_dir):
    (data_dir / "items/weapons").mkdir()
    (data_dir / "items/weapons/magic.csv").write_text(
        "id,name,category,subtype,rarity,value_gp,requires_attunement,equippable,usable_by,tags\n"
        "flame_blade,Flame blade,magic_item,weapon,rare,500,false,true,any,\n")

    catalog = load_catalog(data_dir)

    assert catalog.items["flame_blade"].source == "weapons"
    assert catalog.items["dagger"].source == "weapons_armor"  # files at the top level keep their name


def test_bad_pick_weight_is_an_error(data_dir):
    write(data_dir / "items/weighted.csv", "id,name,category,subtype,rarity,value_gp,requires_attunement,equippable,"
          "usable_by,tags,pick_weight\norb,Orb,magic_item,wondrous,rare,0,false,false,any,,0\n")

    assert_issue(load_catalog(data_dir), "'pick_weight' must be 0.01 or more", source="items/weighted.csv:2")
