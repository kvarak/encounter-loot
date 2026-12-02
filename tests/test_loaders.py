from pathlib import Path

import pytest

from app.loaders import load_catalog
from tests.conftest import DATA, SLING_UNKNOWN_TAG, replace


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)



def messages(catalog, level="error"):
    return [f"{i.source}: {i.message}" for i in catalog.issues if i.level == level]


def assert_issue(catalog, fragment, level="error", source=""):
    found = messages(catalog, level)
    assert any(m.startswith(source) and fragment in m for m in found), f"{source}: {fragment!r} not in {found}"


# --- the real data folder ---


def test_real_data_loads_without_issues():
    catalog = load_catalog(DATA)

    assert catalog.issues == []
    assert {"bandit", "bandit_captain"} <= catalog.creatures.keys()
    assert {"bandit_pocket", "bandit_leader", "bandit_strongbox"} <= catalog.loot_tables.keys()
    assert "bandit_basic" in catalog.equipment_templates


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
    captain = catalog.creatures["bandit_captain"]
    assert captain.proficiencies[:2] == ["light armor", "medium armor"]
    assert (captain.armor_class, captain.hit_points, captain.dexterity) == (15, 65, 16)

    template = catalog.equipment_templates["bandit_basic"]
    assert (template.weapon, template.backup_weapon) == (["scimitar"], ["shortbow"])
    assert (template.armor, template.shield) == ("leather_armor", None)
    assert template.ammunition.item_id == "arrow"
    assert catalog.equipment_templates["bandit_captain"].weapon == ["longsword"]

    strongbox = catalog.loot_tables["bandit_strongbox"]
    assert strongbox.rolls == "1d3"
    assert [e.type for e in strongbox.entries][:3] == ["coins", "coins", "gems"]

    encounter = catalog.encounters["bandit_roadblock"]
    bandits, captain = encounter.creature_groups
    assert encounter.party_level == 3
    assert (bandits.count, bandits.label, bandits.equipment_budget_gp) == (4, "Bandit", "1d6")
    assert captain.equipment_template == "bandit_captain"
    assert encounter.scene_caches[0].lock_dc == 13


def test_load_catalog_uses_data_dir_env(data_dir, monkeypatch):
    replace(data_dir / "encounters/bandit_roadblock.toml", 'name = "Bandit Roadblock"', 'name = "From DATA_DIR"')
    monkeypatch.setenv("DATA_DIR", str(data_dir))

    catalog = load_catalog()

    assert catalog.encounters["bandit_roadblock"].name == "From DATA_DIR"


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


def test_duplicate_creature_id_is_an_error(data_dir):
    wolf = (data_dir / "creatures/monsters.csv").read_text().splitlines()[1]
    with (data_dir / "creatures/monsters.csv").open("a") as f:
        f.write(wolf + "\n")

    catalog = load_catalog(data_dir)

    assert_issue(catalog, "duplicate id 'wolf' (first defined in creatures/monsters.csv:2)", source="creatures/monsters.csv:")


def test_bad_creature_integer_is_an_error(data_dir):
    replace(data_dir / "creatures/monsters.csv", "wolf,Wolf,0.25,Medium,beast,13,", "wolf,Wolf,0.25,Medium,beast,high,")

    catalog = load_catalog(data_dir)

    assert_issue(catalog, "'armor_class' must be an integer")
    assert "wolf" not in catalog.creatures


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


def test_usable_by_any_is_a_wildcard():
    catalog = load_catalog(DATA)

    assert catalog.items["potion_healing"].usable_by == ["any"]
    assert not any("potion" in i.source for i in catalog.warnings)


def test_unknown_usable_by_tag_is_a_warning(data_dir):
    replace(data_dir / "items/weapons_armor.csv", *SLING_UNKNOWN_TAG)

    catalog = load_catalog(data_dir)

    assert catalog.errors == []
    assert_issue(catalog, "items/sling: usable_by has tags no creature uses: giant", level="warning")
    assert "sling" in catalog.items


# --- TOML problems ---


def test_unknown_toml_field_is_a_warning(data_dir):
    replace(data_dir / "encounters/bandit_roadblock.toml", "lock_dc = 13", "lock_dc = 13\ntrap = true")

    catalog = load_catalog(data_dir)

    assert catalog.errors == []
    assert_issue(catalog, "unknown field(s) ignored: trap", level="warning", source="encounters/bandit_roadblock.toml")
    assert "bandit_roadblock" in catalog.encounters


