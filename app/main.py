import os
import random
import tomllib
from html import escape
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from app.dice import parse_amount, resolve_quantity, roll_dice, weighted_choice

DATA_DIR = Path(os.environ.get("DATA_DIR", Path(__file__).resolve().parent.parent / "data"))

app = FastAPI(title="Encounter Loot Prep")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


def _sample_roll(table: dict, rng: random.Random) -> list[str]:
    """Temporary raw roll of a loot table. Replaced by the loot engine in M3."""
    lines = []
    for _ in range(resolve_quantity(table["table"].get("rolls", 1), rng)):
        entry = weighted_choice(table["entries"], rng, weight=lambda e: e["weight"])
        match entry["type"]:
            case "coins":
                dice, denomination = parse_amount(entry["amount"])
                lines.append(f"{roll_dice(dice, rng)} {denomination}")
            case "item":
                lines.append(f"{resolve_quantity(entry['quantity'], rng)} x {entry['item_id']}")
            case "gems":
                lines.append(f"{roll_dice(str(entry['count']), rng)} gems worth {entry['value_each_gp']} gp each")
            case "magic_item":
                lines.append(f"random {entry['rarity']} magic item")
            case _:
                lines.append("(nothing)")
    return lines


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    """Temporary dev page until the real UI in M5."""
    rng = random.Random()
    sections = []

    for path in sorted((DATA_DIR / "loot_tables").glob("*.toml")):
        with path.open("rb") as f:
            table = tomllib.load(f)
        rolled = "".join(f"<li>{escape(line)}</li>" for line in _sample_roll(table, rng))
        sections.append(f"<h3>{escape(table['table']['name'])}</h3><ul>{rolled}</ul>")

    encounters = "".join(
        f"<li>{escape(p.stem)}</li>" for p in sorted((DATA_DIR / "encounters").glob("*.toml"))
    )

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Encounter Loot Prep</title>
<style>body{{font-family:system-ui;background:#1e1e1e;color:#ddd;max-width:40rem;margin:2rem auto;padding:0 1rem}}</style>
</head><body>
<h1>Encounter Loot Prep</h1>
<p><em>Temporary dev page. The real UI arrives in M5. Reload for a new sample roll.</em></p>
<h2>Encounters</h2><ul>{encounters}</ul>
<h2>Sample loot table rolls</h2>{''.join(sections)}
</body></html>"""
