from app.importers.loot import Block, Report, Resolver, base_name, build, convert, find_blocks, repair_braces, wonder_blocks


def grid(*rows):
    return [list(r) for r in rows]


# Two side-by-side blocks: a range block with a weight column, and one with single numbers, names and descriptions.
TAB = grid(
    ["", "", "", "100", "", "", "Metal", "", "", "3", "", "Quirk"],
    ["", "1", "-", "60", "60", "6", "iron", "", "", "1", "1", "Abyssal", "Made for a demon."],
    ["", "61", "-", "99", "39", "4", "[metal] and [metal]", "", "", "2", "1", "Ancient", "Inscribed with runes."],
    ["", "", "", "100", "1", "1", "{gold;silver} {plus}", "", "", "3", "1", "Awkward", "Awkward use."],
)


def test_blocks_are_found_with_headers_weights_and_descriptions():
    metal, quirk = find_blocks("loot", "Tables", TAB)

    assert (metal.header, [e.weight for e in metal.entries]) == ("Metal", [60, 39, 1])
    assert metal.entries[1].text == "[metal] and [metal]"
    assert quirk.header == "Quirk"
    assert [(e.text, e.desc) for e in quirk.entries][0] == ("Abyssal", "Made for a demon.")


def test_attunement_column():
    tab = grid(
        ["", "", "", "2", "", "", "Belt", "", "Att."],
        ["", "1", "-", "1", "1", "1", "Belt of Dwarvenkind", "Here", "Yes", "You gain darkvision and resistance to poison."],
        ["", "2", "-", "2", "1", "1", "Belt of Holding", "DMG", "-", "Holds a lot more than it should for a belt."],
    )

    belt, = find_blocks("magic", "Clothing", tab)

    assert [(e.text, e.att) for e in belt.entries] == [("Belt of Dwarvenkind", True), ("Belt of Holding", False)]
    assert belt.entries[0].desc.startswith("You gain darkvision")


def test_references_keywords_and_fallbacks_are_converted():
    blocks = find_blocks("loot", "Container", grid(
        ["", "", "", "2", "", "", "Container - hard"],
        ["", "1", "-", "2", "2", "1", "box"],
        ["", "", "", "", "", "", ""],
        ["", "", "", "2", "", "", "Inside - Liquid"],
        ["", "1", "-", "2", "2", "1", "wine"],
    ))
    report = Report()
    resolver = Resolver(blocks, report)
    block = Block("loot", "Container", "Test", [])

    text = convert("A [containerHard] with [containerInsideLiquid], [_w_Color] and {plus}<i>shiny</i> [Party Number] "
                   "of {deity}, casting {spell,2}. {frequency}", block, resolver, report)

    assert text == ("A [loot_container_hard] with [loot_inside_liquid], (color) and [keyword_plus] shiny "
                    "(Party Number) of [deity], casting [spells_level_2]. This power can be used "
                    "{once;twice;three times} between each {short;long} rest.")
    assert list(report.unresolved) == ["_w_Color", "Party Number"]  # no Wild sheet in this test


def test_build_makes_entry_items_and_loops_with_a_way_out():
    tabs = {"pockets": [("Loot", grid(
        ["Found on looted humanoids"],
        ["", "", "", "10", "", "", "Poor / Common People"],
        ["", "1", "-", "9", "9", "1", "{brass;tin} ring", "Trinkets"],
        ["", "10", "-", "10", "1", "1", "medal worth {1-5}0 gp"],
    ))], "loot": [("Tables", TAB)]}

    word_tables, items, report = build(tabs, set())

    assert items["trinkets_and_junk/import_pocket_finds.csv"][0][:2] == ["pocket_find_poor", "[pockets_poor_common_people]"]
    assert [w[0] for w in word_tables["pockets_poor_common_people"]] == ["{brass;tin} ring", "medal worth {1-5}0 gp"]
    assert [w[0] for w in word_tables["loot_metal"]][1] == "[loot_metal] and [loot_metal]"
    assert not report.unresolved


def test_wonder_items_keep_their_description_and_effects():
    tab = grid(
        ["", "", "Bag of Beans", "", "d3"],
        ["", "d2", "Several large beans inside."],
        ["", "1", "Toads crawl forth."],
        ["", "2", "A tree springs up."],
    )

    (name, desc, effects), = wonder_blocks("Misc items", tab)

    assert (name, desc, effects) == ("Bag of Beans", "Several large beans inside.", ["Toads crawl forth.", "A tree springs up."])


def test_duplicate_equipment_is_matched_without_amounts():
    assert base_name("Barley (1d4 lb)") == base_name("Barley")


def test_broken_braces_are_repaired_without_losing_references():
    assert repair_braces("contains ([a];the book - {[b];[c]}}. {; The [d].}") == "contains {[a];the book - {[b];[c]}}. {; The [d].}"
    assert repair_braces("a stray } and an open { brace") == "a stray  and an open  brace"
    assert repair_braces("a [lost bracket and [b]") == "a lost bracket and [b]"


