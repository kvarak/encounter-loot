import random

from app.loaders import load_catalog
from app.loot_engine import LootEngine
from app.markdown_renderer import render_compact, render_full
from app.models import GeneratedEntry, LootResult, Owner
from tests.conftest import DATA


def entry(owner_id, text, usability="carried", pinned=False, n=[0]):
    n[0] += 1
    return GeneratedEntry(
        id=f"e{n[0]}", owner_id=owner_id, owner_label="", source="loot", text=text,
        usability=usability, value_gp=0, tags=[], pinned=pinned,
    )


def spec_example() -> LootResult:
    """The example from loot.md, with the hyphen title fix."""
    owners = [
        Owner("bandits#1", "Bandit 1", "creature", "bandits"),
        Owner("bandits#2", "Bandit 2", "creature", "bandits"),
        Owner("bandit_captain#1", "Bandit Captain", "creature", "bandit_captain"),
        Owner("toll_chest", "Locked strongbox beside the road", "cache", "toll_chest"),
    ]
    entries = [
        entry("bandits#1", "Scimitar"),
        entry("bandits#1", "Leather armor"),
        entry("bandits#1", "4 sp"),
        entry("bandits#2", "Shortbow"),
        entry("bandits#2", "12 arrows"),
        entry("bandits#2", "Potion of healing", "usable"),
        entry("bandits#2", "2 gp"),
        entry("bandit_captain#1", "Longsword"),
        entry("bandit_captain#1", "Shield"),
        entry("bandit_captain#1", "Potion of healing", "usable"),
        entry("bandit_captain#1", "23 gp"),
        entry("bandit_captain#1", "Silver signet ring", "plot_item"),
        entry("toll_chest", "38 gp", "cache"),
        entry("toll_chest", "2 gems worth 10 gp each", "cache"),
        entry("toll_chest", "Sealed letter", "plot_item"),
    ]
    return LootResult("r1", "bandit_roadblock", "Bandit Roadblock", owners=owners, entries=entries)


FULL = """\
# Bandit Roadblock - Loot Prep

## Bandit 1
- Scimitar
- Leather armor
- 4 sp

## Bandit 2
- Shortbow
- 12 arrows
- Potion of healing [usable]
- 2 gp

## Bandit Captain
- Longsword
- Shield
- Potion of healing [usable]
- 23 gp
- Silver signet ring [plot item]

## Locked strongbox beside the road
- 38 gp
- 2 gems worth 10 gp each
- Sealed letter [plot item]
"""

COMPACT = """\
**Bandit 1:** Scimitar, Leather armor, 4 sp

**Bandit 2:** Shortbow, 12 arrows, Potion of healing [usable], 2 gp

**Bandit Captain:** Longsword, Shield, Potion of healing [usable], 23 gp, Silver signet ring [plot item]

**Locked strongbox beside the road:** 38 gp, 2 gems worth 10 gp each, Sealed letter [plot item]
"""


def test_full_matches_spec_example():
    assert render_full(spec_example()) == FULL


def test_compact_matches_spec_example():
    assert render_compact(spec_example()) == COMPACT


def test_compact_owners_are_separated_by_blank_lines():
    paragraphs = render_compact(spec_example()).strip().split("\n\n")

    assert len(paragraphs) == 4
    assert all("\n" not in p for p in paragraphs)


def test_owner_order_follows_result_owners_not_entry_order():
    result = spec_example()
    # Owner blocks in reverse order; order within each owner unchanged.
    result.entries = [e for o in reversed(result.owners) for e in result.entries_for(o.id)]

    assert render_full(result) == FULL
    assert render_compact(result) == COMPACT


def test_pinning_does_not_change_entry_order():
    result = spec_example()
    for e in result.entries_for("bandit_captain#1"):
        e.pinned = e.text in ("Shield", "Silver signet ring")

    assert render_full(result) == FULL
    assert render_compact(result) == COMPACT


def test_only_usable_and_plot_items_are_tagged():
    owners = [Owner("a#1", "A", "creature", "a")]
    entries = [
        entry("a#1", "One", "usable"),
        entry("a#1", "Two", "plot_item"),
        entry("a#1", "Three", "carried"),
        entry("a#1", "Four", "cache"),
    ]
    result = LootResult("r", "x", "X", owners=owners, entries=entries)

    assert render_full(result).endswith("- One [usable]\n- Two [plot item]\n- Three\n- Four\n")
    assert render_compact(result) == "**A:** One [usable], Two [plot item], Three, Four\n"


def test_empty_owner_renders_nothing_of_note():
    result = LootResult("r", "x", "X", owners=[Owner("chest", "Empty chest", "cache", "chest")])

    assert render_full(result) == "# X - Loot Prep\n\n## Empty chest\n- Nothing of note\n"
    assert render_compact(result) == "**Empty chest:** Nothing of note\n"


