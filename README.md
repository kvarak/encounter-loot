# Encounter Loot Prep

A small local-first web app that helps a GM prepare loot for a specific D&D 5e encounter. It generates a **draft loot sheet** for every creature and scene cache in an encounter. You curate it with pins, rerolls and deletes, then copy or download it as clean Markdown for your notes or VTT.

It is not a random encounter generator, an inventory tracker or a combat tool. The app does **not** track whether items are later used, consumed, claimed, identified or distributed.

## Mental model

- The app generates a **draft loot sheet**.
- **Pins** keep entries when you reroll.
- **Copying or downloading Markdown** is the final handoff.
- The app does not track what happens after you copy it.
- **Refreshing the page or restarting the app loses the current draft and its pins.** Nothing is saved.

## Quick start

Prerequisites: `docker` and `make`. Everything builds, runs and tests inside Docker; no local Python is needed.

```sh
make serve   # build and run at http://localhost:8040 with auto-reload
make test    # run all tests (unit, API and browser)
make help    # list all targets
```

| Target | Does |
|---|---|
| `make serve` | Run the app at http://localhost:8040 (override with `make serve PORT=9000`) |
| `make test` | Run `test-unit` and `test-browser` |
| `make test-unit` | Unit and API tests (fast, `python:3.12-slim` image) |
| `make test-browser` | Playwright browser tests (Chromium, `mcr.microsoft.com/playwright/python` image) |
| `make import-equipment` | Re-import items from the Varlyn equipment sheet into `data/items/*.csv` (review the diff before committing) |
| `make build` | Build the app image (needed only after changing `requirements.txt`) |
| `make shell` | Shell in the app container |
| `make clean` | Stop the container and remove the images |

The project folder is bind-mounted, so code edits reload automatically. The default port is 8040 because 8000 is used by other local tools.

### Without Docker (optional)

Requires Python 3.12+.

```sh
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest --ignore=tests/browser
uvicorn app.main:app --reload            # http://localhost:8000
```

For the browser tests also run `pip install -r requirements-browser.txt && playwright install chromium`, then `pytest tests/browser`.

## Data location

- Data is loaded from the project `data/` folder by default.
- Set `DATA_DIR` to use another folder, e.g. `DATA_DIR=/path/to/data uvicorn app.main:app`.
- All TOML and CSV files are loaded **once when the app starts**. Restart the app after editing data files (stop `make serve` with Ctrl+C and run it again).

## User guide

1. **Choose an encounter** from the dropdown. Its summary, creatures and caches are shown.
2. Click **Roll loot**. Every creature instance (Bandit 1, Bandit 2, ...) and scene cache gets equipment, coins and loot.
3. **Pin** entries you want to keep with ☆. Pinned entries show a filled ★ and a green edge. Pinning never moves an entry: lists keep their natural order (weapon, armor, shield, ammunition, coins, then loot), also after rerolls and in the Markdown. In each card header, ★ is **Pin all** and ☆ is **Unpin all** for that creature or cache.
4. ↻ (**Reroll unpinned**) replaces the unpinned entries of one creature or cache. ↻ all (**Reroll group**) does this for every creature in that group (e.g. all bandits). **Reroll all unpinned** above the cards does it for the whole encounter. A creature or cache whose entries are all pinned is never changed by a reroll.
5. ✕ (**Delete**) removes an entry immediately, even if it is pinned.

Every icon button has a tooltip and an accessible name (for example "Reroll unpinned for Bandit 1").
6. **Reset draft** throws away everything, including pins, and rolls a completely fresh result. Neither button asks "are you sure?"; they act immediately.
7. Toggle **Full** / **Compact** Markdown. The preview, **Copy Markdown** and **Download .md** all follow the toggle.
8. **Copy Markdown** copies exactly what the preview shows. **Download .md** saves it as `<encounter>-loot.md` or `<encounter>-loot-compact.md`.

Compatibility warnings (for example a creature that is not proficient with its template weapon) are shown in orange under the creature. They never block generation and are not included in the Markdown.

The server keeps the **20 most recent drafts** in memory. Older drafts expire; their buttons then show "Not found. The draft may have expired or the server restarted".

Example full Markdown:

```markdown
# Bandit Roadblock - Loot Prep

## Bandit 1
- Scimitar
- Leather armor
- 4 sp

## Bandit Captain
- Longsword
- Shield
- Potion of healing [usable]
- 23 gp
- Silver signet ring [plot item]
```

Example compact Markdown:

