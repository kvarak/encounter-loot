import random
import re
from collections import Counter

import pytest

from app.loaders import load_catalog
from app.loot_engine import GP_PER_COIN, LootEngine, UnknownIdError, coins_text
from tests.conftest import DATA, SHIPPED_DATA, replace

OWNER_IDS = ["bandits#1", "bandits#2", "bandits#3", "bandits#4", "bandit_captain#1", "toll_chest"]


def engine(catalog=None, seed=1):
    return LootEngine(catalog or load_catalog(DATA), random.Random(seed))



def write_table(data_dir, table_id, rolls, entries):
    """Write a loot table. `entries` is a list of TOML entry bodies."""
    body = f'[table]\nid = "{table_id}"\nname = "{table_id}"\nrolls = {rolls}\n'
    for n, entry in enumerate(entries, start=1):
        body += f'\n[[entries]]\nid = "e{n}"\n{entry}\n'
    (data_dir / "loot_tables" / f"{table_id}.toml").write_text(body)


def use_table_for_bandits(data_dir, table_id):
    replace(data_dir / "encounters/bandit_roadblock.toml", 'loot_table = "bandit_pocket"', f'loot_table = "{table_id}"')


def snapshot(result, owner_id):
    return [(e.id, e.text, e.pinned) for e in result.entries_for(owner_id)]


def texts(result, owner_id, source=None):
    return [e.text for e in result.entries_for(owner_id) if source is None or e.source == source]


SIGNET = 'weight = 1\ntype = "item"\nitem_id = "silver_signet_ring"\ntags = ["plot_item"]'
COINS = 'weight = 1\ntype = "coins"\namount = "1d6 gp"'
NONE = 'weight = 1\ntype = "none"'
RATIONS = 'weight = 1\ntype = "item"\nitem_id = "rations_day"'


# --- rolling an encounter ---


def test_roll_encounter_creates_owners_in_encounter_order():
    result = engine().roll_encounter("bandit_roadblock")

    assert [o.id for o in result.owners] == OWNER_IDS
    assert [o.label for o in result.owners] == [
        "Bandit 1", "Bandit 2", "Bandit 3", "Bandit 4", "Bandit Captain", "Locked strongbox beside the road",
    ]
    assert result.encounter_name == "Bandit Roadblock"
    assert [e.owner_id for e in result.entries] == sorted(
        (e.owner_id for e in result.entries), key=OWNER_IDS.index
    )


def test_unknown_encounter():
    with pytest.raises(UnknownIdError):
        engine().roll_encounter("nope")


def test_same_seed_gives_same_result():
    first = engine(seed=5).roll_encounter("bandit_roadblock", result_id="r")
    second = engine(seed=5).roll_encounter("bandit_roadblock", result_id="r")

    assert first == second


def test_entry_ids_are_unique():
    result = engine().roll_encounter("bandit_roadblock")

    ids = [e.id for e in result.entries]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("seed", range(20))
def test_bandit_equipment_follows_template(seed):
    result = engine(seed=seed).roll_encounter("bandit_roadblock")

    for n in range(1, 5):
        equipment = {e.slot: e for e in result.entries_for(f"bandits#{n}") if e.source == "equipment"}
        assert equipment["weapon"].item_id == "scimitar"
        assert equipment["backup_weapon"].item_id == "shortbow"
        assert equipment["armor"].item_id == "leather_armor"
        if "ammunition" in equipment:
            assert equipment["backup_weapon"].item_id == "shortbow"
            assert equipment["ammunition"].text.endswith("arrows") or equipment["ammunition"].text == "Arrow"
        assert len([e for e in equipment.values() if e.slot == "purse"]) <= 1


def test_captain_equipment_and_cache_has_no_equipment():
    result = engine().roll_encounter("bandit_roadblock")

    assert texts(result, "bandit_captain#1", "equipment")[:4] == ["Longsword", "Javelin", "Leather armor", "Shield"]
    assert {e.source for e in result.entries_for("toll_chest")} <= {"cache"}


