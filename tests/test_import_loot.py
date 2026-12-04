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
    # Armor quirks depend on the item type (armor or shield), so the extras hang on each group, not on the item.
    assert armor[1] == "[magic_armor_any]"
    assert word_tables["magic_armor_any"][0][0].endswith(" [magic_extra_armor_armor]")
    notes = [w[4] for w in word_tables["magic_extra_armor_armor"]]
    assert notes[0] == "Requires [quirk_sacrifice] [quirk_intervall]."
    assert notes[1] == "Quirk: [quirk_armor_extra]."  # never a shield's quirk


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


def side_by_side(*blocks):
    """Sheet rows from side-by-side tables: ("range", header, [(weight, text)]) or ("list", header, [(name, desc)])."""
    columns, height = [], 1 + max(len(rows) for _, _, rows in blocks)
    for kind, header, rows in blocks:
        if kind == "range":
            col = [["", "", "", str(len(rows)), "", "", header]]
            col += [["", str(i + 1), "-", str(i + 1), "1", str(w), text] for i, (w, text) in enumerate(rows)]
        else:
            col = [[str(len(rows)), "", header, ""]] + [[str(i + 1), "1", name, desc] for i, (name, desc) in enumerate(rows)]
        width = len(col[0])
        col += [[""] * width] * (height - len(col))
        columns.append([row + ["", ""] for row in col])
    return [sum((c[r] for c in columns), []) for r in range(height)]


def test_magic_armor_replaces_armor_with_the_armor_type_and_shields_keep_their_names():
    tabs = {"magic": [("Armor", side_by_side(
        ("range", "Armor", [(1, "Chain mail"), (1, "Shield")]),
        ("list", "All Armors", [("Armor of Mist", "The armor turns to mist on command."), ("Armor *", "A magic armor with a bonus power.")]),
        ("list", "Heavy Armors", [("Weighty Armor", "Very heavy armor that slows you down.")]),
        ("list", "Shields", [("Animated Shield", "It floats beside you and blocks attacks.")]),
    ))]}

    word_tables, _, _ = build(tabs, set())

    assert [w[0] for w in word_tables["magic_armor_any"]] == ["[magic_armor_chain_mail]", "[magic_armor_shield]"]
    assert [w[0] for w in word_tables["magic_armor_chain_mail"]] == [
        "[magic_armor_list_chain_mail] of Mist", "[quirk_table] [magic_armor_list_chain_mail]",
        "Weighty [magic_armor_list_chain_mail]"]
    assert word_tables["magic_armor_list_chain_mail"][0][0] == "Chain Mail"
    assert word_tables["magic_armor_shield"][0][0] == "Animated Shield[magic_armor_list_shield_looks]"
    assert word_tables["magic_armor_list_shield_looks"][0][4].startswith("Appearance: ")


def test_single_use_candles_take_a_variant_and_potions_a_form_look():
    tabs = {"magic": [("Single-use", side_by_side(
        ("range", "Item", [(1, "Candle"), (1, "Potion"), (1, "Oil")]),
        ("range", "Candle variant", [(1, "torch: Burns for 1 hour.")]),
        ("range", "Form of generic item", [(1, "skull:"), (1, "potion:")]),
        ("list", "Candle", [("Vision Candle", "When burned, imparts true seeing in the area.")]),
        ("list", "Potion", [("Potion of Healing", "You regain hit points when you drink it.")]),
        ("list", "Oils, salves and liquids", [("Calming Oil", "Rub it on to calm down quickly.")]),
    ))]}

    word_tables, _, _ = build(tabs, set())

    assert word_tables["magic_single_use_candle"][0][0] == "Vision [magic_single_use_list_candle]"
    assert word_tables["magic_single_use_list_candle"][0][::4] == ["Torch", "Burns for 1 hour."]
    assert word_tables["magic_single_use_potion"][0][0] == "Potion of Healing[magic_single_use_list_potion_looks]"
    assert word_tables["magic_single_use_list_potion_looks"][0][4].startswith("Appearance: A tiny animal skull")
    in_flask, = word_tables["magic_single_use_list_potion_looks_flask"]  # a flask holds only liquids
    assert in_flask[4].startswith("Appearance: A [loot_q_liquid_texture]") or "potion" in in_flask[4]
    oil = word_tables["magic_single_use_oil"][0][0]
    assert word_tables[oil[oil.index("[") + 1:-1]][0][4].startswith("Appearance: The liquid smells")


def test_wondrous_light_is_replaced_only_in_its_group_and_other_groups_get_their_own_look():
    tabs = {"magic": [("Wondrous", side_by_side(
        ("range", "Wondrous item", [(1, "Light_Mirrors"), (1, "Container")]),
        ("list", "Light & MIrrors", [("Silent Light", "Its light makes no sound."), ("Driftglobe", "A floating glass globe.")]),
        ("list", "Container", [("Bag of Light", "A bag that glows inside."), ("Barrel of Hiding", "You fit inside it.")]),
    ))]}

    word_tables, _, _ = build(tabs, set())

    assert [w[0] for w in word_tables["magic_wondrous_any"]] == [
        "[magic_wondrous_light_and_mirrors]", "[magic_wondrous_container]"]
    light, globe = (w[0] for w in word_tables["magic_wondrous_light_and_mirrors"])
    assert light == "Silent [magic_wondrous_list_light_and_mirrors]"
    assert globe.startswith("Driftglobe[magic_wondrous_list_light_and_mirrors_looks_")
    bag, barrel = (w[0] for w in word_tables["magic_wondrous_container"])
    assert bag.startswith("Bag of Light[") and barrel.startswith("Barrel of Hiding[") and bag != barrel


