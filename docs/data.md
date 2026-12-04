# Data reference

The files in `data/`.

## Layout

| Path | Format | One record per |
|---|---|---|
| `items/<kind>/*.csv` | CSV | row; the folder is the kind of item, which quick items offer as a pill |
| `word_tables/**/*.csv` | CSV | file (the table id is the file name, unique in all subfolders), one word per row |
| `weights.toml` | TOML | the chances in quick items: magic kinds, origins (Varlyn, Loot sheets, Open5e, FCG, Custom), the variety cap, wealth bands, kinds found at any wealth and how often potions come in a flask. Explained in the file; read again when it changes, no restart needed |

- All files in a folder are merged; item ids and word table ids must be unique.
- Put an item in the folder of what it is, magic or not (a magic ring goes in `jewelry_and_art/`). CSV files directly in `items/` count as their own kind.
- The file name prefix says where an item comes from, and is its source pill: `dnd_` Varlyn and `import_` Loot sheets (both imported at run time, not committed), `created_open5e` Open5e, `created_fcg` FCG, anything else Custom.
- Committed data may refer to imported data (`[category=weapon]` needs the imported weapons); until the first import such records are errors and left out.

### Sources

- **Loot sheets** (Robert's Google Sheets): imported by `app/importers/loot/`.
  - Word lists: the shared ones (`[_w_Color]` and so on) come from his Wild sheet, `{spell,N}` from his Spells sheet and `[Skill]` from the Varlyn skills page (`varlyn_skill`).
  - Keywords follow his generator: `{plus}` is +1, +2 or +3 in 100, 10 and 1 of 500; `{frequency}` is "This power can be used once, twice or three times between each short or long rest."; `{damageType}` and `{stat}` pick one; `{deity}` uses the Varlyn gods.
  - Magic items follow his per-type functions (`weapon()`, `armor()`, `singleuse()`, `jewelery()`, `rods()`, `clothing()` and `wondrous()`), one spec each in `app/importers/loot/magic/`: a subtype by the tab's type table, a power from its lists, a type word in the name replaced by a rolled base item ("Mace of Venom", "Mist Chain Mail", "Vision Torch", "Anklet of Refreshment", "Robber's Lantern") and his appearance line in the notes.
  - Bonus powers (`*` in a name, or a Bonus power extra) are added to the name: after it when they start with "of" ("Staff of Sight"), in front of it otherwise ("Druid's Hat of Vermin").
  - Extras: weapons, wands and staffs have 2 in 100 of being intelligent. Type-specific quirks follow his quirk(): armor gets armor quirks and shields shield quirks; weapons get weapon quirks plus metal, sword or ranged ones by group; staffs and wands their own.
  - Things of Wonder are not items of their own: a Magic Items row naming one ("Deck of Many Things: See DMG or ...") gets its effects table and, if it only points elsewhere, its description. Deck of fairly inconsequential things is not named there (by design), so it is not found.
  - Found texts (books and letters) have no price and show "value varies" (tag `unpriced`): their worth depends on too much.
  - Spells in notes and effects (not in item names) link to the dnd site's spell list (his Spells sheet, the same list): spells rolled from the `spells_level_N` tables, spell names of several words written as on the site ("Planar Binding") and any spell the text marks as one ("the sleep spell", "cast Frostbite"). Single words without that are not linked, since many are common words ("light").
  - Sheet quirks: "xxxx xxxx" becomes a name from FCG, `<br>` a sentence break, and references the sheets do not define stay as a GM note, such as "(Party Number)".
- **Varlyn word tables** (`word_tables/varlyn/`, written by the equipment import at run time, not committed), for your own templates. Each word is an item's name with its value and notes, so `[varlyn_weapon] +1` gives "Greataxe +1" with its damage.
  - `varlyn_<category>`: `varlyn_weapon`, `varlyn_armor` (without shields), `varlyn_gear`, `varlyn_poison`...
  - `varlyn_<category>_<subtype>`, for categories with several subtypes: `varlyn_weapon_martial`, `varlyn_armor_shield`, `varlyn_gear_book`...
  - `varlyn_weapon_bow`: bows and crossbows.
  - `varlyn_skill`: the skills of the Varlyn skills page (untrained, knowledge, practical and craft skills, without traits and groups).
- **Open5e** (`created_open5e`, `word_tables/open5e/`): converted once; magic items are words in one table per kind behind one template per kind. Licenses in [OPEN5E.md](../data/OPEN5E.md).
- **FCG** (`created_fcg`, `word_tables/fcg/`): loot lines and magic weapon powers, converted once with Varlyn gods. License in [FCG.md](../data/FCG.md).
- **Gods** (`word_tables/deity.csv`, `deity_evil.csv`, `deity_death.csv`): the Varlyn gods from the dnd site, weighted like Robert's generator: a pantheon first (Golarion 70%, Norse 5%, other pantheons 4%, other non-human 1%), then his weight per god (gods he does not list get their pantheon's lowest).