def test_purse_alone_is_one_coin_entry(data_dir):
    replace(data_dir / "encounters/bandit_roadblock.toml", 'equipment_budget_gp = "1d6"', 'equipment_budget_gp = 5')
    write_table(data_dir, "nothing", 1, [NONE])
    use_table_for_bandits(data_dir, "nothing")

    result = engine(load_catalog(data_dir)).roll_encounter("bandit_roadblock")

    for n in range(1, 5):
        coins = [e for e in result.entries_for(f"bandits#{n}") if e.coins]
        assert [(c.text, c.value_gp, c.source) for c in coins] == [("5 gp", 5.0, "equipment")]


def test_all_coins_merge_into_one_entry_per_owner(data_dir):
    replace(data_dir / "encounters/bandit_roadblock.toml", 'equipment_budget_gp = "1d6"', 'equipment_budget_gp = 7')
    write_table(data_dir, "two_gold", 3, ['weight = 1\ntype = "coins"\namount = "2 gp"'])
    use_table_for_bandits(data_dir, "two_gold")

    result = engine(load_catalog(data_dir)).roll_encounter("bandit_roadblock")

    coins = [e for e in result.entries_for("bandits#1") if e.coins]
    assert [(c.text, c.value_gp, c.coins, c.slot) for c in coins] == [("13 gp", 13.0, {"gp": 13}, "coins")]


def test_mixed_denominations_merge_without_conversion():
    catalog = load_catalog(DATA)
    mixed = []
    for seed in range(40):
        result = engine(catalog, seed).roll_encounter("bandit_roadblock")
        for owner in result.owners:
            coins = [e for e in result.entries_for(owner.id) if e.coins]
            assert len(coins) <= 1
            if coins:
                c = coins[0]
                assert c.text == coins_text(c.coins)
                assert c.value_gp == round(sum(n * GP_PER_COIN[d] for d, n in c.coins.items()), 2)
                if len(c.coins) > 1:
                    mixed.append(c.text)
    assert mixed and all(re.fullmatch(r"\d+ gp, \d+ sp", t) for t in mixed)


def test_coins_text_orders_denominations():
    assert coins_text({"sp": 3, "gp": 9, "pp": 1, "cp": 0}) == "1 pp, 9 gp, 3 sp"


def test_pinned_coins_are_kept_and_fresh_coins_dropped():
    loot = engine()
    result = loot.roll_encounter("bandit_roadblock")
    coins = next(e for e in result.entries_for("bandit_captain#1") if e.coins)
    loot.toggle_pin(result, coins.id)

    for _ in range(5):
        loot.reroll_owner(result, "bandit_captain#1")

    assert [e for e in result.entries_for("bandit_captain#1") if e.coins] == [coins]


def test_dice_group_count_is_resolved_once_per_roll(data_dir):
    replace(data_dir / "encounters/bandit_roadblock.toml", "count = 4", 'count = "1d4 + 1"')
    loot = engine(load_catalog(data_dir), seed=3)

    result = loot.roll_encounter("bandit_roadblock")
    owners_before = [o.id for o in result.owners]
    loot.reroll_group(result, "bandits")
    loot.reroll_all_unpinned(result)

    bandit_count = sum(o.source_id == "bandits" for o in result.owners)
    assert 2 <= bandit_count <= 5
    assert [o.id for o in result.owners] == owners_before


def test_rolls_count_independent_picks(data_dir):
    write_table(data_dir, "triple", 3, [RATIONS])
    use_table_for_bandits(data_dir, "triple")

    result = engine(load_catalog(data_dir)).roll_encounter("bandit_roadblock")

    assert len([e for e in result.entries_for("bandits#1") if e.source == "loot"]) == 3


def test_none_consumes_a_pick_but_does_not_cancel_the_rest(data_dir):
    write_table(data_dir, "half", 3, [RATIONS, NONE])
    use_table_for_bandits(data_dir, "half")
    catalog = load_catalog(data_dir)

    counts = Counter()
    for seed in range(100):
        result = engine(catalog, seed).roll_encounter("bandit_roadblock")
        counts[len([e for e in result.entries_for("bandits#1") if e.source == "loot"])] += 1

    assert set(counts) == {0, 1, 2, 3}


def test_dice_rolls_value(data_dir):
    write_table(data_dir, "dice_rolls", '"1d3"', [RATIONS])
    use_table_for_bandits(data_dir, "dice_rolls")
    catalog = load_catalog(data_dir)

    seen = {
        len([e for e in engine(catalog, seed).roll_encounter("bandit_roadblock").entries_for("bandits#1") if e.source == "loot"])
        for seed in range(50)
    }
    assert seen == {1, 2, 3}