def test_malformed_toml_is_reported_and_other_files_load(data_dir):
    write(data_dir / "loot_tables/broken.toml", "[table\nid = ")

    catalog = load_catalog(data_dir)

    assert_issue(catalog, "loot_tables/broken.toml: malformed TOML")
    assert "bandit_pocket" in catalog.loot_tables


@pytest.mark.parametrize(
    ("old", "new", "fragment"),
    [
        ('name = "Bandit pocket loot"\n', "", "missing required field 'name'"),
        ("rolls = 1", 'rolls = "lots"', "Invalid dice expression"),
    ],
)
def test_broken_loot_table_header_drops_table(data_dir, old, new, fragment):
    replace(data_dir / "loot_tables/bandit_pocket.toml", old, new)

    catalog = load_catalog(data_dir)

    assert_issue(catalog, f"loot_tables/bandit_pocket.toml: {fragment}")
    assert "bandit_pocket" not in catalog.loot_tables


@pytest.mark.parametrize(
    ("old", "new", "fragment"),
    [
        ("weight = 40", "weight = 0", "'weight' must be positive"),
        ("weight = 40", "weight = -3", "'weight' must be positive"),
        ("weight = 40", "weight = 1.5", "'weight' has the wrong type"),
        ('amount = "1d6 sp"', 'amount = "1d6 dollars"', "Unknown coin denomination"),
        ('amount = "1d6 sp"', 'amount = "1d0 sp"', "Dice sides must be"),
        ('type = "coins"', 'type = "treasure_map"', "unknown entry type 'treasure_map'"),
        ('item_id = "torch"', 'item_id = "torch_typo"', "unknown item id 'torch_typo'"),
        ('quantity = "1d4"', 'quantity = "some"', "Invalid dice expression"),
    ],
)
def test_bad_loot_entry_is_dropped_but_table_kept(data_dir, old, new, fragment):
    replace(data_dir / "loot_tables/bandit_pocket.toml", old, new)

    catalog = load_catalog(data_dir)

    assert_issue(catalog, fragment)
    table = catalog.loot_tables["bandit_pocket"]
    assert len(table.entries) == 4
    assert all(e.weight > 0 for e in table.entries)


def test_table_with_no_valid_entries_is_dropped(data_dir):
    write(data_dir / "loot_tables/empty.toml", '[table]\nid = "empty"\nname = "Empty"\n\n[[entries]]\nid = "x"\nweight = 0\ntype = "none"\n')

    catalog = load_catalog(data_dir)

    assert_issue(catalog, "loot_tables/empty.toml: loot table has no valid entries")
    assert "empty" not in catalog.loot_tables


def test_magic_item_rarity_without_items_is_a_warning(data_dir):
    replace(data_dir / "loot_tables/bandit_leader.toml", 'rarity = "uncommon"', 'rarity = "legendary"')

    catalog = load_catalog(data_dir)

    assert catalog.errors == []
    assert_issue(catalog, "no items match magic items with rarity 'legendary'", level="warning")
    assert any(e.rarity == "legendary" for e in catalog.loot_tables["bandit_leader"].entries)


@pytest.mark.parametrize(
    ("old", "new", "fragment"),
    [
        ('armor = "leather_armor"', 'armor = "plate_typo"', "unknown item id 'plate_typo'"),
        ("chance = 0.5", "chance = 2", "ammunition 'chance' must be between 0 and 1"),
        ('quantity = "1d20"', 'quantity = "loads"', "Invalid dice expression"),
        ('armor = "leather_armor"', "armor = []", "'armor' has the wrong type"),
        ('weapon = "scimitar"', 'weapon = ["scimitar", 3]', "'weapon' must be an item id"),
        ('backup_weapon = "shortbow"\n', "", "needs both 'weapon' (preferred) and 'backup_weapon'"),
        ('backup_weapon = "shortbow"', 'backup_weapon = "dagger"', "'backup_weapon' must be ranged to complement the melee weapon: dagger"),
        ('weapon = "scimitar"', 'weapon = ["scimitar", "longbow"]', "'weapon' mixes melee and ranged weapons"),
    ],
)
def test_bad_equipment_template_is_dropped(data_dir, old, new, fragment):
    replace(data_dir / "equipment_templates.toml", old, new)

    catalog = load_catalog(data_dir)

    assert_issue(catalog, f"equipment_templates.toml [bandit_basic]: {fragment}")
    assert "bandit_basic" not in catalog.equipment_templates
    assert "bandit_captain" in catalog.equipment_templates


