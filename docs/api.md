# API reference

See the [README](../README.md) for an overview.

All routes return JSON by default. When called by HTMX (`HX-Request: true`) `/api/quick-items` and the data routes return HTML fragments instead.

| Method | Path | Input | Success | Errors |
|---|---|---|---|---|
| `GET` | `/` | | 200 HTML (quick items) | |
| `POST` | `/api/quick-items` | form fields `kind=magic\|mundane` (required), `wealth=0..4` (poor to rich, default 2; mundane only), `count=1..20` (default 5), `source` (repeatable kind folder such as `weapons`; omitted = all kinds, empty values are ignored), `origin` (repeatable source: `varlyn`, `loot_sheets`, `open5e`, `5epub`, `fcg` or `custom`, see `ORIGINS` in `app/quick_items.py`; omitted = all, empty values are ignored) | 200 `{kind, wealth (mundane only), items: [{text, value_gp, notes, category, effects}]}` | 422 |
| `GET` | `/api/data-status` | | 200 `{source, loaded_at, items, sources, last_attempt, last_error, running}`; `source` is `repository`, `cache` or `live import` | |
| `POST` | `/api/data/reload` | | 200 data status; starts an import in the background unless one is running or the last attempt was under 5 minutes ago | |
| `GET` | `/credits` | | 200 HTML: the sources, their authors and licenses, and the license texts from `data/OPEN5E.md` and `data/FCG.md` | |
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