def test_usability_classification():
    catalog = load_catalog(DATA)
    seen = {}
    for seed in range(60):
        for entry in engine(catalog, seed).roll_encounter("bandit_roadblock").entries:
            seen.setdefault((entry.item_id or entry.tags[0], entry.owner_id == "toll_chest"), entry.usability)

    assert seen[("potion_healing", False)] == "usable"
    assert seen[("silver_signet_ring", False)] == "plot_item"
    assert seen[("sealed_letter", True)] == "plot_item"
    assert seen[("coins", True)] == "cache"
    assert seen[("gems", True)] == "cache"
    assert seen[("longsword", False)] == "carried"
    assert seen[("coins", False)] == "carried"


def test_magic_item_with_empty_pool_rolls_nothing(data_dir):
    write_table(data_dir, "legendary", 3, ['weight = 1\ntype = "magic_item"\nrarity = "legendary"'])
    use_table_for_bandits(data_dir, "legendary")

    result = engine(load_catalog(data_dir)).roll_encounter("bandit_roadblock")

    assert [e for e in result.entries_for("bandits#1") if e.source == "loot"] == []


def test_magic_item_picks_from_rarity_pool(data_dir):
    write_table(data_dir, "magic", 5, ['weight = 1\ntype = "magic_item"\nrarity = "common"'])
    use_table_for_bandits(data_dir, "magic")

    result = engine(load_catalog(data_dir)).roll_encounter("bandit_roadblock")

    loot = [e.item_id for e in result.entries if e.source == "loot" and e.owner_id.startswith("bandits#")]
    catalog = load_catalog(data_dir)
    common = {i.id for i in catalog.items.values() if i.category == "magic_item" and i.rarity == "common"}
    assert loot and set(loot) <= common


def test_quantities_and_values():
    result = engine(seed=4).roll_encounter("bandit_roadblock")

    for entry in result.entries:
        if entry.slot == "ammunition":
            assert entry.text == f"{entry.quantity} arrows" or entry.quantity == 1
            assert entry.value_gp == round(0.05 * entry.quantity, 2)
        if entry.coins:
            assert entry.value_gp == round(sum(n * GP_PER_COIN[d] for d, n in entry.coins.items()), 2)


# --- duplicate plot items (A3) ---


def test_plot_item_is_not_duplicated_within_one_owner(data_dir):
    write_table(data_dir, "rings", 3, [SIGNET])
    use_table_for_bandits(data_dir, "rings")

    result = engine(load_catalog(data_dir)).roll_encounter("bandit_roadblock")

    for n in range(1, 5):
        assert [e.item_id for e in result.entries_for(f"bandits#{n}") if e.source == "loot"] == ["silver_signet_ring"]


def test_plot_item_skip_continues_with_remaining_rolls(data_dir):
    write_table(data_dir, "ring_and_rations", 6, [SIGNET, RATIONS])
    use_table_for_bandits(data_dir, "ring_and_rations")
    catalog = load_catalog(data_dir)

    rations_after_ring = False
    for seed in range(20):
        loot = [e for e in engine(catalog, seed).roll_encounter("bandit_roadblock").entries_for("bandits#1") if e.source == "loot"]
        items = [e.item_id for e in loot]
        assert items.count("silver_signet_ring") <= 1
        if "silver_signet_ring" in items and "rations_day" in items[items.index("silver_signet_ring") + 1:]:
            rations_after_ring = True
    assert rations_after_ring


# --- pinning and rerolling ---


