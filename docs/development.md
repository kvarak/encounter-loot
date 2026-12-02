# Development

See the [README](../README.md) for an overview.

## Make targets

| Target | Does |
|---|---|
| `make serve` | Run the app at http://localhost:8040 with auto-reload (`make serve PORT=9000` to change the port) |
| `make test` | `test-unit` and `test-browser` |
| `make test-unit` | Unit and API tests in the `python:3.12-slim` image (about 3 s) |
| `make test-browser` | Playwright browser tests in the `mcr.microsoft.com/playwright/python` image |
| `make import-loot` | Re-import the loot generator sheets (pocket loot, nonmagical loot, magic items, quirks, things of wonder, extra equipment) into `data/word_tables/imported/` and the import files in the kind folders under `data/items/`; prints references it could not resolve. `python tools/import_loot.py --cache DIR` reads saved `<sheet>--<tab>.csv` files instead |
| `make import-equipment` | Re-import items from the Varlyn equipment sheet and the rules pages in `../dnd` (`VARLYN_REPO`); review the diff before committing |
| `make build` | Build the app image (only needed after changing `requirements.txt`) |
| `make shell` | Shell in the app container |
| `make clean` | Stop the container and remove the images |

Code edits reload automatically. Data is read at startup, so restart `make serve` (or touch a `.py` file) after editing `data/`.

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

Tests use their own small data set in `tests/fixtures/data`, so the shipped `data/` can change freely. Only two tests read `data/`: it must load without issues, and every shipped encounter must roll without warnings.

- **Dice:** parsing, limits, seeded rolls and weighted choice.
- **Loaders:** every error and warning case, against broken copies of the fixture data.
- **Loot engine:** owners and order, templates and weapon pairs, coins, usage dice, flasks, plot-item deduplication, pins, rerolls, delete and reset.
- **Markdown:** golden full and compact output, notes and the optional warnings section.
- **Importer:** price parsing, naming, notes and rules parsing (offline).
- **API:** every route, error codes, HTMX fragments, the draft cap and security headers.
- **Browser:** the full workflow, rerolls without prompts, reset, delete, the error banner, a 390 px layout and keyboard focus.