```markdown
**Bandit 1:** Scimitar, Leather armor, 4 sp

**Bandit Captain:** Longsword, Shield, Potion of healing [usable], 23 gp, Silver signet ring [plot item]
```

## Data authoring guide

```text
data/
├─ creatures/*.csv           creature catalog (all files merged)
├─ items/*.csv               item catalog (all files merged)
├─ equipment_templates.toml  what each kind of creature wears and wields
├─ loot_tables/*.toml        weighted loot tables
└─ encounters/*.toml         one encounter per file
```

### Shipped data

Generic, campaign-neutral examples to copy and adapt. File names start with a number so they sort from poor to rich.

| # | Encounter | Party level | Wealth | Typical loot value (median) |
|---|---|---|---|---|
| 1 | Wolf Pack | 1 | poor | 0 gp |
| 2 | Kobold Warren | 1 | poor | 0 gp |
| 3 | Goblin Ambush | 1 | poor | 8 gp |
| 4 | Hidden Cult Shrine | 2 | modest | 90 gp |
| 5 | Bandit Roadblock | 2 | modest | 200 gp |
| 6 | Restless Crypt | 3 | moderate | 200 gp |
| 7 | Orc Raiding Party | 3 | moderate | 210 gp |
| 8 | Mercenary Camp | 4 | rich | 420 gp |
| 9 | Hobgoblin Warband | 5 | rich | 1,500 gp |
| 10 | Ogre Den | 6 | very rich | 6,000 gp |

- **Creatures (23):** 5e SRD-style humanoids, beasts, undead, an ogre and an owlbear.
- **Equipment templates (12)** are named by role: `light_melee`, `skirmisher`, `officer`, `zealot`, `caster`, `brute`, `soldier`, `heavy_soldier`, `archer`, `commander`, `undead_soldier`, `giant_brute`.
- **Loot tables (14)** are named by wealth and context, not by creature:
  - Pockets, poorest first: `pocket_poor`, `pocket_common`, `pocket_modest`, `pocket_wealthy`, `leader_purse`.
  - Caches, poorest first: `remains`, `junk_pile`, `supply_stash`, `offering_bowl`, `strongbox`, `plunder`, `tomb_goods`, `war_chest`, `treasure_hoard`.