def test_acceptance_pinned_plot_item_survives_captain_reroll(data_dir):
    # Ring-heavy table so the reroll almost certainly rolls the ring again.
    write_table(data_dir, "captain_ring", 3, [SIGNET.replace("weight = 1", "weight = 9"), COINS])
    replace(data_dir / "encounters/bandit_roadblock.toml", 'loot_table = "bandit_leader"', 'loot_table = "captain_ring"')
    catalog = load_catalog(data_dir)

    for seed in range(20):
        loot = engine(catalog, seed)
        # 1. Roll the encounter.
        result = loot.roll_encounter("bandit_roadblock")
        ring = next((e for e in result.entries_for("bandit_captain#1") if e.item_id == "silver_signet_ring"), None)
        if ring is None:
            continue
        others = {o: snapshot(result, o) for o in OWNER_IDS if o != "bandit_captain#1"}

        # 2. Pin the plot item. 3. Reroll the captain.
        loot.toggle_pin(result, ring.id)
        loot.reroll_owner(result, "bandit_captain#1")

        captain = result.entries_for("bandit_captain#1")
        # 4. The plot item remains.
        assert ring in captain and ring.pinned
        # 5. No second identical plot item.
        assert [e.item_id for e in captain].count("silver_signet_ring") == 1
        # 6. All other owners are unchanged.
        assert {o: snapshot(result, o) for o in others} == others
        return
    pytest.fail("no seed produced a signet ring")


def test_plot_item_may_repeat_across_owners(data_dir):
    write_table(data_dir, "rings", 1, [SIGNET])
    use_table_for_bandits(data_dir, "rings")
    loot = engine(load_catalog(data_dir))

    result = loot.roll_encounter("bandit_roadblock")
    loot.reroll_all_unpinned(result)

    for n in range(1, 5):
        assert "Silver signet ring" in texts(result, f"bandits#{n}")


def test_reroll_replaces_unpinned_entries():
    loot = engine()
    result = loot.roll_encounter("bandit_roadblock")
    before = {e.id for e in result.entries_for("bandits#2")}

    loot.reroll_owner(result, "bandits#2")

    after = {e.id for e in result.entries_for("bandits#2")}
    assert after and not before & after


def test_pinning_never_reorders_entries():
    loot = engine()
    result = loot.roll_encounter("bandit_roadblock")
    before = [e.id for e in result.entries]

    for entry in result.entries[::3]:
        loot.toggle_pin(result, entry.id)

    assert [e.id for e in result.entries] == before


def test_reroll_keeps_natural_order_and_owner_order(data_dir):
    write_table(data_dir, "ring_and_rations", 3, [SIGNET, RATIONS])
    replace(data_dir / "encounters/bandit_roadblock.toml", 'loot_table = "bandit_leader"', 'loot_table = "ring_and_rations"')
    loot = engine(load_catalog(data_dir))
    result = loot.roll_encounter("bandit_roadblock")
    captain = result.entries_for("bandit_captain#1")
    armor = next(e for e in captain if e.slot == "armor")
    loot_entry = next(e for e in captain if e.source == "loot")
    loot.toggle_pin(result, armor.id)
    loot.toggle_pin(result, loot_entry.id)

    loot.reroll_owner(result, "bandit_captain#1")

    captain = result.entries_for("bandit_captain#1")
    # Pinned armor stays in the armor position, after the fresh weapon; pinned loot stays among the loot.
    assert [e.slot for e in captain[:5]] == ["weapon", "backup_weapon", "armor", "shield", "coins"]
    assert captain[2] is armor
    assert captain[5] is loot_entry and all(e.source == "loot" for e in captain[5:])
    assert [e.owner_id for e in result.entries] == sorted((e.owner_id for e in result.entries), key=OWNER_IDS.index)


def test_pinned_equipment_slot_is_not_filled_twice():
    loot = engine()
    result = loot.roll_encounter("bandit_roadblock")
    for entry in result.entries_for("bandits#1"):
        if entry.slot in ("weapon", "armor"):
            loot.toggle_pin(result, entry.id)

    for _ in range(10):
        loot.reroll_owner(result, "bandits#1")

    slots = Counter(e.slot for e in result.entries_for("bandits#1") if e.slot)
    assert slots["weapon"] == 1 and slots["armor"] == 1


def test_reroll_group_only_touches_that_group():
    loot = engine()
    result = loot.roll_encounter("bandit_roadblock")
    captain, chest = snapshot(result, "bandit_captain#1"), snapshot(result, "toll_chest")
    bandit_ids = {e.id for e in result.entries if e.owner_id.startswith("bandits#")}

    loot.reroll_group(result, "bandits")

    assert snapshot(result, "bandit_captain#1") == captain
    assert snapshot(result, "toll_chest") == chest
    assert not bandit_ids & {e.id for e in result.entries if e.owner_id.startswith("bandits#")}