def test_bonus_powers_starting_with_of_go_after_the_name():
    tabs = {"magic": [("Rod, staff & wand", side_by_side(
        ("range", "Type", [(1, "Staff")]),
        ("list", "Staffs", [("Staff *", "A staff with a bonus power.")]),
    ))], "quirk": [("Power", side_by_side(
        ("range", "Table", [(1, "Magic")]),
        ("list", "Magic", [("Glowing", "It glows."), ("of Sight", "You see far."), ("of Flight", "You fly.")]),
    ))]}

    word_tables, _, _ = build(tabs, set())

    assert [w[:2] for w in word_tables["magic_rods_staff"]] == [
        ["[quirk_table_before] Staff[magic_rods_list_staff_looks]", 1],
        ["Staff [quirk_table_after][magic_rods_list_staff_looks]", 1]]


def test_wonder_items_are_only_found_through_the_magic_rows_that_name_them():
    wonder = grid(
        ["", "", "Bag of Beans", "", "d2"],
        ["", "d2", "A {plus}bag with several large beans inside."],
        ["", "1", "Toads crawl forth."],
        ["", "2", "A tree springs up."],
    )
    magic = {"magic": [("Wondrous", side_by_side(
        ("range", "Wondrous item", [(1, "Container")]),
        ("list", "Container", [("Bag of Beans", "See DMG or the Things of Wonder sheet."),
                               ("Bag of Holding", "It holds far more than it should.")]),
    ))], "wonder": [("Misc items", wonder)]}

    word_tables, items, _ = build(magic, set())

    beans, holding = word_tables["magic_wondrous_container"]
    assert beans[4] == "A [keyword_plus] bag with several large beans inside." and beans[5] == "wonder_bag_of_beans"
    assert holding[4] == "It holds far more than it should." and len(holding) == 5
    assert [w[0] for w in word_tables["wonder_bag_of_beans"]] == ["Toads crawl forth.", "A tree springs up."]
    assert not any("wonder" in path for path in items)


def test_xxxx_in_a_sheet_text_is_a_blank_for_a_name():
    block = Block("loot", "Text", "Book title", [])

    assert convert("Travels of xxxx xxxx", block, Resolver([], Report()), Report()) == (
        "Travels of [fcg_first_name] [fcg_last_name]")


def test_bonus_power_extras_change_the_name():
    magic = side_by_side(("range", "Extra", [(1, "Bonus power")]))
    staffs = side_by_side(("range", "Type", [(1, "Staff")]), ("list", "Staffs", [("Staff of Fire", "It burns.")]))
    tabs = {"magic": [("Items", magic), ("Rod, staff & wand", staffs)], "quirk": [("Power", side_by_side(
        ("range", "Table", [(1, "Magic")]),
        ("list", "Magic", [("Glowing", "It glows in the dark."), ("of Sight", "You see far, far away.")]),
    ))]}

    word_tables, _, _ = build(tabs, set())

    assert [w[0] for w in word_tables["quirk_magic_bonus"]] == ["^Glowing^", "of Sight"]
    assert word_tables["quirk_magic_bonus"][1][4] == "Bonus power: of Sight. You see far, far away."


def test_wonder_items_without_a_description_keep_their_first_effect():
    tab = grid(
        ["", "", "Bag of Randomness"],
        ["", "d3", ""],
        ["", "1", "Dice fall to the ground."],
        ["", "2", "13 copper pieces."],
        ["", "3", "3 wooden arrows appear."],
    )

    (name, desc, effects), = wonder_blocks("Misc items", tab)

    assert (name, desc, effects[0]) == ("Bag of Randomness", "", "Dice fall to the ground.")


def test_html_line_breaks_become_sentence_breaks():
    block = Block("loot", "Misc", "Alchemical", [])

    def converted(text):
        return convert(text, block, Resolver([], Report()), Report())

    assert converted("air crystals<br>These crystals release air.") == "air crystals. These crystals release air."
    assert converted("It burns.<br><br>It glows.") == "It burns. It glows."
    assert converted("{frequency}<br>Wait...").endswith("{short;long} rest. Wait...")
    assert converted("Stuffed fox{.;mounted on a plank.}") == "Stuffed fox{.; mounted on a plank.}"


def test_skills_come_from_the_varlyn_skills_page_not_the_sheets():
    block = Block("quirk", "Power", "Mental", [])

    assert convert("proficiency in [Skill] and [_q_Skill]", block, Resolver([], Report()), Report()) == (
        "proficiency in [varlyn_skill] and [varlyn_skill]")