@pytest.mark.parametrize(
    ("old", "new", "fragment"),
    [
        ('creature_id = "bandit"\n', 'creature_id = "orc"\n', "unknown creature id 'orc'"),
        ('equipment_template = "bandit_basic"', 'equipment_template = "nope"', "unknown equipment template 'nope'"),
        ('loot_table = "bandit_strongbox"', 'loot_table = "nope"', "unknown loot table 'nope'"),
        ('equipment_budget_gp = "1d6"', 'equipment_budget_gp = "lots"', "Invalid dice expression"),
        ("count = 4", "count = 0", "'count' must always be at least 1"),
        ("count = 4", 'count = "0d6"', "'count' must always be at least 1"),
        ("count = 4", 'count = "1d4 - 2"', "'count' must always be at least 1"),
        ("count = 4", 'count = "many"', "Invalid dice expression"),
        ("party_level = 3\n", "", "missing required field 'party_level'"),
        ('id = "toll_chest"', 'id = "bandits"', "duplicate creature group or scene cache id 'bandits'"),
        ('id = "toll_chest"', 'id = "toll#chest"', "cannot contain '#'"),
        ('name = "Bandit Roadblock"\n', "", "missing required field 'name'"),
    ],
)
def test_invalid_encounter_is_dropped(data_dir, old, new, fragment):
    replace(data_dir / "encounters/bandit_roadblock.toml", old, new)

    catalog = load_catalog(data_dir)

    assert_issue(catalog, fragment, source="encounters/bandit_roadblock.toml")
    assert "bandit_roadblock" not in catalog.encounters


def test_encounter_referencing_dropped_table_is_dropped(data_dir):
    replace(data_dir / "loot_tables/bandit_strongbox.toml", "[table]", "[table\n")

    catalog = load_catalog(data_dir)

    assert_issue(catalog, "unknown loot table 'bandit_strongbox'")
    assert "bandit_roadblock" not in catalog.encounters


def test_group_label_defaults_to_creature_name(data_dir):
    replace(data_dir / "encounters/bandit_roadblock.toml", 'label = "Bandit"\n', "")

    catalog = load_catalog(data_dir)

    assert catalog.encounters["bandit_roadblock"].creature_groups[0].label == "Bandit"


@pytest.mark.parametrize("count", ['"1d4"', '"0d6 + 1"', "2"])
def test_group_count_with_minimum_of_one_is_valid(data_dir, count):
    replace(data_dir / "encounters/bandit_roadblock.toml", "count = 4", f"count = {count}")

    assert load_catalog(data_dir).errors == []


def test_group_count_may_be_dice_and_loot_table_optional(data_dir):
    replace(data_dir / "encounters/bandit_roadblock.toml", "count = 4", 'count = "1d4 + 1"')
    replace(data_dir / "encounters/bandit_roadblock.toml", 'loot_table = "bandit_pocket"\n', "")

    catalog = load_catalog(data_dir)

    assert catalog.issues == []
    bandits = catalog.encounters["bandit_roadblock"].creature_groups[0]
    assert (bandits.count, bandits.loot_table) == ("1d4 + 1", None)


@pytest.mark.parametrize(
    ("creature", "fragment"),
    [
        ("wolf", "Wolf (beast) is not in usable_by for Longsword"),
        ("kobold", "Kobold lacks proficiency with Longsword (martial weapons)"),
        ("kobold", "Kobold lacks proficiency with Shield (shields)"),
    ],
)
def test_template_compatibility_mismatch_is_a_warning(data_dir, creature, fragment):
    replace(data_dir / "encounters/bandit_roadblock.toml", 'creature_id = "bandit_captain"', f'creature_id = "{creature}"')

    catalog = load_catalog(data_dir)

    assert catalog.errors == []
    assert_issue(catalog, fragment, level="warning", source="encounters/bandit_roadblock.toml [bandit_captain]")
    assert "bandit_roadblock" in catalog.encounters


def test_template_item_requiring_attunement_is_a_warning(data_dir):
    replace(data_dir / "equipment_templates.toml", 'shield = "shield"', 'shield = "cloak_protection"')

    catalog = load_catalog(data_dir)

    assert catalog.errors == []
    assert_issue(catalog, "Cloak of protection requires attunement", level="warning")


