# Development

See the [README](../README.md) for an overview.

## Make targets

| Target | Does |
|---|---|
| `make serve` | Stop a running app container, then run the app at http://localhost:8040 with auto-reload (`make serve PORT=9000` to change the port). It imports the sheets at run time and keeps the last good import in `.cache/` (gitignored), so later starts use it right away; delete `.cache/` to start over |
| `make test` | `test-unit` and `test-browser` |
| `make test-unit` | Unit and API tests in the `python:3.12-slim` image (about 3 s) |
| `make test-browser` | Playwright browser tests in the `mcr.microsoft.com/playwright/python` image |
| `make import-loot` | Import the loot generator sheets into `data/word_tables/imported/` and the `import_` files under `data/items/` (gitignored) and print references it could not resolve; for checking the sheets offline. `python tools/import_loot.py --cache DIR` reads saved `<sheet>--<tab>.csv` files instead. A cached import in `.cache/` takes precedence over these files |
| `make import-equipment` | Import the `dnd_` items from the Varlyn equipment sheet and the rules pages in your local `../dnd` (`VARLYN_REPO`), for checking rules edits before they are pushed; same precedence as above |
| `make build` | Build the app image (only needed after changing `requirements.txt`) |
| `make shell` | Shell in the app container |
| `make stop` | Stop the running app container |
| `make clean` | Stop the container and remove the images |

Code edits reload automatically. Data is read at startup, so restart `make serve` (or touch a `.py` file) after editing `data/`. Without Docker, set `IMPORT_AT_RUNTIME=1` and `IMPORT_CACHE_DIR=.cache` to get the same import and cache.

## Without Docker

Requires Python 3.12+.

```sh
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest --ignore=tests/browser
uvicorn app.main:app --reload            # http://localhost:8000
```

For the browser tests also run `pip install -r requirements-browser.txt && playwright install chromium`, then `pytest tests/browser`.

## Tests

Tests use their own small data set in `tests/fixtures/data`, so the shipped `data/` can change freely, and never reach the network (the importers are replaced by stand-ins).

- **Dice:** parsing, limits, seeded rolls and weighted choice.
- **Loaders:** every error and warning case, against broken copies of the fixture data.
- **Name templates:** placeholders, filters, choices, ranges, dice in names, notes, loops, variety and effect tables.
- **Quick items:** wealth bands, kinds, variety weighting and no repeats.
- **Importers:** price parsing, naming, notes, rules parsing and sheet blocks (offline).
- **Run-time import:** the scratch copy, rejecting data with errors, the cache (used at start, combined with fresh committed data, a broken cache or one from an older importer falls back), refresh timing, reload cooldown and the data status.
- **API:** every route, error codes, HTMX fragments, data errors and security headers.
- **Browser:** quick items, kind pills and double-click.
