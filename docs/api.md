# API reference

All routes return JSON by default. When called by HTMX (`HX-Request: true`) `/api/quick-items` and the data routes return HTML fragments instead.

| Method | Path | Input | Success | Errors |
|---|---|---|---|---|
| `GET` | `/` | | 200 HTML (quick items) | |
| `POST` | `/api/quick-items` | form fields `kind=magic\|mundane` (required), `wealth=0..4` (poor to rich, default 2; mundane only), `count=1..20` (default 5), `source` (repeatable kind folder such as `weapons`; omitted = all kinds, empty values are ignored), `origin` (repeatable: `varlyn`, `loot_sheets`, `open5e`, `fcg` or `custom`; same rules) | 200 `{kind, wealth (mundane only), items: [{text, value_gp, notes, category, effects, unpriced, spells, flask}]}; `unpriced` items (books and letters) have no set worth; `spells` are the spells rolled into the item, which the page links to the dnd site; `flask` means a potion came in a flask (not "one use")` | 422 |
| `GET` | `/api/stats` | `wealth`, `source` and `origin` as for quick items (query string) | 200 `{possibilities: {magic, mundane, magic_capped, mundane_capped}, magic_kinds, magic_origins, mundane_categories, mundane_origins, wealth}`: how many different items (names) the generators can make (`*_capped`: over 10^15) and `[label, percent]` chances. HTMX gets the stats panel | 422 |
| `GET` | `/api/data-status` | | 200 `{source, loaded_at, items, sources, last_attempt, last_error, running}`; `source` is `repository`, `cache` or `live import` | |
| `POST` | `/api/data/reload` | | 200 data status; starts an import in the background unless one is running or the last attempt was under 5 minutes ago | |
| `GET` | `/api` | | 200 the routes below, for writing item and word table files | |
| `GET` | `/api/word-tables` | `q` (part of the id, optional) | 200 `[{id, file, words, examples}]` for every loaded table | |
| `GET` | `/api/word-tables/{id}` | | 200 `{id, file, use, words: [{text, weight, chance, value_gp, value_multiplier, notes}], used_by_tables, used_by_items}` | 404 |
| `GET` | `/api/filters` | | 200 `{categories, tags}` with how many plain items each `[category=...]` or `[tag=...]` can insert | |
| `GET` | `/api/try` | `template` (a name template), `n=1..50` (default 5) | 200 `{template, rolls: [{name, value_gp, notes}]}` | 400 with what is wrong |
| `GET` | `/credits` | | 200 HTML: sources, authors, licenses and license texts | |
| `GET` | `/health` | | 200 `{"status": "ok"}` | |

Errors are `{"detail": "..."}`; unexpected server errors return 500 `{"detail": "Internal server error"}` without internals. All responses carry `X-Content-Type-Options: nosniff` and `Referrer-Policy: same-origin`.

## Examples

Quick items (form-encoded, like an HTML form):

```sh
curl -X POST -d kind=mundane -d wealth=3 -d count=5 http://localhost:8040/api/quick-items
curl -X POST -d kind=magic -d source=weapons -d source=armor http://localhost:8040/api/quick-items
```

Data status and reload:

```sh
curl http://localhost:8040/api/data-status
curl -X POST http://localhost:8040/api/data/reload
```

Writing your own items (everything reflects the data loaded right now):

```sh
curl "http://localhost:8040/api/word-tables?q=varlyn"
curl http://localhost:8040/api/word-tables/varlyn_weapon
curl http://localhost:8040/api/filters
curl -G --data-urlencode "template=[varlyn_weapon] of {fire;frost}" http://localhost:8040/api/try
```
