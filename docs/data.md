# Data reference

The structure of the files in `data/`. See the [README](../README.md) for an overview.

## Layout

| Path | Format | One record per |
|---|---|---|
| `items/<kind>/*.csv` | CSV | row; the folder is the kind of item, which quick items offer as a pill |
| `word_tables/**/*.csv` | CSV | file (the table id is the file name, unique in all subfolders), one word per row |

- All files in a folder are merged; how records are split over files is up to you.
- Item ids and word table ids must be unique.
- Each kind folder holds one file per source, and the prefix says which: `dnd_` files come from the dnd site (the equipment sheet and the rules pages), `import_` files and `word_tables/imported/` from the loot generator sheets and `created_` files are converted once from open sources (Open5e, FCG) or custom. Only the `created_` files are committed; the imported ones are fetched at run time (see [deployment.md](deployment.md#run-time-import)) and replaced on every import, so put your own items in `created_` files.
- `created_open5e.csv` files and `word_tables/open5e/` were converted once from Open5e and the Black Flag Reference Document (see [OPEN5E.md](../data/OPEN5E.md) for sources and licenses). Magic items are words in one table per kind (`open5e_weapons`, `open5e_wondrous` and so on) behind one template item per kind (`[open5e_wondrous]`), so together they make up about a third of magic picks; attunement and the source book are in the notes. Duplicates of names already in the data were left out.
- The file name also says where an item comes from, which quick items offers as source pills: `dnd_` Varlyn, `import_` Loot sheets, `created_open5e` Open5e, `created_fcg` FCG and any other file Custom.
- `created_fcg.csv` files and `word_tables/fcg/` hold the loot lines (one template in Trinkets and junk) and magic weapon powers (one template in Weapons: a Varlyn weapon plus a school and power level whose notes roll an effect) from Fantasy Content Generator (MIT, see [FCG.md](../data/FCG.md)). Their gods come from `deity` (all 158 Varlyn gods: Golarion, dragon, Celtic, Egyptian, Norse, dwarven, elven, gnomish, halfling and kunek, from the deity tables on the dnd site's Pantheons and folk pages; weighted like Robert's generator: a pantheon first (Golarion 70%, Norse 5%, dwarven, elven, gnome, halfling, Celtic and Egyptian 4% each, other 1%), then the god by his weight in that pantheon's list; Varlyn gods he does not list get the lowest weight of their pantheon), `deity_evil` (the evil ones) and `deity_death` (those whose portfolio has death, the dead, the underworld, murder or poison).
- The loot sheets refer to shared word lists (`[_w_Color]`, `[_w_CreatureUndead]` and so on) kept in Robert's Wild sheet, and to `{spell,N}` from his Spells sheet; both sheets are imported too. Keywords are filled in like his own generator (the `parse` function of its Apps Script): `{plus}` adds +1, +2 or +3 (100, 10 and 1 in 500, otherwise nothing), `{frequency}` says "This power can be used once, twice or three times between each short or long rest.", `{damageType}` picks one of the 13 damage types and `{stat}` an ability; `{deity}` uses the Varlyn gods. References the sheets do not define stay as a note for the GM, such as "(Party Number)". All data is written by people, not AI.
- Committed data can refer to imported data (`[category=weapon]` needs the imported weapons). Until the first import has run, such records show as errors and are left out.
- Put an item in the folder of what it is, magic or not: a magic sword goes in `weapons/`, a magic ring in `jewelry_and_art/`. CSV files directly in `items/` also work and count as their own kind.

## Value types

| Type | Meaning |
|---|---|
| id | lowercase identifier, unique per record type |
| list | `;`-separated in CSV, an array in TOML |
| boolean | `true`/`false`, `yes`/`no` or `1`/`0`, case-insensitive |
| dice | `NdM`, `NdM + K` or `NdM - K` (at most 100 dice and 1000 sides) |
| die | `d4`, `d6`, `d8`, `d10`, `d12` or `d20` |

## Items

| Column | Required | Type | Meaning |
|---|---|---|---|
| `id` | yes | id | |
| `name` | yes | text | shown exactly as written |
| `plural` | no | text | plural name; not shown by quick items |
| `category` | yes | text | what `[category=...]` filters on; `magic_item` and `magic_consumable` are magic, the rest mundane |
| `subtype` | yes | text | finer type, such as `martial` for weapons or `potion` |
| `rarity` | yes | text | kept from the sources; not used or shown |
| `value_gp` | yes | number | price of one item, a full stack or kit or one unit when the name has dice; sets the mundane wealth band |
| `weight_lb` | no | number | |
| `requires_attunement` | yes | boolean | |
| `equippable` | yes | boolean | |
| `usable_by` | yes | list | who can use it (`any`, `humanoid` and so on); kept from the sources, not used |
| `tags` | yes | list | free tags; some have a meaning (below) |
| `notes` | no | text | shown under the item |
| `usage_die` | no | die | full die of a stack or kit (Varlyn usage dice) |
| `flask` | no | boolean | can be bought in a flask (Varlyn flasks); kept from the sources, not used |
| `effects` | no | word table id | the item's whole effect table (a Deck of Many Things, a Chaos Weapon): every word, in order, is shown with the item |

Items tagged `plot_item` are never picked as mundane items.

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
- Variety: quick items weight an item by how many distinct names it can roll (for magic items, within the kind picked first by `MAGIC_KIND_WEIGHTS` in `app/quick_items.py`, copied from the Type table of Robert's Magic Items sheet), from 1 for a plain item up to 20. Choices and tables add up, parts side by side multiply, `{x-y}` ranges and dice do not count.

### Dice in names

Dice in an item's own name (`NdM`, `NdM + K` or `NdM - K`) are rolled each time the item is generated: `Barley (1d4 lb)` becomes `Barley (3 lb)`. `value_gp` is then the price of one unit, and the item is worth `value_gp` times the roll (a roll below 1 counts as 1). Dice that come from word tables are left as written, since they are usually rules text ("deals 1d6 fire damage"). Dice can be combined with placeholders. The importer writes food in `1d4 lb`, spices in `1d8 oz` and daily feed `for 1d6 days`.

## Validation

Problems never crash the app; they are listed at the top of the page.

| Level | Cause | Effect |
|---|---|---|
| Error | missing required column or field, malformed file, bad number, boolean or die, duplicate id, unknown `effects` table, unfillable placeholder, choice or name dice (unknown word table, unbalanced braces or brackets, bad range, too many dice or sides, filter matching no items, word table that can never finish, duplicate word table file name) | the record and anything depending on it is left out; a run-time import with errors is not used |
| Warning | unknown column, `plural` on a name with placeholders or dice | loaded as is |