def test_reroll_all_unpinned_keeps_every_pin():
    loot = engine()
    result = loot.roll_encounter("bandit_roadblock")
    pinned = [result.entries_for(o)[0] for o in OWNER_IDS if result.entries_for(o)]
    for entry in pinned:
        loot.toggle_pin(result, entry.id)

    loot.reroll_all_unpinned(result)

    assert all(entry in result.entries for entry in pinned)
    assert {e.id for e in result.entries if e.pinned} == {e.id for e in pinned}


def test_pin_all_and_unpin_all_for_owner():
    loot = engine()
    result = loot.roll_encounter("bandit_roadblock")

    loot.set_pins_for_owner(result, "bandit_captain#1", True)
    pinned = snapshot(result, "bandit_captain#1")
    loot.reroll_owner(result, "bandit_captain#1")

    assert snapshot(result, "bandit_captain#1") == pinned
    loot.set_pins_for_owner(result, "bandit_captain#1", False)
    assert not any(e.pinned for e in result.entries)


def test_fully_pinned_owner_is_untouched_by_reroll_all():
    loot = engine()
    result = loot.roll_encounter("bandit_roadblock")
    loot.set_pins_for_owner(result, "bandits#1", True)
    finished = snapshot(result, "bandits#1")

    for _ in range(5):
        loot.reroll_all_unpinned(result)

    assert snapshot(result, "bandits#1") == finished


def test_owner_with_no_entries_is_rerolled(data_dir):
    write_table(data_dir, "nothing", 1, [NONE])
    replace(data_dir / "encounters/bandit_roadblock.toml", 'loot_table = "bandit_strongbox"', 'loot_table = "nothing"')
    loot = engine(load_catalog(data_dir))
    result = loot.roll_encounter("bandit_roadblock")
    assert result.entries_for("toll_chest") == []

    loot.reroll_owner(result, "toll_chest")

    assert result.entries_for("toll_chest") == []


def test_toggle_pin_flips_state():
    loot = engine()
    result = loot.roll_encounter("bandit_roadblock")
    entry = result.entries[0]

    assert loot.toggle_pin(result, entry.id).pinned is True
    assert loot.toggle_pin(result, entry.id).pinned is False


def test_delete_removes_pinned_entry():
    loot = engine()
    result = loot.roll_encounter("bandit_roadblock")
    entry = result.entries[0]
    loot.toggle_pin(result, entry.id)

    loot.delete_entry(result, entry.id)

    assert entry not in result.entries


def test_reset_draft_clears_pins_and_keeps_result_id():
    loot = engine()
    result = loot.roll_encounter("bandit_roadblock")
    loot.set_pins_for_owner(result, "bandits#1", True)
    old_ids = {e.id for e in result.entries}

    fresh = loot.reset_draft(result)

    assert fresh.id == result.id
    assert not any(e.pinned for e in fresh.entries)
    assert [o.id for o in fresh.owners] == OWNER_IDS
    ids = [e.id for e in fresh.entries]
    assert ids and len(ids) == len(set(ids))
    assert old_ids  # ids may repeat across drafts; pins do not


@pytest.mark.parametrize(
    "action",
    [
        lambda loot, r: loot.reroll_owner(r, "bandits#9"),
        lambda loot, r: loot.reroll_group(r, "goblins"),
        lambda loot, r: loot.reroll_group(r, "toll_chest"),
        lambda loot, r: loot.set_pins_for_owner(r, "nope", True),
        lambda loot, r: loot.toggle_pin(r, "e9999"),
        lambda loot, r: loot.delete_entry(r, "e9999"),
    ],
)
def test_unknown_ids_raise(action):
    loot = engine()
    result = loot.roll_encounter("bandit_roadblock")

    with pytest.raises(UnknownIdError):
        action(loot, result)


# --- compatibility warnings ---


def test_incompatible_equipment_is_generated_with_a_warning(data_dir):
    replace(data_dir / "encounters/bandit_roadblock.toml", 'creature_id = "bandit_captain"', 'creature_id = "wolf"')
    loot = engine(load_catalog(data_dir))

    result = loot.roll_encounter("bandit_roadblock")

    assert texts(result, "bandit_captain#1", "equipment")[:4] == ["Longsword", "Javelin", "Leather armor", "Shield"]
    warnings = result.warnings["bandit_captain#1"]
    assert "Wolf (beast) is not in usable_by for Longsword" in warnings
    assert "bandits#1" not in result.warnings


