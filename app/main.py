"""Web layer: FastAPI routes, Jinja2 templates and HTMX fragments.

All loot logic lives in the engine and renderer. Every mutating route returns
JSON by default and an HTML fragment for HTMX requests (HX-Request header), and
sets `HX-Trigger: result-changed` so the Markdown preview refreshes.
"""

import dataclasses
import os
import random
import re
import uuid
from collections import OrderedDict
from html import escape
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from fastapi import FastAPI, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.loaders import load_catalog
from app.loot_engine import LootEngine, UnknownIdError
from app.markdown_renderer import render_compact, render_full
from app.models import Encounter, LootResult, Owner
from app.name_templates import effect_rows
from app.quick_items import MAX_COUNT, WEALTH, Kind, describe_wealth, generate, quick_sources

APP_DIR = Path(__file__).resolve().parent
Format = Literal["full", "compact"]
CHANGED = {"HX-Trigger": "result-changed"}
MAX_RESULTS = 20
SECURITY_HEADERS = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin"}


def dom_id(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "-", value)


class DraftStore(OrderedDict[str, LootResult]):
    """In-memory drafts, keeping only the most recently used ones."""

    def __init__(self, limit: int = MAX_RESULTS):
        super().__init__()
        self.limit = limit

    def put(self, result: LootResult) -> None:
        self[result.id] = result
        self.move_to_end(result.id)
        while len(self) > self.limit:
            self.popitem(last=False)

    def require(self, result_id: str) -> LootResult:
        result = self.get(result_id)
        if result is None:
            raise HTTPException(404, f"unknown result '{result_id}'")
        return result


def require_owner(result: LootResult, owner_id: str) -> Owner:
    owner = result.owner(owner_id)
    if owner is None:
        raise HTTPException(404, f"unknown owner '{owner_id}'")
    return owner


def owner_json(result: LootResult, owner: Owner) -> dict:
    return {
        "owner": dataclasses.asdict(owner),
        "entries": [dataclasses.asdict(e) for e in result.entries_for(owner.id)],
        "warnings": result.warnings.get(owner.id, []),
    }


def money(value_gp: float) -> str:
    """A value in the largest coin that shows it without fractions, e.g. 1,250 gp, 5 sp or 4 cp."""
    for coin, size in (("gp", 1), ("sp", 0.1), ("cp", 0.01)):
        amount = round(value_gp / size, 2)
        if amount == int(amount) and amount >= 1:
            return f"{int(amount):,} {coin}"
    return f"{value_gp:,.2f} gp" if value_gp else "worthless"


def goatcounter_script(url: str) -> str:
    """The count.js URL for a GoatCounter endpoint such as https://stats.example.com/count, or "" when off."""
    if not url.startswith("https://") or not url.endswith("/count"):
        return ""
    return url + ".js"


def is_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request") == "true"


