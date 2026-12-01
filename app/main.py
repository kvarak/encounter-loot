from html import escape

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from app.loaders import load_catalog
from app.loot_engine import LootEngine

app = FastAPI(title="Encounter Loot Prep")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


def _list(items) -> str:
    return "<ul>" + "".join(f"<li>{escape(str(i))}</li>" for i in items) + "</ul>"


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    """Temporary read-only dev page until the real UI in M5. Reloads data on every request."""
    catalog = load_catalog()
    loot = LootEngine(catalog)

    issues = ""
    for label, found in (("Errors", catalog.errors), ("Warnings", catalog.warnings)):
        if found:
            issues += f"<h2>{label}</h2>" + _list(f"{i.source}: {i.message}" for i in found)

    encounters = ""
    for encounter_id in catalog.encounters:
        result = loot.roll_encounter(encounter_id)
        encounters += f"<h2>{escape(result.encounter_name)}</h2>"
        for owner in result.owners:
            lines = [
                e.text + {"usable": " [usable]", "plot_item": " [plot item]"}.get(e.usability, "")
                for e in result.entries_for(owner.id)
            ]
            warnings = "".join(f"<p class=warn>{escape(w)}</p>" for w in result.warnings.get(owner.id, []))
            encounters += f"<h3>{escape(owner.label)}</h3>{_list(lines or ['Nothing of note'])}{warnings}"

    counts = f"{len(catalog.creatures)} creatures, {len(catalog.items)} items, {len(catalog.loot_tables)} loot tables"

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Encounter Loot Prep</title>
<style>body{{font-family:system-ui;background:#1e1e1e;color:#ddd;max-width:40rem;margin:2rem auto;padding:0 1rem}}
.warn{{color:#e8b04b;font-size:.9em}}</style>
</head><body>
<h1>Encounter Loot Prep</h1>
<p><em>Temporary read-only dev page. The real UI arrives in M5. Reload for a new roll.</em></p>
<p>Loaded {counts}.</p>
{issues}{encounters}
</body></html>"""