def test_entry_text_is_used_exactly():
    owners = [Owner("a#1", "A", "creature", "a")]
    texts = ["letter from the Duke", "UPPER case", "3 x Odd-thing (big)"]
    result = LootResult("r", "x", "X", owners=owners, entries=[entry("a#1", t) for t in texts])

    assert render_full(result).endswith("".join(f"- {t}\n" for t in texts))
    assert render_compact(result) == f"**A:** {', '.join(texts)}\n"


def test_no_internal_metadata_in_output():
    result = spec_example()
    result.entries[0].pinned = True
    result.warnings["bandits#1"] = ["Bandit lacks proficiency with Scimitar"]

    for output in (render_full(result), render_compact(result)):
        assert "e1" not in output and "bandits#1" not in output
        assert "pinned" not in output.lower()
        assert "proficiency" not in output and "GM warnings" not in output


def test_optional_warnings_section():
    result = spec_example()
    result.warnings = {
        "bandit_captain#1": ["Longsword requires attunement"],
        "bandits#1": ["Bandit lacks proficiency with Scimitar", "second warning"],
    }
    expected = (
        "## GM warnings\n"
        "- Bandit 1: Bandit lacks proficiency with Scimitar\n"
        "- Bandit 1: second warning\n"
        "- Bandit Captain: Longsword requires attunement\n"
    )

    assert render_full(result, include_warnings=True) == FULL + "\n" + expected
    assert render_compact(result, include_warnings=True) == COMPACT + "\n" + expected


def test_warnings_section_omitted_when_there_are_none():
    assert render_full(spec_example(), include_warnings=True) == FULL


def test_no_owners_renders_only_the_heading():
    result = LootResult("r", "x", "Quiet Clearing")

    assert render_full(result) == "# Quiet Clearing - Loot Prep\n"
    assert render_compact(result) == ""


def test_encounter_name_comes_from_encounter_when_given():
    catalog = load_catalog(DATA)
    result = LootEngine(catalog, random.Random(1)).roll_encounter("bandit_roadblock")
    encounter = catalog.encounters["bandit_roadblock"]

    full = render_full(result, encounter)

    assert full.startswith("# Bandit Roadblock - Loot Prep\n\n## Bandit 1\n")
    assert [line[3:] for line in full.splitlines() if line.startswith("## ")] == [o.label for o in result.owners]
    assert render_compact(result, encounter).startswith("**Bandit 1:** ")


def test_notes_are_shown_only_when_requested():
    result = spec_example()
    for e in result.entries:
        e.notes = {"Scimitar": "1d8 slashing", "Potion of healing": "2d4+2 healing"}.get(e.text, "")

    assert render_full(result) == FULL
    assert render_compact(result) == COMPACT
    full = render_full(result, include_notes=True)
    assert "- Scimitar: *1d8 slashing*\n" in full
    assert "- Potion of healing [usable]: *2d4+2 healing*\n" in full
    assert "- Leather armor\n" in full
    assert "**Bandit 1:** Scimitar: *1d8 slashing*; Leather armor; 4 sp" in render_compact(result, include_notes=True)


def test_engine_entries_carry_item_notes():
    catalog = load_catalog(DATA)
    result = LootEngine(catalog, random.Random(1)).roll_encounter("bandit_roadblock")

    longsword = next(e for e in result.entries if e.item_id == "longsword")
    assert longsword.notes == catalog.items["longsword"].notes == "1d8 slashing"
    assert all(e.notes == "" for e in result.entries if e.coins)


def test_effects_tables_are_listed_with_notes_only():
    from app.markdown_renderer import _line
    from app.models import GeneratedEntry

    entry = GeneratedEntry(id="e1", owner_id="o", owner_label="O", source="cache", text="Chaos blade", usability="cache",
                           value_gp=2000, tags=[], notes="Roll a d2 on a hit.", effects=["You glow.", "You shrink."])

    assert _line(entry) == "Chaos blade"
    assert _line(entry, include_notes=True, full=True) == "Chaos blade: *Roll a d2 on a hit.*\n    - 1: You glow.\n    - 2: You shrink."
    assert _line(entry, include_notes=True) == "Chaos blade: *Roll a d2 on a hit.* (d2 effects table)"


def test_effect_tables_keep_their_own_ranges():
    from app.name_templates import effect_rows

    assert effect_rows(["01-04: Laughter", "05: Fire", "06-99 Nothing happens", "00: Something weird"]) == (
        100, [("01-04", "Laughter"), ("05", "Fire"), ("06-99", "Nothing happens"), ("00", "Something weird")])
    assert effect_rows(["Toads", "Trees", "3-6. Wild surge"]) == (6, [("1", "Toads"), ("2", "Trees"), ("3-6", "Wild surge")])
    assert effect_rows(["500 silver pieces", "Rope"]) == (2, [("1", "500 silver pieces"), ("2", "Rope")])
