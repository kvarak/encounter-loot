"""Sanity checks for the example data in data/.

Uses only the standard library and app.dice. The M2 loaders will take over
validation; until then this keeps the example files honest.
"""

import csv
import random
import tomllib
from pathlib import Path

import pytest

from app.dice import parse_amount, parse_dice, resolve_quantity, roll_dice, weighted_choice

DATA = Path(__file__).resolve().parent.parent / "data"


def load_toml(path):
    with path.open("rb") as f:
        return tomllib.load(f)


def load_csv_folder(folder):
    rows, headers = [], set()
    for path in sorted((DATA / folder).glob("*.csv")):
        with path.open(newline="") as f:
            reader = csv.DictReader(f)
            headers.add(tuple(reader.fieldnames))
            rows.extend(reader)
    return rows, headers


ITEMS, ITEM_HEADERS = load_csv_folder("items")
CREATURES, CREATURE_HEADERS = load_csv_folder("creatures")
ITEM_IDS = {row["id"] for row in ITEMS}
TABLES = {p.stem: load_toml(p) for p in (DATA / "loot_tables").glob("*.toml")}
ENCOUNTERS = {p.stem: load_toml(p) for p in (DATA / "encounters").glob("*.toml")}
TEMPLATES = load_toml(DATA / "equipment_templates.toml")["equipment_templates"]


def test_example_files_exist():
    assert ITEMS and CREATURES and TABLES and ENCOUNTERS and TEMPLATES
    assert "bandit_roadblock" in ENCOUNTERS


@pytest.mark.parametrize(("rows", "headers"), [(ITEMS, ITEM_HEADERS), (CREATURES, CREATURE_HEADERS)])
def test_csv_headers_match_and_ids_are_unique(rows, headers):
    assert len(headers) == 1
    ids = [row["id"] for row in rows]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("name", sorted(TABLES))
def test_loot_table_is_valid(name):
    table = TABLES[name]
    assert table["table"]["id"] == name
    resolve_quantity(table["table"].get("rolls", 1), random.Random(0))

    for entry in table["entries"]:
        assert entry["weight"] > 0
        match entry["type"]:
            case "coins":
                parse_amount(entry["amount"])
            case "item":
                assert entry["item_id"] in ITEM_IDS
                resolve_quantity(entry["quantity"], random.Random(0))
            case "magic_item":
                assert any(r["category"] == "magic_item" and r["rarity"] == entry["rarity"] for r in ITEMS)
            case "gems":
                parse_dice(str(entry["count"]))
                assert entry["value_each_gp"] > 0
            case "none":
                pass
            case other:
                pytest.fail(f"Unknown entry type {other!r}")


@pytest.mark.parametrize("name", sorted(TEMPLATES))
def test_equipment_template_items_exist(name):
    for slot, value in TEMPLATES[name].items():
        if slot == "ammunition":
            assert value["item_id"] in ITEM_IDS
            parse_dice(value["quantity"])
            assert 0 <= value["chance"] <= 1
        else:
            choices = value if isinstance(value, list) else [value]
            assert set(choices) <= ITEM_IDS, f"{name}.{slot}"


@pytest.mark.parametrize("name", sorted(ENCOUNTERS))
def test_encounter_references_exist(name):
    encounter = ENCOUNTERS[name]
    creature_ids = {row["id"] for row in CREATURES}
    assert encounter["encounter"]["id"] == name

    for group in encounter["creature_groups"]:
        assert group["creature_id"] in creature_ids
        assert group["equipment_template"] in TEMPLATES
        assert group["loot_table"] in TABLES
        assert group["count"] >= 1
        parse_dice(group["equipment_budget_gp"])

    for cache in encounter["scene_caches"]:
        assert cache["loot_table"] in TABLES


@pytest.mark.parametrize("name", sorted(TABLES))
def test_loot_table_rolls_without_errors(name):
    """Roll each table many times with M1 functions to prove the data is usable."""
    rng = random.Random(123)
    table = TABLES[name]
    seen = set()

    for _ in range(300):
        for _ in range(resolve_quantity(table["table"].get("rolls", 1), rng)):
            entry = weighted_choice(table["entries"], rng, weight=lambda e: e["weight"])
            seen.add(entry["id"])
            if entry["type"] == "coins":
                dice, _ = parse_amount(entry["amount"])
                assert roll_dice(dice, rng) >= 1
            elif entry["type"] == "item":
                assert resolve_quantity(entry["quantity"], rng) >= 1

    assert seen == {e["id"] for e in table["entries"]}
