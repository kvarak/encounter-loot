"""Web layer: FastAPI routes, Jinja2 templates and HTMX fragments.

Routes return JSON by default and an HTML fragment for HTMX requests (HX-Request header).
"""

import dataclasses
import os
import random
import re
from html import unescape
from pathlib import Path

from fastapi import FastAPI, Form, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.creator_api import router as creator_router
from app.importers import loot
from app.loaders import apply_weights, data_dir_from_env
from app.models import Catalog
from app.name_templates import effect_rows
from app.quick_items import MAX_COUNT, Kind, describe_wealth, generate, quick_origins, quick_sources, stats
from app.runtime_import import RuntimeImporter, cache_dir_from_env, load_starting_data
from app.spell_links import link_spells
from app.weights import FILE as WEIGHTS_FILE, WEALTH

APP_DIR = Path(__file__).resolve().parent
SECURITY_HEADERS = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin"}


def money(value_gp: float) -> str:
    """A value in the largest coin that shows it without fractions, e.g. 1,250 gp, 5 sp or 4 cp."""
    for coin, size in (("gp", 1), ("sp", 0.1), ("cp", 0.01)):
        amount = round(value_gp / size, 2)
        if amount == int(amount) and amount >= 1:
            return f"{int(amount):,} {coin}"
    return f"{value_gp:,.2f} gp" if value_gp else "worthless"


def amount(count: int) -> str:
    """A large count in words: 950, 12,400, 3.4 million, 1.2 billion."""
    for size, word in ((10**15, "quadrillion"), (10**12, "trillion"), (10**9, "billion"), (10**6, "million")):
        if count >= size:
            return f"{count / size:.1f}".removesuffix(".0") + f" {word}"
    return f"{count:,}"


def markdown_links(html: str) -> str:
    """Linked HTML text (spell links) as Markdown: [name](url), the rest unescaped."""
    return unescape(re.sub(r'<a [^>]*href="([^"]+)"[^>]*>([^<]*)</a>', r"[\2](\1)", html))


def goatcounter_script(url: str) -> str:
    """The count.js URL for a GoatCounter endpoint such as https://stats.example.com/count, or "" when off."""
    if not url.startswith("https://") or not url.endswith("/count"):
        return ""
    return url + ".js"


def is_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request") == "true"


# License and attribution texts shipped with the data, shown on the credits page.
LICENSE_FILES = [("Open5e and Black Flag: attributions, ORC notice and Open Game License", "OPEN5E.md"),
                 ("Fantasy Content Generator: MIT License", "FCG.md")]


def static_url(name: str) -> str:
    """A static file's URL with its modification time, so browsers fetch it again after a change."""
    return f"/static/{name}?v={int((APP_DIR / 'static' / name).stat().st_mtime)}"


