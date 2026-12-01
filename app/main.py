"""Web layer: FastAPI routes, Jinja2 templates and HTMX fragments.

All loot logic lives in the engine and renderer. Every mutating route returns
JSON by default and an HTML fragment for HTMX requests (HX-Request header), and
sets `HX-Trigger: result-changed` so the Markdown preview refreshes.
"""

import dataclasses
import re
import uuid
from collections import OrderedDict
from html import escape
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.loaders import load_catalog
from app.loot_engine import LootEngine, UnknownIdError
from app.markdown_renderer import ordered_entries, render_compact, render_full
from app.models import LootResult, Owner

APP_DIR = Path(__file__).resolve().parent
Format = Literal["full", "compact"]
CHANGED = {"HX-Trigger": "result-changed"}
MAX_RESULTS = 20
SECURITY_HEADERS = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin"}


def dom_id(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "-", value)


def create_app(data_dir: Path | str | None = None) -> FastAPI:
    catalog = load_catalog(data_dir)
    engine = LootEngine(catalog)
    results: OrderedDict[str, LootResult] = OrderedDict()

    app = FastAPI(title="Encounter Loot Prep")
    app.state.catalog = catalog
    app.state.results = results
    app.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")

    templates = Jinja2Templates(directory=APP_DIR / "templates")
    templates.env.globals.update(
        ordered_entries=ordered_entries,
        q=lambda value: quote(value, safe=""),
        dom_id=dom_id,
        group_size=lambda result, owner: sum(o.source_id == owner.source_id for o in result.owners)
        if owner.kind == "creature" else 0,
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        return response

    def store(result: LootResult) -> None:
        """Keep only the most recent results in memory."""
        results[result.id] = result
        results.move_to_end(result.id)
        while len(results) > MAX_RESULTS:
            results.popitem(last=False)

    def is_htmx(request: Request) -> bool:
        return request.headers.get("HX-Request") == "true"

    def fragment(request: Request, name: str, **context) -> HTMLResponse:
        return templates.TemplateResponse(request, name, context, headers=CHANGED)

    def get_result(result_id: str) -> LootResult:
        result = results.get(result_id)
        if result is None:
            raise HTTPException(404, f"unknown result '{result_id}'")
        return result

    def get_owner(result: LootResult, owner_id: str) -> Owner:
        owner = result.owner(owner_id)
        if owner is None:
            raise HTTPException(404, f"unknown owner '{owner_id}'")
        return owner

    def owner_json(result: LootResult, owner: Owner) -> dict:
        return {
            "owner": dataclasses.asdict(owner),
            "entries": [dataclasses.asdict(e) for e in ordered_entries(result, owner)],
            "warnings": result.warnings.get(owner.id, []),
        }

    def owner_response(request: Request, result: LootResult, owner: Owner) -> Response:
        if is_htmx(request):
            return fragment(request, "owner.html", result=result, owner=owner)
        return JSONResponse(owner_json(result, owner), headers=CHANGED)

    def owners_response(request: Request, result: LootResult) -> Response:
        if is_htmx(request):
            return fragment(request, "owners.html", result=result)
        return JSONResponse(dataclasses.asdict(result), headers=CHANGED)

    def render(result: LootResult, fmt: Format) -> str:
        encounter = catalog.encounters.get(result.encounter_id)
        return (render_compact if fmt == "compact" else render_full)(result, encounter)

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

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request, encounter: str = "") -> HTMLResponse:
        selected = catalog.encounters.get(encounter) if encounter else None
        status = 404 if encounter and selected is None else 200
        return templates.TemplateResponse(
            request,
            "index.html",
            {"catalog": catalog, "selected": selected, "requested": encounter},
            status_code=status,
        )

    # --- encounters ---

    @app.get("/api/encounters")
    def list_encounters() -> list[dict]:
        return [{"id": e.id, "name": e.name} for e in catalog.encounters.values()]

    @app.get("/api/encounters/{encounter_id}")
    def get_encounter(encounter_id: str) -> dict:
        encounter = catalog.encounters.get(encounter_id)
        if encounter is None:
            raise HTTPException(404, f"unknown encounter '{encounter_id}'")
        return dataclasses.asdict(encounter)

    @app.post("/api/encounters/{encounter_id}/roll")
    def roll(request: Request, encounter_id: str) -> Response:
        if encounter_id not in catalog.encounters:
            raise HTTPException(404, f"unknown encounter '{encounter_id}'")
        if catalog.errors:
            raise HTTPException(409, "fix the data errors before rolling loot")
        result = engine.roll_encounter(encounter_id, result_id=uuid.uuid4().hex)
        store(result)
        if is_htmx(request):
            return fragment(request, "result.html", result=result)
        return JSONResponse(dataclasses.asdict(result), status_code=201, headers=CHANGED)

    # --- results ---

    @app.post("/api/results/{result_id}/reroll")
    def reroll_all(request: Request, result_id: str) -> Response:
        result = get_result(result_id)
        engine.reroll_all_unpinned(result)
        return owners_response(request, result)

    @app.post("/api/results/{result_id}/reset")
    def reset(request: Request, result_id: str) -> Response:
        result = engine.reset_draft(get_result(result_id))
        store(result)
        return owners_response(request, result)

    @app.post("/api/results/{result_id}/groups/{group_id}/reroll")
    def reroll_group(request: Request, result_id: str, group_id: str) -> Response:
        result = get_result(result_id)
        engine.reroll_group(result, group_id)
        return owners_response(request, result)

    @app.post("/api/results/{result_id}/owners/{owner_id}/reroll")
    def reroll_owner(request: Request, result_id: str, owner_id: str) -> Response:
        result = get_result(result_id)
        owner = get_owner(result, owner_id)
        engine.reroll_owner(result, owner_id)
        return owner_response(request, result, owner)

    @app.post("/api/results/{result_id}/owners/{owner_id}/pin")
    def pin_owner(
        request: Request, result_id: str, owner_id: str, state: Literal["on", "off"] = Query()
    ) -> Response:
        result = get_result(result_id)
        owner = get_owner(result, owner_id)
        engine.set_pins_for_owner(result, owner_id, state == "on")
        return owner_response(request, result, owner)

    @app.post("/api/results/{result_id}/entries/{entry_id}/pin")
    def toggle_pin(request: Request, result_id: str, entry_id: str) -> Response:
        result = get_result(result_id)
        entry = engine.toggle_pin(result, entry_id)
        return owner_response(request, result, get_owner(result, entry.owner_id))

    @app.delete("/api/results/{result_id}/entries/{entry_id}")
    def delete_entry(request: Request, result_id: str, entry_id: str) -> Response:
        result = get_result(result_id)
        owner_id = next((e.owner_id for e in result.entries if e.id == entry_id), None)
        engine.delete_entry(result, entry_id)
        return owner_response(request, result, get_owner(result, owner_id))

    # --- markdown ---

    @app.get("/api/results/{result_id}/markdown")
    def markdown(request: Request, result_id: str, format: Format = "full") -> Response:
        text = render(get_result(result_id), format)
        if is_htmx(request):
            return HTMLResponse(escape(text))
        return PlainTextResponse(text, media_type="text/markdown; charset=utf-8")

    @app.get("/api/results/{result_id}/markdown/download")
    def download(result_id: str, format: Format = "full") -> Response:
        result = get_result(result_id)
        suffix = "-compact" if format == "compact" else ""
        filename = f"{result.encounter_id}-loot{suffix}.md"
        return Response(
            render(result, format),
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    return app


app = create_app()