def test_warnings_follow_entries_after_delete(data_dir):
    replace(data_dir / "encounters/bandit_roadblock.toml", 'creature_id = "bandit_captain"', 'creature_id = "wolf"')
    loot = engine(load_catalog(data_dir))
    result = loot.roll_encounter("bandit_roadblock")

    for entry in [e for e in result.entries_for("bandit_captain#1") if e.source == "equipment" and e.item_id]:
        loot.delete_entry(result, entry.id)

    assert "bandit_captain#1" not in result.warnings


def test_shipped_data_loads_without_issues():
    catalog = load_catalog(SHIPPED_DATA)

    assert catalog.issues == []
    assert catalog.encounters


@pytest.mark.parametrize("encounter_id", sorted(load_catalog(SHIPPED_DATA).encounters))
def test_every_shipped_encounter_rolls_cleanly(encounter_id):
    from app.markdown_renderer import render_full

    catalog = load_catalog(SHIPPED_DATA)
    for seed in range(10):
        result = engine(catalog, seed).roll_encounter(encounter_id)
        assert result.warnings == {}
        assert render_full(result).startswith(f"# {catalog.encounters[encounter_id].name} - Loot Prep")


def test_random_item_picks_only_matching_items(data_dir):
    write_table(data_dir, "cheap_gear", 6, ['weight = 1\ntype = "random_item"\ncategory = "gear"\nmax_value_gp = 0.5\nquantity = "1d2"'])
    use_table_for_bandits(data_dir, "cheap_gear")
    catalog = load_catalog(data_dir)
    allowed = {i.id for i in catalog.items.values() if i.category == "gear" and i.value_gp <= 0.5}

    picked = Counter()
    for seed in range(20):
        for e in engine(catalog, seed).roll_encounter("bandit_roadblock").entries:
            if e.source == "loot" and e.owner_id.startswith("bandits#"):
                assert e.item_id in allowed and 1 <= e.quantity <= 2
                picked[e.item_id] += 1

    assert set(picked) == allowed and len(allowed) > 1


def test_random_item_can_filter_by_tag_only(data_dir):
    write_table(data_dir, "ranged", 4, ['weight = 1\ntype = "random_item"\ntag = "ranged"'])
    use_table_for_bandits(data_dir, "ranged")
    catalog = load_catalog(data_dir)

    result = engine(catalog).roll_encounter("bandit_roadblock")

    loot = [e for e in result.entries if e.source == "loot" and e.owner_id.startswith("bandits#")]
    assert loot and all("ranged" in catalog.items[e.item_id].tags for e in loot)


# --- usage dice and flasks ---

from app.models import AVERAGE_USES, FLASK_COST  # noqa: E402


def test_usage_die_stack_is_one_entry_with_a_die_and_scaled_value(data_dir):
    write_table(data_dir, "stacks", 1, ['weight = 1\ntype = "item"\nitem_id = "arrows"\nquantity = 5'])
    use_table_for_bandits(data_dir, "stacks")
    catalog = load_catalog(data_dir)

    dice = set()
    for seed in range(40):
        for e in engine(catalog, seed).roll_encounter("bandit_roadblock").entries_for("bandits#1"):
            if e.item_id == "arrows" and e.source == "loot":
                assert e.text == f"Arrows (usage die {e.usage_die})" and e.quantity == 1
                assert e.value_gp == round(AVERAGE_USES[e.usage_die] / AVERAGE_USES["d12"], 2)
                dice.add(e.usage_die)
    assert dice == {"d4", "d6", "d8", "d10", "d12"}


def test_requested_usage_die_is_used(data_dir):
    write_table(data_dir, "stacks", 1, ['weight = 1\ntype = "item"\nitem_id = "blowgun_needles"\nusage_die = ["d20"]'])
    use_table_for_bandits(data_dir, "stacks")

    result = engine(load_catalog(data_dir)).roll_encounter("bandit_roadblock")

    needles = [e for e in result.entries_for("bandits#1") if e.item_id == "blowgun_needles"]
    assert [(e.text, e.value_gp) for e in needles] == [("Blowgun needles (usage die d20)", 1.0)]