- **Items (635):**
  - **Imported from the Varlyn equipment list** (the Google Sheet behind dnd.rigo.nu's equipment page) with `make import-equipment`: weapons, armor, ammunition, adventuring gear, tools, clothing, food and spices, trade goods and textiles. Prices come from the sheet; weapon damage, Varlyn category and properties come from the Varlyn weapon rules. Price ranges use the low end (full range in `notes`); services, hirelings, animals, vehicles, ships and items without a fixed price are skipped.
  - **From the Varlyn rules pages:** alchemical items, herbal remedies and poisons.
  - **Hand-written:** generic art objects (25 to 750 gp), magic items from common to very rare and four generic plot hooks (signet ring with an unknown crest, sealed letter, treasure map, ledger).

### Validation

Problems in the data never crash the app. They are listed at the top of the page:

- **Errors** (red): the broken record is left out, and anything that depends on it is left out too (a loot table with a bad entry loses that entry; an encounter that uses a missing loot table is dropped). **Rolling is disabled while there are errors.**
- **Warnings** (orange, collapsed): the data still loads and rolling works.

| Errors | Warnings |
|---|---|
| Missing required column or field | Unknown CSV column or TOML field (ignored) |
| Malformed CSV or TOML | `usable_by` tag that no creature has |
| Bad number, boolean or dice expression | Template item a creature cannot plausibly use (`usable_by` or proficiency) |
| Duplicate id | Template item that requires attunement |
| Unknown creature, item, template or loot table id | `magic_item` rarity with no matching items |
| Weight that is not a positive integer | Encounter with no creature groups or caches |
| Group `count` that can be lower than 1 | |
| `#` in a creature group or scene cache id | |

### Dice expressions

Quantities, counts, `rolls` and coin amounts accept a plain integer (`3` or `"3"`) or a dice string: `NdM`, `NdM + K` or `NdM - K`, for example `"1d4"`, `"2d10 + 5"` or `"0d6 + 1"`. At most 100 dice and 1000 sides. Nothing else is evaluated.

### Creatures (`data/creatures/*.csv`)

Required columns: `id, name, cr, size, creature_type, armor_class, hit_points, speed, strength, dexterity, constitution, intelligence, wisdom, charisma, proficiencies, tags`. Optional: `notes`.

```csv
id,name,cr,size,creature_type,armor_class,hit_points,speed,strength,dexterity,constitution,intelligence,wisdom,charisma,proficiencies,tags,notes
bandit,Bandit,0.125,Medium,humanoid,12,11,30,11,12,12,10,10,10,"light armor; simple weapons; martial weapons","humanoid;bandit",""
```

- `proficiencies` and `tags` are `;`-separated lists.
- Recognized proficiencies are `simple weapons`, `martial weapons`, `light armor`, `medium armor`, `heavy armor` and `shields`. An item name or plural (e.g. `hand crossbows`) also works.
- `creature_type` and `tags` are what `usable_by` on items is matched against.

### Items (`data/items/*.csv`)

Required columns: `id, name, category, subtype, rarity, value_gp, requires_attunement, equippable, usable_by, tags`. Optional: `plural, weight_lb, notes`.

```csv
id,name,plural,category,subtype,rarity,value_gp,weight_lb,requires_attunement,equippable,usable_by,tags,notes
arrow,Arrow,arrows,ammunition,ammunition,standard,0.05,0.05,false,false,"any","ammunition",""
shortbow,Shortbow,shortbows,weapon,martial_ranged,standard,25,2,false,true,"humanoid","weapon;ranged;ammunition","1d6 piercing"
```

- `name` is shown exactly as written; capitalization is never changed.
- `plural` is used when the quantity is above 1 (`12 arrows`). Without it the app shows `12 x Arrow`.
- `requires_attunement` and `equippable` are `true` or `false` (case-insensitive; `yes`/`no`/`1`/`0` also work).
- `usable_by` lists creature types or tags that can use the item. **`any` is a wildcard.** Weapons and armor use `humanoid;armed`: give any non-humanoid that wields manufactured gear (kobolds are dragons, mitflits are fey, skeletons are undead) the `armed` tag. A tag that no creature has is a warning, so you can add new creature types freely.
- For proficiency checks, `category` must be `weapon` or `armor` and `subtype` must start with `simple`, `martial`, `light`, `medium`, `heavy` or `shield`.
- `tags` affects how loot is labelled: `usable` gives `[usable]` (only if the creature passes `usable_by`), `plot_item` gives `[plot item]`, `ammunition` on a weapon enables template ammunition.
- Magic items for `magic_item` loot entries must have `category` = `magic_item` and a `rarity`.

### Equipment templates (`data/equipment_templates.toml`)

```toml
[equipment_templates.skirmisher]
weapon = ["scimitar", "shortbow"]   # item id, or a list to pick one at random
armor = "leather_armor"             # optional
shield = "shield"                   # optional
ammunition = { item_id = "arrow", quantity = "1d20", chance = 0.5 }   # optional
```

- All fields are optional; other fields are a warning.
- Ammunition is only added when the chosen weapon has the `ammunition` tag, with probability `chance` (0 to 1, default 1).
- Compatibility between the template items and each creature group that uses the template is checked at load time and shown as warnings. The items are generated anyway; you decide.

### Loot tables (`data/loot_tables/*.toml`)

```toml
[table]
id = "strongbox"
name = "Locked strongbox"
rolls = "1d3"            # optional, default 1

[[entries]]
id = "coins"
weight = 50
type = "coins"
amount = "3d6 gp"        # dice + cp, sp, ep, gp or pp

[[entries]]
id = "letter"
weight = 15
type = "item"
item_id = "sealed_letter"
quantity = 1             # optional, default 1; int or dice
tags = ["plot_item"]     # optional; overrides the item's own tags

[[entries]]
id = "uncommon_magic"
weight = 10
type = "magic_item"
rarity = "uncommon"      # picks one item with category magic_item and this rarity

[[entries]]
id = "cheap_gear"
weight = 20
type = "random_item"     # any item matching the filters (category and/or tag, optional max_value_gp)
category = "gear"
max_value_gp = 5
quantity = 1             # optional, default 1; int or dice

[[entries]]
id = "gems"
weight = 25
type = "gems"
count = "1d3"
value_each_gp = 10

[[entries]]
id = "nothing_extra"
weight = 10
type = "none"
```

- `rolls` is resolved first, then that many **independent** weighted picks are made. `weight` is a positive integer; an entry's chance is its weight divided by the total.
- A `none` pick uses up that pick but does not cancel the remaining picks.
- `random_item` makes the large item catalog usable without listing ids: e.g. `category = "tool"`, `tag = "holy"`, `category = "clothing"` with `max_value_gp = 5`. Item categories: weapon, armor, ammunition, gear, tool, clothing, food, spice, trade_goods, treasure, magic_item, alchemical, herbal, poison, consumable. Useful tags include light, container, book, instrument, holy, arcane_focus, food, healing, usable.
- **Plot items are deduplicated per owner:** if a creature or cache already has a plot item, another pick of the same item is skipped (on the first roll and on rerolls). Different creatures can each carry the same plot item.

### Encounters (`data/encounters/*.toml`)

```toml
[encounter]
id = "bandit_roadblock"
name = "Bandit Roadblock"
party_level = 3
terrain = "forest"                   # optional
summary = "Bandits have blocked the road and demand a toll."   # optional

[[creature_groups]]
id = "bandits"
label = "Bandit"                     # optional, default: creature name
creature_id = "bandit"
count = 4                            # int or dice, minimum result must be at least 1
role = "mooks"                       # optional
equipment_template = "skirmisher"    # optional
equipment_budget_gp = "1d6"          # optional, extra gold added to the creature's coins
loot_table = "pocket_common"        # optional

[[scene_caches]]
id = "toll_chest"
label = "Locked strongbox beside the road"
loot_table = "strongbox"
lock_dc = 13                         # optional
notes = "Contains the bandits' collected tolls."   # optional
```

- Each creature in a group is its own owner: `bandits#1` ... `bandits#4`, labelled `Bandit 1` ... `Bandit 4`. A group with count 1 keeps the plain label.
- A creature gets template equipment, optional extra gold and its loot-table results. A scene cache gets only loot-table results.
- **All coins of one creature or cache are merged into a single entry**, listed from pp down to cp without converting (`7 gp`, `2 gp` and `3 sp` become `9 gp, 3 sp`). A pinned coin entry is kept as it is; a reroll does not add more coins to it.

## API reference

All routes return JSON by default. When called by HTMX (`HX-Request: true`) the result routes return HTML fragments instead. Every route that changes a draft sets `HX-Trigger: result-changed`.

| Method | Path | Query | Success | Errors |
|---|---|---|---|---|
| `GET` | `/` | `encounter` (optional) | 200 HTML | 404 unknown encounter |
| `GET` | `/health` | | 200 `{"status": "ok"}` | |
| `GET` | `/api/encounters` | | 200 list of `{id, name}` | |
| `GET` | `/api/encounters/{encounter_id}` | | 200 encounter | 404 |
| `POST` | `/api/encounters/{encounter_id}/roll` | | 201 draft | 404, 409 data errors |
| `POST` | `/api/results/{result_id}/reroll` | | 200 draft | 404 |
| `POST` | `/api/results/{result_id}/reset` | | 200 draft (same id, no pins) | 404 |
| `POST` | `/api/results/{result_id}/groups/{group_id}/reroll` | | 200 draft | 404 |
| `POST` | `/api/results/{result_id}/owners/{owner_id}/reroll` | | 200 owner | 404 |
| `POST` | `/api/results/{result_id}/owners/{owner_id}/pin` | `state=on\|off` (required) | 200 owner | 404, 422 |
| `POST` | `/api/results/{result_id}/entries/{entry_id}/pin` | | 200 owner (pin toggled) | 404 |
| `DELETE` | `/api/results/{result_id}/entries/{entry_id}` | | 200 owner | 404 |
| `GET` | `/api/results/{result_id}/markdown` | `format=full\|compact` (default `full`) | 200 `text/markdown` | 404, 422 |
| `GET` | `/api/results/{result_id}/markdown/download` | `format=full\|compact` (default `full`) | 200 attachment | 404, 422 |

Owner ids contain `#`, which must be URL-encoded as `%23` (`captain%231`). Errors are `{"detail": "..."}`; unexpected server errors return 500 `{"detail": "Internal server error"}` without internals. All responses carry `X-Content-Type-Options: nosniff` and `Referrer-Policy: same-origin`.

### Examples

Roll a draft:

```sh
curl -X POST http://localhost:8040/api/encounters/bandit_roadblock/roll
```

```json
{
  "id": "e9e8eef56148405ead000c11fd881849",
  "encounter_id": "bandit_roadblock",
  "encounter_name": "Bandit Roadblock",
  "owners": [
    {"id": "bandits#1", "label": "Bandit 1", "kind": "creature", "source_id": "bandits"}
  ],
  "entries": [
    {
      "id": "e1", "owner_id": "bandits#1", "owner_label": "Bandit 1",
      "source": "equipment", "text": "Shortbow", "usability": "carried",
      "value_gp": 25.0, "tags": ["weapon", "ranged", "ammunition"],
      "item_id": "shortbow", "quantity": 1, "slot": "weapon", "pinned": false
    }
  ],
  "warnings": {},
  "next_entry_number": 26
}
```

Pin one entry (toggle), or every entry of an owner:

```sh
curl -X POST http://localhost:8040/api/results/$RID/entries/e1/pin
curl -X POST "http://localhost:8040/api/results/$RID/owners/captain%231/pin?state=on"
```

```json
{
  "owner": {"id": "bandits#1", "label": "Bandit 1", "kind": "creature", "source_id": "bandits"},
  "entries": [{"id": "e1", "text": "Shortbow", "pinned": true, "...": "..."}],
  "warnings": []
}
```

Reroll one owner, a group or everything unpinned:

```sh
curl -X POST http://localhost:8040/api/results/$RID/owners/captain%231/reroll   # owner JSON
curl -X POST http://localhost:8040/api/results/$RID/groups/bandits/reroll              # draft JSON
curl -X POST http://localhost:8040/api/results/$RID/reroll                             # draft JSON
```

Delete an entry (pinned or not):

```sh
curl -X DELETE http://localhost:8040/api/results/$RID/entries/e1   # owner JSON without e1
```

Markdown and download:

```sh
curl "http://localhost:8040/api/results/$RID/markdown?format=compact"
curl -OJ "http://localhost:8040/api/results/$RID/markdown/download?format=full"
```

```text
Content-Type: text/markdown; charset=utf-8
Content-Disposition: attachment; filename="bandit_roadblock-loot.md"
```

Errors:

```json
{"detail": "unknown encounter 'nope'"}
{"detail": [{"loc": ["query", "format"], "msg": "Input should be 'full' or 'compact'", "...": "..."}]}
```

## Testing

```sh
make test           # everything
make test-unit      # dice, loaders, engine, renderer and API (pytest, about 1 s)
make test-browser   # Playwright + Chromium against a live server (about 3 s)
```

Tests use their own small data set in `tests/fixtures/data` (a bandit roadblock, a few creatures and the item catalog), so the shipped `data/` can change freely. The only tests that read `data/` check that it loads without issues and that every shipped encounter rolls without warnings.

The suite covers:

- **Dice:** parsing, limits, minimums, seeded rolls and weighted choice.
- **Loaders:** every error and warning case above, each against a broken copy of the fixture data in a temporary folder.
- **Loot engine:** owners and order, templates, coin merging, `rolls` and `none`, plot-item deduplication, pins, rerolls, delete, reset and warnings, including the pinned-plot-item acceptance scenario.
- **Markdown:** golden full and compact output, ordering, tags and the optional warnings section.
- **API:** every route, 404/409/422, HTMX fragments, the result cap, security headers and `DATA_DIR`.
- **Browser:** the full GM workflow (roll, pin, reroll, copy and download both formats, refresh), **Reroll all unpinned** and **Reset draft** without prompts, delete, the error banner, a 390 px layout, keyboard focus and accessible names.

For manual testing run `make serve` and open http://localhost:8040.

## Project layout

```text
app/
├─ dice.py              safe dice expressions and weighted choice
├─ models.py            dataclasses for data and results
├─ validation.py        ValidationIssue and compatibility rules
├─ loaders.py           load and validate data/ into a Catalog
├─ loot_engine.py       generation, pins, rerolls (no web code)
├─ markdown_renderer.py full and compact Markdown (no web code)
├─ main.py              FastAPI routes and HTMX fragments
├─ templates/           Jinja2 templates
└─ static/              styles.css, app.js, vendored htmx.min.js (2.0.11)
tools/
└─ import_equipment.py  Varlyn equipment sheet -> data/items/*.csv
```

The engine and renderer do not depend on FastAPI, so they can be reused (for example by a static dnd.rigo.nu export) later.

## Limitations

- Single user, local use. No authentication, CSRF protection or rate limiting; do not expose it to the internet.
- Drafts live in memory only: at most 20, lost on refresh or restart.
- Data changes need an app restart.
- No manual editing or custom entries, no file upload and no campaign-wide settings yet.
- Compatibility checks are simple (`usable_by`, proficiency, attunement); there is no size or rules engine.
- The Clipboard API needs a secure context; `localhost` qualifies, a LAN IP over plain HTTP does not (use the preview text instead).
