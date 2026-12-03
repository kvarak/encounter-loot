# Development

## Make targets

| Target | Does |
|---|---|
| `make serve` | Stop a running app container, then serve http://localhost:8040 with auto-reload (`PORT=9000` to change); imports at run time, cached in `.cache/` (delete it to start over) |
| `make test` | `test-unit` and `test-browser` |
| `make test-unit` | Unit and API tests (a few seconds) |
| `make test-browser` | Playwright browser tests |
| `make import-loot` | Import Robert's sheets into `data/` (gitignored) and list references it could not resolve; `python tools/import_loot.py --cache DIR` reads saved `<sheet>--<tab>.csv` files. A cache in `.cache/` takes precedence |
| `make import-equipment` | Import the `dnd_` items using the rules pages in your local `../dnd` (`VARLYN_REPO`), to check rules edits before pushing |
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

Tests use their own fixture data in `tests/fixtures/data` and never reach the network (the importers are replaced by stand-ins or read sheet snippets). They cover dice, loaders and validation, name templates, quick items, both importers, the run-time import and cache, every route and, in a browser, the quick items page and its pills.