def test_descriptions_are_found_whatever_the_source_column_says():
    tab = grid(
        ["", "", "", "2", "", "", "Ring", "", "Att."],
        ["", "1", "-", "1", "1", "1", "Ring of Vision", "UA", "Yes", "You can see in all directions at once."],
        ["", "2", "-", "2", "1", "1", "Ring of Echoes", "XGtE", "-", "Your voice repeats itself a moment later."],
    )

    ring, = find_blocks("magic", "Jewelery", tab)

    assert [(e.text, e.desc, e.att) for e in ring.entries] == [
        ("Ring of Vision", "You can see in all directions at once.", True),
        ("Ring of Echoes", "Your voice repeats itself a moment later.", False)]


def test_magic_extras_chain_the_quirk_tables_per_kind_of_item():
    magic = grid(
        ["", "", "", "100", "", "", "Extra"],
        ["", "1", "-", "50", "50", "1", "Requires [Sacrifice]"],
        ["", "51", "-", "100", "50", "1", "[Type specific table]"],
        ["", "", "", "", "", "", ""],
        ["", "", "", "2", "", "", "Belt", "", "Att."],
        ["", "1", "-", "1", "1", "1", "Belt of Strength", "Here", "Yes", "Your Strength score becomes 19."],
        ["", "2", "-", "2", "1", "1", "Belt of Holding", "Here", "-", "It holds far more than a belt should."],
    )
    quirk = grid(
        ["", "", "", "2", "", "", "Sacrifice", "", "", "", "", "2", "", "", "Intervall", "", "", "", "", "2", "", "", "Armor Extra"],
        ["", "1", "-", "2", "2", "1", "sacrifice a gold coin", "", "", "1", "-", "2", "2", "1", "once per day", "", "", "1", "-", "2", "2", "1", "Absorbent"],
    )
    tabs = {"magic": [("Items", magic[:3]), ("Armor", magic[3:])], "quirk": [("Start", quirk)]}

    word_tables, items, _ = build(tabs, set())

    armor, = items["armor/import_magic_finds.csv"]
    assert armor[1] == "[magic_armor_any][magic_extra_armor]"
    notes = [w[4] for w in word_tables["magic_extra_armor"]]
    assert notes[0] == "Requires [quirk_sacrifice] [quirk_intervall]."
    assert notes[1] == "Quirk: {[quirk_armor_extra];[quirk_armor_extra];(Shield Extra)}."  # no Shield Extra table here


def test_shared_word_lists_spells_and_plus_come_from_roberts_sheets_and_generator():
    tabs = {
        "loot": [("Tables", grid(
            ["", "", "", "10", "", "", "Trinket"],
            ["", "1", "-", "10", "10", "1", "a [_w_Color] ring of {spell,1}{plus}"],
        ))],
        "wild": [("Adjective", grid(
            ["", "", "", "2", "", "", "Color"],
            ["", "1", "-", "1", "1", "1", "red"],
            ["", "2", "-", "2", "1", "1", "blue"],
        ))],
        "spells": [("Spells", grid(["Name", "Level"], ["Shield", "1"], ["Fireball", "3"], ["Sleep", "1"]))],
    }

    word_tables, _, report = build(tabs, set())

    assert word_tables["loot_trinket"][0][0].strip() == "a [wild_color] ring of [spells_level_1][keyword_plus]"
    assert [w[0] for w in word_tables["wild_color"]] == ["red", "blue"]
    assert [w[0] for w in word_tables["spells_level_1"]] == ["Shield", "Sleep"]
    assert [w[1] for w in word_tables["keyword_plus"]] == [1, 10, 100, 389]  # +3, +2, +1 or nothing, in 500
    assert not report.unresolved


def test_magic_weapons_replace_weapon_with_a_weapon_of_the_rolled_group():
    tabs = {"magic": [("Weapon", grid(
        ["", "", "", "1", "", "", "Weapon Type", "", "", "5", "", "All Weapons", "", "", "", "", "", "1", "", "", "Bludgeoning"],
        ["", "1", "-", "1", "1", "1", "Bludgeoning", "", "", "2", "2", "Weapon of Venom", "Coated in poison.",
         "", "", "1", "-", "1", "1", "1", "Mace"],
        ["", "", "", "", "", "", "", "", "", "5", "3", "Arcane Weapon", "Channels magic.", "", "", "", "", "", "", "", ""],
    ))]}

    word_tables, _, _ = build(tabs, set())

    assert word_tables["magic_weapon_any"] == [["[magic_weapon_bludgeoning]", 1, "", "", ""]]
    assert [w[0] for w in word_tables["magic_weapon_bludgeoning"]] == [
        "[magic_weapon_list_bludgeoning] of Venom", "Arcane [magic_weapon_list_bludgeoning]"]
    assert word_tables["magic_weapon_list_bludgeoning"][0][0] == "Mace"
    assert word_tables["magic_weapon_list_bludgeoning"][0][4].startswith("Appearance: ")
