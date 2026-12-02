# Data reference

The structure of the files in `data/`. See the [README](../README.md) for an overview.

## Layout

| Path | Format | One record per |
|---|---|---|
| `creatures/*.csv` | CSV | row |
| `items/<kind>/*.csv` | CSV | row; the folder is the kind of item, which quick items offer as a pill |
| `word_tables/**/*.csv` | CSV | file (the table id is the file name, unique in all subfolders), one word per row |
| `equipment_templates.toml` | TOML | `[equipment_templates.<id>]` table |
| `loot_tables/*.toml` | TOML | file (`[table]` plus `[[entries]]`) |
| `encounters/*.toml` | TOML | file (`[encounter]` plus `[[creature_groups]]` and `[[scene_caches]]`) |

- All files in a folder are merged; how records are split over files is up to you.
- Ids must be unique per record type.
- Each kind folder holds one file per source, and the prefix says which: `dnd_` files come from the dnd site (`make import-equipment`: the equipment sheet and the rules pages), `import_` files from the loot generator sheets (`make import-loot`) and `created_` files are hand-written. Imported files are overwritten on the next import, so put your own items in `created_` files.
- Put an item in the folder of what it is, magic or not: a magic sword goes in `weapons/`, a magic ring in `jewelry_and_art/`. CSV files directly in `items/` also work and count as their own kind.

## Value types

| Type | Meaning |
|---|---|
| id | lowercase identifier, unique per record type |
| list | `;`-separated in CSV, an array in TOML |
| boolean | `true`/`false`, `yes`/`no` or `1`/`0`, case-insensitive |
| dice | a plain integer or `NdM`, `NdM + K` or `NdM - K` (at most 100 dice and 1000 sides) |
| coins | dice followed by `cp`, `sp`, `ep`, `gp` or `pp` |
| die | `d4`, `d6`, `d8`, `d10`, `d12` or `d20`; where marked, a list picks one at random |

## Creatures

| Column | Required | Type | Meaning |
|---|---|---|---|
| `id` | yes | id | |
| `name` | yes | text | |
| `cr` | yes | number | challenge rating |
| `size` | yes | text | |
| `creature_type` | yes | text | matched against item `usable_by` |
| `armor_class`, `hit_points`, `speed` | yes | integer | |
| `strength` ... `charisma` | yes | integer | the six ability scores |
| `proficiencies` | yes | list | weapon and armor groups or item names, checked against template items |
| `tags` | yes | list | matched against item `usable_by` |
| `notes` | no | text | |

Recognized proficiency groups: `simple weapons`, `martial weapons`, `light armor`, `medium armor`, `heavy armor` and `shields`.

## Items

| Column | Required | Type | Meaning |
|---|---|---|---|
| `id` | yes | id | |
| `name` | yes | text | shown exactly as written |
| `plural` | no | text | used for quantities above 1 |
| `category` | yes | text | what `random_item` filters on |
| `subtype` | yes | text | for weapons and armor, the proficiency group prefix (`simple`, `martial`, `light`, `medium`, `heavy`, `shield`) |
| `rarity` | yes | text | what `magic_item` entries filter on |
| `value_gp` | yes | number | price of one item, a full stack or kit or one unit when the name has dice |
| `weight_lb` | no | number | |
| `requires_attunement` | yes | boolean | |
| `equippable` | yes | boolean | |
| `usable_by` | yes | list | creature types or tags that can use it; `any` is a wildcard |
| `tags` | yes | list | free tags; some have a meaning (below) |
| `notes` | no | text | shown when Show notes is on |
| `usage_die` | no | die | full die of a stack or kit (Varlyn usage dice) |
| `flask` | no | boolean | can be bought in a flask (Varlyn flasks) |
| `effects` | no | word table id | the item's whole effect table (a Deck of Many Things, a Chaos Weapon): every word, in order, is shown with the item |

Tags with a meaning:

| Tag | Effect |
|---|---|
| `usable` | labelled `[usable]` when the owner passes `usable_by` |
| `plot_item` | labelled `[plot item]` and never repeated on the same owner |
| `ammunition` | on a weapon: the template's ammunition is added |
| `ranged` | on a weapon: ranged kind; without it a weapon counts as melee |

`magic_item` entries only pick items with category `magic_item`.

## Word tables and name templates

An item `name` can contain placeholders and inline choices. They are filled in every time the item is generated.

| Syntax | Inserts |
|---|---|
| `[table_id]` | one weighted word from `word_tables/table_id.csv` (any subfolder) |
| `[key=value ...]` | the name of a random item matching all filters; keys are `id`, `category` and `tag`, separated by spaces |
| `{a;b;c}` | one of the options, equally likely; options may be empty and may nest (`{[metal];bone}`) |
| `{x-y}` | a whole number from x to y |

Word table columns:

| Column | Required | Type | Meaning |
|---|---|---|---|
| `text` | yes | text | the word or phrase; may be empty and may contain placeholders |
| `weight` | yes | positive integer | relative chance |
| `value_gp` | no | number | added to the item's value |
| `value_multiplier` | no | number | multiplies the item's value, default 1 |
| `notes` | no | text | added to the item's notes; may use the same syntax |

