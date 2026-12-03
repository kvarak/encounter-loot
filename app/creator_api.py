"""Read-only JSON for people writing item and word table files: what tables and item filters exist, and a way to
roll any template before putting it in a file. Everything reflects the data loaded right now."""

import random
from collections import Counter

from fastapi import APIRouter, HTTPException, Request

from app.items import describe_item
from app.loaders import placeholder_problem
from app.models import Catalog, Item
from app.name_templates import PLACEHOLDER, is_template

MAX_ROLLS = 50
router = APIRouter(prefix="/api")


def _catalog(request: Request) -> Catalog:
    return request.app.state.catalog


@router.get("")
def index() -> dict:
    return {
        "/api/word-tables?q=": "all word tables (q filters by id): file, number of words and a few examples",
        "/api/word-tables/{id}": "one word table: its words and the tables and items that use it",
        "/api/filters": "categories and tags for [category=...] and [tag=...], with how many plain items match",
        "/api/try?template=&n=": "roll a name template n times, e.g. template=[varlyn_weapon] of {fire;frost}",
        "/api/data-status": "where the loaded data comes from and when it was imported",
    }


@router.get("/word-tables")
def word_tables(request: Request, q: str = "") -> list[dict]:
    tables = _catalog(request).word_tables.values()
    return [{"id": t.id, "file": t.source, "words": len(t.words), "examples": [w.text for w in t.words[:5]]}
            for t in sorted(tables, key=lambda t: t.id) if q.lower() in t.id]


@router.get("/word-tables/{table_id}")
def word_table(request: Request, table_id: str) -> dict:
    catalog = _catalog(request)
    table = catalog.word_tables.get(table_id)
    if table is None:
        raise HTTPException(404, f"no word table '{table_id}'")
    total = sum(w.weight for w in table.words)
    return {
        "id": table.id,
        "file": table.source,
        "use": f"[{table.id}]",
        "words": [{"text": w.text, "weight": w.weight, "chance": f"{100 * w.weight / total:.1f}%",
                   "value_gp": w.value_gp, "value_multiplier": w.value_multiplier, "notes": w.notes}
                  for w in table.words],
        "used_by_tables": sorted(t.id for t in catalog.word_tables.values()
                                 if any(_uses(w.text, table_id) or _uses(w.notes, table_id) for w in t.words)),
        "used_by_items": sorted(i.id for i in catalog.items.values() if _uses(i.name, table_id)),
    }


@router.get("/filters")
def filters(request: Request) -> dict:
    plain = [i for i in _catalog(request).items.values() if not is_template(i.name)]
    return {
        "categories": dict(sorted(Counter(i.category for i in plain).items())),
        "tags": dict(sorted(Counter(t for i in plain for t in i.tags).items())),
        "note": "[category=x], [tag=x] and [id=x] insert a plain item (no placeholders or dice); combine with spaces",
    }


@router.get("/try")
def try_template(request: Request, template: str, n: int = 5) -> dict:
    catalog = _catalog(request)
    if problem := placeholder_problem(catalog, template):
        raise HTTPException(400, problem)
    item = Item(id="try", name=template, category="gear", subtype="", rarity="standard", value_gp=0,
                requires_attunement=False, equippable=False, usable_by=["any"], tags=[])
    rng = random.Random()
    rolls = [describe_item(item, catalog, rng) for _ in range(max(1, min(n, MAX_ROLLS)))]
    return {"template": template, "rolls": [{"name": r.text, "value_gp": r.value_gp, "notes": r.notes} for r in rolls]}


def _uses(text: str, table_id: str) -> bool:
    return any(ref.strip() == table_id for ref in PLACEHOLDER.findall(text or ""))
