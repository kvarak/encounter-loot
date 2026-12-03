"""Build all tables and items, write them and run the import."""

import argparse
import csv
import re
import shutil
from collections.abc import Callable
from pathlib import Path

from app.importers.loot.common import Block, DATA, ITEM_HEADER, Items, OUTPUT_FILES, Report, SHEETS, Tabs, WORD_HEADER, WordTables, base_name, key
from app.importers.loot.context import Sheets, spell_tables
from app.importers.loot.equipment import equipment_items
from app.importers.loot.found import found_items
from app.importers.loot.magic import magic_items
from app.importers.loot.pockets import pocket_items
from app.importers.loot.sheets import cached_tabs, fetch_tabs, find_blocks
from app.importers.loot.text import PLUS_WORDS, Resolver, WILD_LISTS, WILD_TABS, words_for
from app.importers.loot.wonder import wonder_items


def build(tabs: Tabs, existing_names: set[str], prices: dict[str, float] | None = None
          ) -> tuple[WordTables, Items, Report]:
    """`prices`: Varlyn item prices by key(name), for the found texts."""
    report = Report()
    blocks = [b for sheet in ("pockets", "loot", "magic", "quirk") for tab, raw in tabs.get(sheet, [])
              for b in find_blocks(sheet, tab, raw) if b.entries]
    wild_headers = {key(h) for h in WILD_LISTS.values()}
    blocks += [b for tab, raw in tabs.get("wild", []) for b in find_blocks("wild", tab, raw)
               if b.entries and (tab in WILD_TABS or key(b.header) in wild_headers)]
    sheets = Sheets(tabs, blocks, Resolver(blocks, report), report)
    sheets.word_tables = {b.id: words_for(b, sheets.resolver, report, headers_by_entry(blocks)) for b in blocks}
    sheets.word_tables["keyword_plus"] = [[text, weight, "", "", ""] for text, weight in PLUS_WORDS]
    sheets.word_tables.update(spell_tables(tabs.get("spells", [])))
    pocket_items(sheets)
    found_items(sheets, prices or {})
    magic_items(sheets)
    wonder_items(sheets)
    equipment_items(sheets, existing_names)
    return sheets.word_tables, sheets.items, report


def headers_by_entry(blocks: list[Block]) -> dict[tuple[str, str, str], Block]:
    """Tables by (sheet, tab, header key). Two tables with one name in a tab: the larger one is the list."""
    headers: dict[tuple[str, str, str], Block] = {}
    for b in sorted(blocks, key=lambda b: len(b.entries)):
        if b.header:
            headers[(b.sheet, b.tab, key(b.header))] = b
    for b in blocks:  # "Ring" names "Ring (1d1000)", "Staff" names "Staffs"
        for k in (key(re.sub(r"\(.*\)", "", b.header)), key(b.header).rstrip("s")):
            headers.setdefault((b.sheet, b.tab, k), b)
    return headers


def write(word_tables: WordTables, items: Items, data: Path = DATA, log: Callable[[str], None] = print) -> None:
    words_out, items_out = data / "word_tables" / "imported", data / "items"
    shutil.rmtree(words_out, ignore_errors=True)
    words_out.mkdir(parents=True)
    for table_id, rows in sorted(word_tables.items()):
        if rows:
            _write_csv(words_out / f"{table_id}.csv", WORD_HEADER, rows)
    for old in [p for name in (*OUTPUT_FILES, "found_loot.csv") for p in items_out.rglob(name)]:
        old.unlink()  # earlier output, possibly in another folder
    for file, rows in sorted(items.items()):
        (items_out / file).parent.mkdir(parents=True, exist_ok=True)
        _write_csv(items_out / file, ITEM_HEADER, rows)
        log(f"{file}: {len(rows)} items")
    log(f"{sum(1 for r in word_tables.values() if r)} word tables in word_tables/imported")


def _write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def existing_item_names(data: Path = DATA) -> set[str]:
    names = set()
    for path in (data / "items").rglob("*.csv"):
        if path.name in OUTPUT_FILES:
            continue
        names.update(base_name(row["name"]) for row in csv.DictReader(path.open(encoding="utf-8")))
    return names


def existing_item_prices(data: Path = DATA) -> dict[str, float]:
    """Prices of the Varlyn equipment list items (dnd_ files) by key(name)."""
    prices = {}
    for path in sorted((data / "items").rglob("dnd_*.csv")):
        for row in csv.DictReader(path.open(encoding="utf-8")):
            if row.get("value_gp"):
                prices.setdefault(key(row["name"]), float(row["value_gp"]))
    return prices


def run(data: Path = DATA, cache: Path | None = None, log: Callable[[str], None] = print) -> Report:
    """Import all loot generator sheets into data (from Google, or from saved CSVs in cache)."""
    tabs = {sheet: cached_tabs(cache, sheet) if cache else fetch_tabs(sheet_id) for sheet, sheet_id in SHEETS.items()}
    word_tables, items, report = build(tabs, existing_item_names(data), existing_item_prices(data))
    write(word_tables, items, data, log)
    if report.unresolved:
        log(f"{len(report.unresolved)} references not found (left as plain words):")
        for ref, where in sorted(report.unresolved.items()):
            log(f"  [{ref}] in {', '.join(sorted(where))}")
    if report.fixed:
        log(f"{len(report.fixed)} texts with broken syntax were repaired:")
        for line in report.fixed:
            log(f"  {line}")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--cache", type=Path, help="read <sheet>--<tab>.csv files from this folder instead of Google")
    run(cache=parser.parse_args().cache)
    return 0