## Value types

| Type | Meaning |
|---|---|
| id | lowercase identifier, unique per record type |
| list | `;`-separated |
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
| `flask` | no | boolean | can come in a Varlyn flask, like every item named "potion" (see `[flasks]` in `weights.toml`) |
| `effects` | no | word table id | the item's whole effect table (a Deck of Many Things, a Chaos Weapon): every word, in order, is shown with the item |

Items tagged `plot_item` are never picked as mundane items.

## Word tables and name templates

An item `name` can contain placeholders and inline choices. They are filled in every time the item is generated.
To see which tables and filters exist right now and to roll a template before saving it, use `/api/word-tables`,
`/api/filters` and `/api/try` (see [api.md](api.md)).

| Syntax | Inserts |
|---|---|
| `[table_id]` | one weighted word from `word_tables/table_id.csv` (any subfolder) |
| `[key=value ...]` | the name of a random item matching all filters; keys are `id`, `category` and `tag`, separated by spaces |
| `{a;b;c}` | one of the options, equally likely; options may be empty and may nest (`{[metal];bone}`) |
| `{x-y}` | a whole number from x to y |
| `[table]` with a `table_flask` table | the `_flask` table instead when the potion comes in a flask (the liquid potion looks) |
| `^text^` | moves the text to the front of the name: `Hat of Vermin [bonus]` with a bonus word `^Druid's^` gives "Druid's Hat of Vermin" |

Word table columns:

| Column | Required | Type | Meaning |
|---|---|---|---|
| `text` | yes | text | the word or phrase; may be empty and may contain placeholders |
| `weight` | yes | positive integer | relative chance |
| `value_gp` | no | number | added to the item's value |
| `value_multiplier` | no | number | multiplies the item's value, default 1 |
| `notes` | no | text | added to the item's notes; may use the same syntax |
| `effects` | no | word table id | the item gets this effects table when the word is rolled (like an item's `effects`) |

- Value: (item `value_gp` + every word's `value_gp` + every inserted item's `value_gp`) x every word's `value_multiplier`.
- Notes: extra sentences of the name, the item's `notes`, then the notes of each word and inserted item in the order they appear, each on its own line. The item's own `notes` are never filled in.
- Value from text: `worth 50 gp` (or sp or cp) anywhere in the result adds that value.
- Sentences: when the result has several sentences, the first is the name (without its full stop) and the rest go to the notes. A leading "a" or "an" is dropped.
- Loops: a table may refer back to itself (`[metal] and [metal]`) as long as some word does not; nesting stops after 8 levels. A table where every word leads back into itself is an error.
- Inserted item names start lowercase; the finished name starts uppercase. Empty words leave no extra spaces.
- Item filters only insert plain items (no placeholders or dice). `plural` is ignored for names with placeholders or dice.
- Other columns (category, rarity, tags, `usable_by` and so on) come from the item row, not from the inserted item.
- Variety: within a kind, quick items weight an item by how many distinct names it can roll, from 1 for a plain item up to the cap in `weights.toml` (20). Choices and tables add up, parts side by side multiply, `{x-y}` ranges, dice and base items (item filters such as `[category=weapon]` and `[varlyn_...]` tables) do not count, so "Chaos [varlyn_weapon]" is one item in many forms.

### Dice in names

Dice in an item's own name (`NdM`, `NdM + K` or `NdM - K`) are rolled each time the item is generated: `Barley (1d4 lb)` becomes `Barley (3 lb)`. `value_gp` is then the price of one unit, and the item is worth `value_gp` times the roll (a roll below 1 counts as 1). Dice that come from word tables are left as written, since they are usually rules text ("deals 1d6 fire damage"). Dice can be combined with placeholders. The importer writes food in `1d4 lb`, spices in `1d8 oz` and daily feed `for 1d6 days`.

## Validation

Problems never crash the app; they are listed at the top of the page.

| Level | Cause | Effect |
|---|---|---|
| Error | missing required column or field, malformed file, bad number, boolean or die, duplicate id, unknown `effects` table, unfillable placeholder, choice or name dice (unknown word table, unbalanced braces or brackets, bad range, too many dice or sides, filter matching no items, word table that can never finish, duplicate word table file name) | the record and anything depending on it is left out; a run-time import with errors is not used |
| Warning | unknown column, `plural` on a name with placeholders or dice | loaded as is |
