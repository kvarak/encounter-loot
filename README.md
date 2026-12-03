# Encounter Loot Prep

Live at **https://loot.kvarak.net**.

A small web app that generates random loot for a D&D 5e game using the Varlyn rules. Pick a number and generate magic items, or mundane items with a slider from poor to rich. It suits a shop shelf, a pickpocket's haul or a chest you did not prepare.

It is not an inventory tracker, and nothing is saved: refreshing the page clears the results.

## Quick start

Requires `docker` and `make`; everything builds, runs and tests in Docker.

```sh
make serve              # http://localhost:8040 with auto-reload and run-time import
make test               # all tests (unit, API and browser)
make help               # all targets
```

## Where the data comes from

The items are imported from their sources while the app runs:

- `dnd_` items come from the dnd site: the Varlyn equipment sheet and the alchemical, herbal and poison rules pages.
- `import_` items and the word tables in `word_tables/imported/` come from the loot generator sheets by [Robertrigo](https://github.com/Robertrigo) (pocket loot, nonmagical loot, magic items, quirks, things of wonder and extra equipment).
- Everything in the data was written by people, not AI: the app only rolls dice on these lists (see the credits page).
- `created_open5e` items and the word tables in `word_tables/open5e/` were converted once from [Open5e](https://open5e.com): about 1,200 magic items from the 5e SRD (5.1 and 5.2), Level Up A5e, Vault of Magic, the Black Flag Reference Document, Tome of Heroes and Tal'Dorei, plus a few SRD gear items Varlyn lacks. They are committed to the repository; see [data/OPEN5E.md](data/OPEN5E.md) for sources and licenses.
- `created_fcg` items and the word tables in `word_tables/fcg/` are loot lines and magic weapon powers from [Fantasy Content Generator](https://github.com/thomascgray/fantasy-content-generator) (MIT), converted once with Varlyn gods; see [data/FCG.md](data/FCG.md). They have their own source pill, FCG.
- `word_tables/deity*.csv` are the Varlyn gods from the dnd site's pantheon and folk pages. The loot sheets' shared word lists (`[_w_Color]`, creatures and so on) and `{spell,N}` come from two more of Robert's sheets, Wild and Spells, and their keywords (`{plus}`, `{frequency}`, `{damageType}`, `{stat}`) are filled in exactly as his own generator does.

The app imports the sheets soon after start and then once a day, and the **reload** link at the top right imports them on demand. New data is used only if it loads without errors. The last good import is kept in a cache (a Docker volume in production, `.cache/` with `make serve`), so a restart starts on it right away. Without a cache, only the committed items (Open5e and FCG) are available until the first import finishes (under a minute).

The top right of every page says where the data comes from: "Loot sheets: 8 sources, 673 items, loaded 2 Dec 14:29 UTC · reload"; the count is Robert's Google Sheets the app imports from.

## How items are generated

- **Name templates:** item names can hold `[placeholders]` that roll word tables or insert another item, so `[weapon_prefix] [id=longsword] [weapon_suffix]` becomes `Bloodied longsword of sparks`, with value and notes added up.
- **Magic items like Robert's generator:** first a kind by the weights copied from his Type table (`MAGIC_KIND_WEIGHTS` in `app/quick_items.py`) (single use 29, wondrous and rods 25, clothing 16, weapons 12, armor 10, jewelry 8), then an item of that kind; weapons, wands and staffs can be intelligent (2%).
- **Variety:** within a kind, and for mundane items, items are weighted by how many different names they can roll, so a template comes up more often than one fixed item.
- **Kinds:** items live in one folder per kind (weapons, armor, clothing and so on); each kind is a pill on the page that can be unticked.
- **Sources:** small pills at the far right leave out where items come from (FCG, Loot sheets, Open5e, Varlyn; Custom for any other file), based on the file name prefix.
- **Usage dice:** ammunition and kits use Varlyn usage dice (`Arrows (usage die d8)`).
- **Effect tables:** items such as the Deck of Many Things or a Chaos Weapon carry their whole effect table.

Problems in the data never crash the app: broken records are left out and listed at the top of the page.

## More documentation

- [docs/usage.md](docs/usage.md): using the app
- [docs/data.md](docs/data.md): data formats and authoring
- [docs/api.md](docs/api.md): API routes and examples
- [docs/development.md](docs/development.md): make targets, setup without Docker and tests
- [docs/deployment.md](docs/deployment.md): how https://loot.kvarak.net is built, kept up to date and imports its data

## Project layout

```text
app/        Python: dice, loaders, name templates, quick items, importers (app/importers), run-time import, FastAPI + Jinja2 + HTMX web layer
data/       Open5e and FCG items (created_*.csv) and word tables (Varlyn gods, SRD and FCG lists); imported files are not committed
docs/       usage, data, API, development and deployment
tests/      unit, API and Playwright browser tests (with their own fixture data)
tools/      command-line wrappers for the importers
deploy/     compose file, update script and nginx site for glader
```

## Limitations

- No login: everything on the site is public, including the reload link (limited to once every 5 minutes).
- Results are not saved; refreshing the page clears them.

## License

The code, documentation and the app's own data files are in the public domain under [CC0 1.0](LICENSE): use them as you like, no credit needed. Third-party content keeps its own license: Open5e and Black Flag ([data/OPEN5E.md](data/OPEN5E.md)), Fantasy Content Generator ([data/FCG.md](data/FCG.md)) and htmx (Zero-Clause BSD). The credits page (`/credits`) lists every source.