def create_app(data_dir: Path | str | None = None) -> FastAPI:
    catalog = load_catalog(data_dir)
    engine = LootEngine(catalog)
    results = DraftStore()
    quick_rng = random.Random()

    app = FastAPI(title="Encounter Loot Prep")
    app.state.catalog = catalog
    app.state.results = results
    app.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")

    templates = Jinja2Templates(directory=APP_DIR / "templates")
    templates.env.globals.update(
        q=lambda value: quote(value, safe=""),
        dom_id=dom_id,
        money=money,
        effect_rows=effect_rows,
        # Optional pageview counting, as in the other kvarak.net apps; off unless GOATCOUNTER_URL is set.
        goatcounter=os.environ.get("GOATCOUNTER_URL", ""),
        goatcounter_script=goatcounter_script(os.environ.get("GOATCOUNTER_URL", "")),
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        return response

    def respond(request: Request, template: str, result: LootResult, data: dict, status: int = 200, **context):
        """HTML fragment for HTMX, JSON otherwise; both signal that the draft changed."""
        if is_htmx(request):
            return templates.TemplateResponse(request, template, {"result": result, **context}, headers=CHANGED)
        return JSONResponse(data, status_code=status, headers=CHANGED)

    def owner_response(request: Request, result: LootResult, owner: Owner) -> Response:
        return respond(request, "owner.html", result, owner_json(result, owner), owner=owner)

    def owners_response(request: Request, result: LootResult) -> Response:
        return respond(request, "owners.html", result, dataclasses.asdict(result))

    def require_encounter(encounter_id: str) -> Encounter:
        encounter = catalog.encounters.get(encounter_id)
        if encounter is None:
            raise HTTPException(404, f"unknown encounter '{encounter_id}'")
        return encounter

    def render(result: LootResult, fmt: Format, notes: bool = False) -> str:
        encounter = catalog.encounters.get(result.encounter_id)
        return (render_compact if fmt == "compact" else render_full)(result, encounter, include_notes=notes)

    @app.exception_handler(UnknownIdError)
    async def unknown_id(request: Request, exc: UnknownIdError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception) -> JSONResponse:
        # No stack traces or internals in responses; uvicorn still logs the error.
        return JSONResponse({"detail": "Internal server error"}, status_code=500, headers=SECURITY_HEADERS)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    # --- pages ---

    @app.get("/encounters", response_class=HTMLResponse)
    def encounters_page(request: Request, encounter: str = "") -> HTMLResponse:
        selected = catalog.encounters.get(encounter) if encounter else None
        status = 404 if encounter and selected is None else 200
        return templates.TemplateResponse(
            request,
            "index.html",
            {"catalog": catalog, "selected": selected, "requested": encounter, "page": "encounters"},
            status_code=status,
        )

    @app.get("/", response_class=HTMLResponse)
    def quick_page(request: Request) -> HTMLResponse:
        hints = [describe_wealth(w) for w in WEALTH]
        return templates.TemplateResponse(
            request,
            "quick.html",
            {"catalog": catalog, "page": "quick", "wealth": WEALTH, "hints": hints, "max_count": MAX_COUNT,
             "sources": quick_sources(catalog)},
        )

    # --- quick items ---

    @app.post("/api/quick-items")
    def quick_items(
        request: Request,
        kind: Kind = Form(),
        wealth: int = Form(2, ge=0, le=len(WEALTH) - 1),  # mundane items only
        count: int = Form(5, ge=1, le=MAX_COUNT),
        source: list[str] | None = Form(None),
    ) -> Response:
        # No `source` field means every file; the page always sends one (an empty value), so none ticked means nothing.
        sources = None if source is None else {s for s in source if s}
        items = generate(catalog, quick_rng, kind, WEALTH[wealth], count, sources)
        if is_htmx(request):
            context = {"items": items, "kind": kind, "wealth": WEALTH[wealth] if kind == "mundane" else None, "count": count}
            return templates.TemplateResponse(request, "quick_batch.html", context)
        body = {"kind": kind, "items": [dataclasses.asdict(i) for i in items]}
        if kind == "mundane":
            body["wealth"] = WEALTH[wealth]
        return JSONResponse(body)

    # --- encounters ---

    @app.get("/api/encounters")
    def list_encounters() -> list[dict]:
        return [{"id": e.id, "name": e.name} for e in catalog.encounters.values()]

    @app.get("/api/encounters/{encounter_id}")
    def get_encounter(encounter_id: str) -> dict:
        return dataclasses.asdict(require_encounter(encounter_id))

    @app.post("/api/encounters/{encounter_id}/roll")
    def roll(request: Request, encounter_id: str) -> Response:
        require_encounter(encounter_id)
        if catalog.errors:
            raise HTTPException(409, "fix the data errors before rolling loot")
        result = engine.roll_encounter(encounter_id, result_id=uuid.uuid4().hex)
        results.put(result)
        return respond(request, "result.html", result, dataclasses.asdict(result), status=201)

    # --- results ---

    @app.post("/api/results/{result_id}/reroll")
    def reroll_all(request: Request, result_id: str) -> Response:
        result = results.require(result_id)
        engine.reroll_all_unpinned(result)
        return owners_response(request, result)

    @app.post("/api/results/{result_id}/reset")
    def reset(request: Request, result_id: str) -> Response:
        result = engine.reset_draft(results.require(result_id))
        results.put(result)
        return owners_response(request, result)

    @app.post("/api/results/{result_id}/groups/{group_id}/reroll")
    def reroll_group(request: Request, result_id: str, group_id: str) -> Response:
        result = results.require(result_id)
        engine.reroll_group(result, group_id)
        return owners_response(request, result)

    @app.post("/api/results/{result_id}/owners/{owner_id}/reroll")
    def reroll_owner(request: Request, result_id: str, owner_id: str) -> Response:
        result = results.require(result_id)
        owner = require_owner(result, owner_id)
        engine.reroll_owner(result, owner_id)
        return owner_response(request, result, owner)

    @app.post("/api/results/{result_id}/owners/{owner_id}/pin")
    def pin_owner(
        request: Request, result_id: str, owner_id: str, state: Literal["on", "off"] = Query()
    ) -> Response:
        result = results.require(result_id)
        owner = require_owner(result, owner_id)
        engine.set_pins_for_owner(result, owner_id, state == "on")
        return owner_response(request, result, owner)

    @app.post("/api/results/{result_id}/entries/{entry_id}/pin")
    def toggle_pin(request: Request, result_id: str, entry_id: str) -> Response:
        result = results.require(result_id)
        entry = engine.toggle_pin(result, entry_id)
        return owner_response(request, result, require_owner(result, entry.owner_id))

    @app.delete("/api/results/{result_id}/entries/{entry_id}")
    def delete_entry(request: Request, result_id: str, entry_id: str) -> Response:
        result = results.require(result_id)
        entry = result.entry(entry_id)
        engine.delete_entry(result, entry_id)  # 404 via UnknownIdError if entry is None
        return owner_response(request, result, require_owner(result, entry.owner_id))

    # --- markdown ---

    @app.get("/api/results/{result_id}/markdown")
    def markdown(request: Request, result_id: str, format: Format = "full", notes: bool = False) -> Response:
        text = render(results.require(result_id), format, notes)
        if is_htmx(request):
            return HTMLResponse(escape(text))
        return PlainTextResponse(text, media_type="text/markdown; charset=utf-8")

    @app.get("/api/results/{result_id}/markdown/download")
    def download(result_id: str, format: Format = "full", notes: bool = False) -> Response:
        result = results.require(result_id)
        suffix = "-compact" if format == "compact" else ""
        filename = f"{result.encounter_id}-loot{suffix}.md"
        return Response(
            render(result, format, notes),
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    return app


app = create_app()