@pytest.mark.parametrize(
    ("entry", "fragment"),
    [
        ('weight = 1\ntype = "random_item"', "random_item needs 'category' and/or 'tag'"),
        ('weight = 1\ntype = "random_item"\ncategory = "gear"\nmax_value_gp = 0', "'max_value_gp' must be positive"),
        ('weight = 1\ntype = "random_item"\ncategory = "gear"\nquantity = "lots"', "Invalid dice expression"),
    ],
)
def test_bad_random_item_entry_is_an_error(data_dir, entry, fragment):
    write(data_dir / "loot_tables/random.toml", f'[table]\nid = "random"\nname = "R"\n\n[[entries]]\nid = "x"\n{entry}\n')

    assert_issue(load_catalog(data_dir), fragment, source="loot_tables/random.toml")


def test_random_item_with_no_matches_is_a_warning(data_dir):
    write(data_dir / "loot_tables/random.toml",
          '[table]\nid = "random"\nname = "R"\n\n[[entries]]\nid = "x"\nweight = 1\ntype = "random_item"\ncategory = "gear"\ntag = "nope"\n')

    catalog = load_catalog(data_dir)

    assert catalog.errors == []
    assert_issue(catalog, "no items match items with category 'gear' and tag 'nope'", level="warning")


def test_usage_die_and_flask_columns_are_parsed():
    catalog = load_catalog(DATA)

    assert (catalog.items["arrows"].usage_die, catalog.items["arrows"].flask) == ("d12", False)
    assert (catalog.items["flask_tonic"].usage_die, catalog.items["flask_tonic"].flask) == ("", True)
    assert catalog.items["dagger"].usage_die == "" and catalog.items["dagger"].flask is False


@pytest.mark.parametrize(
    ("entry", "fragment"),
    [
        ('weight = 1\ntype = "item"\nitem_id = "smelling_salts"\nflask = true', "item 'smelling_salts' cannot come in a flask"),
        ('weight = 1\ntype = "item"\nitem_id = "arrows"\nusage_die = "d7"', "'usage_die' must be one of"),
        ('weight = 1\ntype = "item"\nitem_id = "flask_tonic"\nflask = true\nusage_die = "d20"', "'usage_die' must be one of d4, d6, d8, d10, d12"),
        ('weight = 1\ntype = "coins"\namount = "1 gp"\nflask = true', "'flask' and 'usage_die' only apply to item and random_item"),
    ],
)
def test_bad_flask_or_usage_die_entry_is_an_error(data_dir, entry, fragment):
    write(data_dir / "loot_tables/dice.toml", f'[table]\nid = "dice"\nname = "D"\n\n[[entries]]\nid = "x"\n{entry}\n')

    assert_issue(load_catalog(data_dir), fragment, source="loot_tables/dice.toml")


def test_bad_usage_die_column_is_an_error(data_dir):
    replace(data_dir / "items/dice_and_flasks.csv", "full stack,d12,false", "full stack,d13,false")

    catalog = load_catalog(data_dir)

    assert_issue(catalog, "'usage_die' must be one of", source="items/dice_and_flasks.csv:2")


def test_backup_weapon_that_is_not_weaker_is_a_warning(data_dir):
    replace(data_dir / "equipment_templates.toml", 'backup_weapon = "shortbow"', 'backup_weapon = "longbow"')

    catalog = load_catalog(data_dir)

    assert catalog.errors == []
    assert_issue(catalog, "backup weapon Longbow is not weaker than the preferred weapon (4.5 vs 4.5 average damage)",
                 level="warning", source="equipment_templates.toml [bandit_basic]")
    assert "bandit_basic" in catalog.equipment_templates


def test_ranged_preferred_template_needs_melee_backup(data_dir):
    replace(data_dir / "equipment_templates.toml", 'weapon = "scimitar"\nbackup_weapon = "shortbow"', 'weapon = "longbow"\nbackup_weapon = "dagger"')

    catalog = load_catalog(data_dir)

    assert catalog.issues == []
    assert catalog.equipment_templates["bandit_basic"].weapon == ["longbow"]


def test_items_in_kind_folders_take_the_folder_as_source(data_dir):
    (data_dir / "items/weapons").mkdir()
    (data_dir / "items/weapons/magic.csv").write_text(
        "id,name,category,subtype,rarity,value_gp,requires_attunement,equippable,usable_by,tags\n"
        "flame_blade,Flame blade,magic_item,weapon,rare,500,false,true,any,\n")

    catalog = load_catalog(data_dir)

    assert catalog.items["flame_blade"].source == "weapons"
    assert catalog.items["dagger"].source == "weapons_armor"  # files at the top level keep their name