def create_app(data_dir: Path | str | None = None, runtime_import: bool | None = None,
               cache_dir: Path | str | None = None) -> FastAPI:
    base = Path(data_dir) if data_dir else data_dir_from_env()
    cache = Path(cache_dir) if cache_dir else cache_dir_from_env()
    catalog, status = load_starting_data(base, cache)
    quick_rng = random.Random()

    app = FastAPI(title="Encounter Loot Prep")
    # Routes read app.state.catalog on every request, so a run-time import can swap in new data.
    app.state.catalog = catalog
    app.state.data_status = status

    def use_catalog(new: Catalog) -> None:
        app.state.catalog = new
        app.state.weights_mtime = weights_mtime()

    # data/weights.toml is read again when it changes, so tuning the chances needs no restart or import.
    def weights_mtime() -> float:
        path = base / WEIGHTS_FILE
        return path.stat().st_mtime if path.exists() else 0.0

    app.state.weights_mtime = weights_mtime()

    if runtime_import is None:
        runtime_import = os.environ.get("IMPORT_AT_RUNTIME", "").lower() in ("1", "true", "yes")
    hours = float(os.environ.get("IMPORT_EVERY_HOURS", "24"))
    app.state.importer = RuntimeImporter(base, use_catalog, status, hours, cache)
    if runtime_import:
        app.state.importer.start()  # the reload link works either way
    app.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")

    templates = Jinja2Templates(directory=APP_DIR / "templates")
    templates.env.globals.update(
        static_url=static_url,
        app_version=os.environ.get("APP_VERSION", "dev"),
        money=money,
        amount=amount,
        link_spells=lambda text, spells=(): link_spells(text, app.state.catalog, spells),
        item_markdown=lambda item, kind: item_markdown(item, kind),
        data_status=lambda: app.state.data_status,
        effect_rows=effect_rows,
        # Optional pageview counting, as in the other kvarak.net apps; off unless GOATCOUNTER_URL is set.
        goatcounter=os.environ.get("GOATCOUNTER_URL", ""),
        goatcounter_script=goatcounter_script(os.environ.get("GOATCOUNTER_URL", "")),
    )

    def item_markdown(item, kind: str) -> str:
        """An item as Markdown, for copying: the name in bold with its tags, its notes and its whole effects table."""
        def md(text: str, spells=()) -> str:
            return markdown_links(str(link_spells(text, app.state.catalog, spells)))

        tags = []
        if kind == "mundane":
            tags = [item.category.replace("_", " "), "value varies" if item.unpriced else money(item.value_gp)]
        elif item.category == "magic_consumable" and not item.flask:
            tags = ["one use"]
        lines = [f"**{item.text}**" + (f" ({', '.join(tags)})" if tags else "")]  # names are never linked
        lines += [md(line, item.spells) for line in item.notes.split("\n") if line.strip()]
        text = "  \n".join(lines)  # a hard line break between the name and each note line
        if item.effects:
            die, rows = effect_rows(item.effects)
            table = [f"| d{die} | Effect |", "|---|---|"]
            table += [f"| {label} | {md(effect).replace('|', '\\|')} |" for label, effect in rows]
            text += "\n\n" + "\n".join(table)
        return text

    @app.middleware("http")
    async def fresh_weights(request: Request, call_next):
        if (mtime := weights_mtime()) != app.state.weights_mtime:
            apply_weights(app.state.catalog, base)
            app.state.weights_mtime = mtime
        return await call_next(request)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        return response

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception) -> JSONResponse:
        # No stack traces or internals in responses; uvicorn still logs the error.
        return JSONResponse({"detail": "Internal server error"}, status_code=500, headers=SECURITY_HEADERS)

    @app.get("/", response_class=HTMLResponse)
    def quick_page(request: Request) -> HTMLResponse:
        hints = [describe_wealth(w, app.state.catalog.weights) for w in WEALTH]
        return templates.TemplateResponse(
            request,
            "quick.html",
            {"catalog": app.state.catalog, "wealth": WEALTH, "hints": hints, "max_count": MAX_COUNT,
             "sources": quick_sources(app.state.catalog), "origins": quick_origins(app.state.catalog)},
        )

    @app.post("/api/quick-items")
    def quick_items(
        request: Request,
        kind: Kind = Form(),
        wealth: int = Form(2, ge=0, le=len(WEALTH) - 1),  # mundane items only
        count: int = Form(5, ge=1, le=MAX_COUNT),
        source: list[str] | None = Form(None),
        origin: list[str] | None = Form(None),
    ) -> Response:
        # No `source` (`origin`) field means every kind (origin); the page always sends one (an empty value),
        # so none ticked means nothing.
        sources = None if source is None else {s for s in source if s}
        origins = None if origin is None else {o for o in origin if o}
        items = generate(app.state.catalog, quick_rng, kind, WEALTH[wealth], count, sources, origins)
        if is_htmx(request):
            context = {"items": items, "kind": kind, "wealth": WEALTH[wealth] if kind == "mundane" else None}
            return templates.TemplateResponse(request, "quick_batch.html", context)
        body = {"kind": kind, "items": [dataclasses.asdict(i) for i in items]}
        if kind == "mundane":
            body["wealth"] = WEALTH[wealth]
        return JSONResponse(body)

    @app.get("/api/stats")
    def quick_stats(
        request: Request,
        wealth: int = Query(2, ge=0, le=len(WEALTH) - 1),
        source: list[str] | None = Query(None),
        origin: list[str] | None = Query(None),
    ) -> Response:
        """What the generators can make with these pills (same fields as /api/quick-items) and its chances."""
        sources = None if source is None else {s for s in source if s}
        origins = None if origin is None else {o for o in origin if o}
        found = stats(app.state.catalog, WEALTH[wealth], sources, origins)
        if is_htmx(request):
            return templates.TemplateResponse(request, "quick_stats.html", {"stats": found, "wealth": WEALTH[wealth]})
        return JSONResponse(dataclasses.asdict(found) | {"wealth": WEALTH[wealth]})

    def status_response(request: Request) -> Response:
        if is_htmx(request):
            return templates.TemplateResponse(request, "data_status.html", {})
        body = jsonable_encoder(dataclasses.asdict(app.state.data_status))
        return JSONResponse(body, headers={"Cache-Control": "no-store"})

    @app.get("/api/data-status")
    def data_status(request: Request) -> Response:
        return status_response(request)

    @app.post("/api/data/reload")
    def reload_data(request: Request) -> Response:
        """Import the sheets again now (in the background); ignored while running or just after an attempt."""
        app.state.importer.reload_soon()
        return status_response(request)

    @app.get("/credits", response_class=HTMLResponse)
    def credits(request: Request) -> Response:
        licenses = [(title, (base / name).read_text()) for title, name in LICENSE_FILES if (base / name).exists()]
        sheets = [(title, f"https://docs.google.com/spreadsheets/d/{loot.SHEETS[key]}") for key, title in loot.SHEET_TITLES.items()]
        return templates.TemplateResponse(
            request, "credits.html", {"catalog": app.state.catalog, "licenses": licenses, "loot_sheets": sheets})

    app.include_router(creator_router)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