- Value: (item `value_gp` + every word's `value_gp` + every inserted item's `value_gp`) x every word's `value_multiplier`.
- Notes: extra sentences of the name, the item's `notes`, then the notes of each word and inserted item in the order they appear. The item's own `notes` are never filled in.
- Value from text: `worth 50 gp` (or sp or cp) anywhere in the result adds that value.
- Sentences: when the result has several sentences, the first is the name (without its full stop) and the rest go to the notes. A leading "a" or "an" is dropped.
- Loops: a table may refer back to itself (`[metal] and [metal]`) as long as some word does not; nesting stops after 8 levels. A table where every word leads back into itself is an error.
- Inserted item names start lowercase; the finished name starts uppercase. Empty words leave no extra spaces.
- Item filters only insert plain items (no placeholders or dice). `plural` is ignored for names with placeholders or dice.
- Other columns (category, rarity, tags, `usable_by` and so on) come from the item row, not from the inserted item.
- Variety: random picks (`random_item`, `magic_item`, quick items) weight an item by how many distinct names it can roll, from 1 for a plain item up to 20. Choices and tables add up, parts side by side multiply, `{x-y}` ranges and dice do not count.

### Dice in names

Dice in an item's own name (`NdM`, `NdM + K` or `NdM - K`) are rolled each time the item is generated: `Barley (1d4 lb)` becomes `Barley (3 lb)`. `value_gp` is then the price of one unit, and the item is worth `value_gp` times the roll (a roll below 1 counts as 1). Dice that come from word tables are left as written, since they are usually rules text ("deals 1d6 fire damage"). Dice can be combined with placeholders. The importer writes food in `1d4 lb`, spices in `1d8 oz` and daily feed `for 1d6 days`.

## Equipment templates

| Key | Required | Type | Meaning |
|---|---|---|---|
| `weapon` | no | item id or list | preferred weapon |
| `backup_weapon` | with `weapon` | item id or list | weaker weapon of the other kind (melee or ranged) |
| `armor` | no | item id or list | |
| `shield` | no | item id or list | |
| `ammunition` | no | inline table | see below |

Ammunition table:

| Key | Required | Type | Meaning |
|---|---|---|---|
| `item_id` | yes | item id | |
| `quantity` | no | dice | for items without a usage die |
| `usage_die` | no | die or list | for items with a usage die |
| `chance` | no | number 0 to 1 | default 1 |

Ammunition is only added when one of the chosen weapons has the `ammunition` tag.

## Loot tables

`[table]`:

| Key | Required | Type | Meaning |
|---|---|---|---|
| `id` | yes | id | |
| `name` | yes | text | |
| `rolls` | no | dice | independent weighted picks, default 1 |

`[[entries]]`, all with `id` (required), `weight` (required, positive integer) and `type` (required):

| `type` | Keys | Result |
|---|---|---|
| `coins` | `amount` (coins) | coins, merged per owner |
| `item` | `item_id`, `quantity` (dice), `tags` (list), `flask` (boolean), `usage_die` (die or list) | that item |
| `random_item` | `category` and/or `tag`, `max_value_gp`, `quantity`, `flask`, `usage_die` | one item matching the filters, weighted by variety |
| `magic_item` | `rarity` | one item with category `magic_item` and that rarity, weighted by variety |
| `gems` | `count` (dice), `value_each_gp` | gems |
| `none` | | nothing; the pick is used up |

`tags` on an `item` entry replaces the item's own tags.

## Encounters

`[encounter]`:

| Key | Required | Type |
|---|---|---|
| `id` | yes | id |
| `name` | yes | text |
| `party_level` | yes | integer |
| `terrain` | no | text |
| `summary` | no | text |

`[[creature_groups]]`:

| Key | Required | Type | Meaning |
|---|---|---|---|
| `id` | yes | id | no `#` |
| `creature_id` | yes | creature id | |
| `count` | no | dice | default 1; lowest result must be at least 1 |
| `label` | no | text | default: creature name |
| `role` | no | text | |
| `equipment_template` | no | template id | |
| `equipment_budget_gp` | no | dice | extra gold per creature |
| `loot_table` | no | loot table id | |

`[[scene_caches]]`:

| Key | Required | Type | Meaning |
|---|---|---|---|
| `id` | yes | id | no `#` |
| `label` | yes | text | |
| `loot_table` | yes | loot table id | |
| `lock_dc` | no | integer | |
| `notes` | no | text | |

## Validation

Problems never crash the app; they are listed at the top of the page.

| Level | Cause | Effect |
|---|---|---|
| Error | unknown `effects` table, missing required field, malformed file, bad number, boolean or dice, duplicate or unknown id, bad weight or count, incomplete or same-kind weapon pair, unfillable placeholder, choice or name dice (unknown word table, unbalanced braces or brackets, bad range, too many dice or sides, filter matching no items, word table that can never finish, duplicate word table file name) | the record and anything depending on it is left out; rolling is disabled |
| Warning | unknown field, unused `usable_by` tag, template item a creature cannot use or that needs attunement, backup weapon not weaker, empty rarity, empty encounter, `plural` on a name with placeholders | loaded as is; rolling works |