def test_template_ammunition_uses_usage_die(data_dir):
    replace(data_dir / "equipment_templates.toml", 'ammunition = { item_id = "arrow", quantity = "1d20", chance = 0.5 }',
            'ammunition = { item_id = "arrows", usage_die = ["d6", "d8"], chance = 1.0 }')
    catalog = load_catalog(data_dir)

    for seed in range(20):
        for e in engine(catalog, seed).roll_encounter("bandit_roadblock").entries:
            if e.slot == "ammunition":
                assert e.item_id == "arrows" and e.usage_die in ("d6", "d8")
                assert e.text == f"Arrows (usage die {e.usage_die})"


def test_flask_entry(data_dir):
    write_table(data_dir, "flasks", 1, ['weight = 1\ntype = "item"\nitem_id = "flask_tonic"\nflask = true'])
    use_table_for_bandits(data_dir, "flasks")
    catalog = load_catalog(data_dir)

    seen = set()
    for seed in range(30):
        for e in engine(catalog, seed).roll_encounter("bandit_roadblock").entries_for("bandits#1"):
            if e.item_id == "flask_tonic":
                assert e.text == f"Flask of flask tonic (usage die {e.usage_die})"
                assert e.value_gp == 30 * FLASK_COST[e.usage_die]
                seen.add(e.usage_die)
    assert seen == set(FLASK_COST)


def test_random_item_flask_only_picks_flask_items(data_dir):
    write_table(data_dir, "flasks", 4, ['weight = 1\ntype = "random_item"\ncategory = "herbal"\nflask = true'])
    use_table_for_bandits(data_dir, "flasks")
    catalog = load_catalog(data_dir)

    loot = [e for e in engine(catalog).roll_encounter("bandit_roadblock").entries if e.source == "loot" and e.owner_id.startswith("bandits#")]
    assert loot and all(e.item_id == "flask_tonic" and e.text.startswith("Flask of") for e in loot)


def test_flask_item_without_flask_option_is_a_single_vial(data_dir):
    write_table(data_dir, "vials", 1, ['weight = 1\ntype = "item"\nitem_id = "flask_tonic"\nquantity = 2'])
    use_table_for_bandits(data_dir, "vials")

    result = engine(load_catalog(data_dir)).roll_encounter("bandit_roadblock")

    vials = [e for e in result.entries_for("bandits#1") if e.item_id == "flask_tonic"]
    assert [(e.text, e.value_gp, e.usage_die) for e in vials] == [("2 x Flask tonic", 60.0, None)]


def test_every_armed_creature_gets_preferred_and_backup_weapon():
    from app.validation import average_damage, is_ranged

    catalog = load_catalog(DATA)
    result = engine(catalog).roll_encounter("bandit_roadblock")

    for owner in result.owners:
        if owner.kind != "creature":
            continue
        weapons = {e.slot: catalog.items[e.item_id] for e in result.entries_for(owner.id) if e.slot in ("weapon", "backup_weapon")}
        assert set(weapons) == {"weapon", "backup_weapon"}
        assert is_ranged(weapons["weapon"]) != is_ranged(weapons["backup_weapon"])
        assert average_damage(weapons["weapon"]) > average_damage(weapons["backup_weapon"])


def test_ammunition_comes_with_a_ranged_backup_weapon(data_dir):
    replace(data_dir / "equipment_templates.toml", 'quantity = "1d20", chance = 0.5', 'quantity = "1d20", chance = 1.0')
    result = engine(load_catalog(data_dir)).roll_encounter("bandit_roadblock")

    for n in range(1, 5):
        slots = [e.slot for e in result.entries_for(f"bandits#{n}") if e.slot]
        assert slots[:4] == ["weapon", "backup_weapon", "armor", "ammunition"]


def test_pinned_backup_weapon_is_kept_and_not_doubled():
    loot = engine()
    result = loot.roll_encounter("bandit_roadblock")
    backup = next(e for e in result.entries_for("bandit_captain#1") if e.slot == "backup_weapon")
    loot.toggle_pin(result, backup.id)

    loot.reroll_owner(result, "bandit_captain#1")

    captain = result.entries_for("bandit_captain#1")
    assert [e for e in captain if e.slot == "backup_weapon"] == [backup]
    assert [e.slot for e in captain[:2]] == ["weapon", "backup_weapon"]
