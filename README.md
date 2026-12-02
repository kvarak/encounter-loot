# Encounter Loot Prep

Live at **https://loot.kvarak.net**.

A small local-first web app that prepares loot for a D&D 5e (Varlyn rules) encounter. Pick an encounter, roll, curate the result with pins, rerolls and deletes, and copy it as clean Markdown into your notes or VTT.

The main page is **Quick items**: pick a number and generate magic items, or mundane items with a slider from poor to rich. Prepared encounters are on the **Encounters** page (`/encounters`).

It is not an encounter generator, inventory tracker or combat tool, and it does not track what happens to the loot after you copy it.

## Mental model

- The app generates a **draft loot sheet** for every creature and scene cache in an encounter.
- **Pins** keep entries when you reroll; everything unpinned can be rerolled per creature, per group or for the whole encounter.
- **Copy Markdown** is the final handoff. Refreshing the page or restarting the app loses the draft.

## Quick start

Requires `docker` and `make`; everything builds, runs and tests in Docker.

```sh
make serve              # http://localhost:8040 with auto-reload
make test               # all tests (unit, API and browser)
make import-equipment   # refresh items from the Varlyn equipment sheet and rules pages
make import-loot        # refresh the loot generator sheets (pockets, loot, magic, quirks, wonder)
make help               # all targets
```

Data in `data/` is loaded when the app starts; restart `make serve` after editing it. Set `DATA_DIR` to use another folder.

## How loot is generated

```text
encounter
+-- creature groups -> each creature
|     +-- equipment template (preferred + backup weapon, armor, ammunition)
|     +-- extra gold (optional)
|     +-- loot table (weighted picks)
+-- scene caches
      +-- loot table
```

- **Loot tables** make weighted picks: coins, specific items, random items by category or tag, magic items by rarity, gems or nothing. All coins of one creature are merged (`9 gp, 3 sp`).
- **Ammunition, kits and flasks** use Varlyn usage dice (`Arrows (usage die d8)`, `Flask of antitoxin (usage die d6)`).
- **Name templates:** item names can hold `[placeholders]` that roll word tables or insert another item, so `[weapon_prefix] [id=longsword] [weapon_suffix_uncommon]` becomes `Bloodied longsword of sparks`, with value and notes added up.
- **Plot items** never appear twice on the same creature or cache.
- **Compatibility checks** (usable by, proficiency, attunement) only produce warnings; the GM decides.
- **Markdown** comes in full or compact form, optionally with item notes.

## Data

| Folder / file | Contents |
|---|---|
| `data/encounters/` | 10 generic encounters, numbered from poor (wolf pack) to very rich (ogre den) |
| `data/creatures/` | creature stat blocks (CSV) |
| `data/equipment_templates.toml` | what each kind of creature wears and wields, by role |
| `data/loot_tables/` | weighted loot tables, named by wealth and context (`pocket_poor` ... `treasure_hoard`) |
| `data/items/<kind>/` | about 680 items in one folder per kind (weapons, armor, clothing, jewelry and art, wondrous, potions and consumables, gear, tools and so on); each folder holds one file per source, named by where it comes from: `dnd_` (the dnd site: equipment sheet and rules pages), `import_` (the loot generator sheets) or `created_` (hand-written) |
| `data/word_tables/imported/` | about 300 tables imported from the loot generator sheets (`make import-loot`): pocket loot, nonmagical loot, magic items, quirks and things of wonder; their entry points are the `import_*.csv` files in the kind folders |
| `data/word_tables/` | 41 weighted word lists that fill `[placeholders]` in item names: weapon and armor prefixes and suffixes, weapon names, wondrous forms and quirks, art, curiosities, junk and trinkets, books, letters, names and lost places |

Problems in the data never crash the app: errors and warnings are shown at the top of the page, and rolling is disabled while there are errors.

See **[docs/data.md](docs/data.md)** for the file formats and how to add encounters, creatures, items, templates, loot tables and word tables.

## API

Every action in the UI is also a JSON API (roll, pin, reroll, delete, Markdown). See **[docs/api.md](docs/api.md)**.

## More documentation

- [docs/usage.md](docs/usage.md): using the app, step by step
- [docs/data.md](docs/data.md): data formats and authoring
- [docs/api.md](docs/api.md): API routes and examples
- [docs/development.md](docs/development.md): make targets, setup without Docker and tests
- [docs/deployment.md](docs/deployment.md): how https://loot.kvarak.net is built and kept up to date

## Project layout

```text
app/        Python: dice, loaders, loot engine, Markdown renderer, FastAPI + Jinja2 + HTMX web layer
data/       encounters, creatures, templates, loot tables, items and word tables
docs/       data and API reference
tests/      unit, API and Playwright browser tests (with their own fixture data)
tools/      import_equipment.py, the Varlyn equipment importer
```

The loot engine and renderer do not depend on the web layer, so they can be reused elsewhere (for example a static export for dnd.rigo.nu).

## Limitations

- Single user, local use only: no authentication; do not expose it to the internet.
- Drafts live in memory (the 20 most recent) and are lost on refresh or restart.
- No manual editing of entries, no file upload and no campaign-wide settings.
- Copy Markdown needs a secure context; `localhost` works, a LAN IP over plain HTTP does not.
