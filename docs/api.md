# API reference

See the [README](../README.md) for an overview.

All routes return JSON by default. When called by HTMX (`HX-Request: true`) the result routes and `/api/quick-items` return HTML fragments instead. Every route that changes a draft sets `HX-Trigger: result-changed`.

| Method | Path | Query | Success | Errors |
|---|---|---|---|---|
| `GET` | `/` | | 200 HTML (quick items) | |
| `GET` | `/encounters` | `encounter` (optional) | 200 HTML | 404 unknown encounter |
| `POST` | `/api/quick-items` | form fields `kind=magic\|mundane` (required), `wealth=0..4` (poor to rich, default 2; mundane only), `count=1..20` (default 5), `source` (repeatable item file name such as `magic_weapons`; omitted = all files, empty values are ignored) | 200 `{kind, wealth (mundane only), items: [{text, value_gp, notes, category}]}` | 422 |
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
| `GET` | `/api/results/{result_id}/markdown` | `format=full\|compact` (default `full`), `notes=true\|false` (default `false`) | 200 `text/markdown` | 404, 422 |
| `GET` | `/api/results/{result_id}/markdown/download` | `format=full\|compact`, `notes=true\|false` | 200 attachment | 404, 422 |

Owner ids contain `#`, which must be URL-encoded as `%23` (`captain%231`). Errors are `{"detail": "..."}`; unexpected server errors return 500 `{"detail": "Internal server error"}` without internals. All responses carry `X-Content-Type-Options: nosniff` and `Referrer-Policy: same-origin`.

## Examples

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

Quick items (form-encoded, like an HTML form):

```sh
curl -X POST -d kind=magic -d wealth=3 -d count=5 http://localhost:8040/api/quick-items
```
