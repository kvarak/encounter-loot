"""The build state shared by the per-sheet item builders."""

from dataclasses import dataclass, field

from app.importers.equipment import clean
from app.importers.loot.common import Block, Items, Report, Tabs, WordTables, key
from app.importers.loot.text import Resolver, convert


@dataclass
class Sheets:
    """Everything parsed from the table sheets, shared by the per-sheet item builders."""

    tabs: Tabs
    blocks: list[Block]
    resolver: Resolver
    report: Report
    word_tables: WordTables = field(default_factory=dict)
    items: Items = field(default_factory=dict)

    def find(self, sheet: str, tab: str, header: str) -> Block | None:
        return next((b for b in self.blocks if b.sheet == sheet and key(b.tab) == key(tab)
                     and key(b.header) == key(header)), None)

    def add(self, path: str, row: list) -> None:
        self.items.setdefault(path, []).append(row)

    def convert(self, text: str, sheet: str, tab: str) -> str:
        return convert(text, Block(sheet, tab, "", []), self.resolver, self.report)


def spell_tables(tabs: list[tuple[str, list[list[str]]]]) -> WordTables:
    """spells_level_0 ... spells_level_9 from the Spells tab of the Spells sheet (columns Name and Level)."""
    rows = next((raw for tab, raw in tabs if tab == "Spells"), [])
    if not rows:
        return {}
    name, level = rows[0].index("Name"), rows[0].index("Level")
    tables: WordTables = {}
    for row in rows[1:]:
        if len(row) > max(name, level) and row[name].strip() and row[level].strip().isdigit():
            tables.setdefault(f"spells_level_{row[level].strip()}", []).append([clean(row[name]), 1, "", "", ""])
    return tables
