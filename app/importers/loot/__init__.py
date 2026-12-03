"""Import Robert's loot generator sheets: `make import-loot` (or `python tools/import_loot.py [--cache DIR]`), or at
run time (see app/runtime_import.py).

Public Google Sheets by Robertrigo (https://github.com/Robertrigo) hold random tables: pocket loot, a nonmagical
loot generator, magic items, item quirks, things of wonder and extra equipment, plus the shared word lists
([_w_Color] and friends, in the Wild sheet) and spells by level ({spell,N}, in the Spells sheet). Their tables become word tables in
data/word_tables/imported/ and a few items per sheet become the entry points that loot tables and
quick items can pick (the import_*.csv files in the kind folders of data/items/, such as
weapons/import_magic_finds.csv). Run it again to refresh; do not hand-edit the output.

A sheet tab holds side-by-side blocks of rows `from - to size [weight] text [description] [att]` under
a header row with the table's name. Texts use `[tableName]` references, `{a;b;c}` choices, `{x-y}`
ranges and a few `{keyword}`s, which map almost one to one onto the app's name templates.

Modules: common (ids, types, helpers), sheets (fetching and parsing tabs), text (keywords, references, conversion),
context (shared build state), pockets, found, wonder, equipment and magic (one entry item set per sheet; magic per
type, like Robert's generator), build (build, write, run).
"""

from app.importers.loot.build import build, existing_item_names, existing_item_prices, main, run, write
from app.importers.loot.common import SHEET_TITLES, SHEETS, Block, Report, base_name, key
from app.importers.loot.context import Sheets
from app.importers.loot.sheets import cached_tabs, fetch_tabs, find_blocks, wonder_blocks
from app.importers.loot.text import KEYWORDS, Resolver, convert, repair_braces, words_for

__all__ = ["KEYWORDS", "SHEETS", "SHEET_TITLES", "Block", "Report", "Resolver", "Sheets", "base_name", "build",
           "cached_tabs", "convert", "existing_item_names", "existing_item_prices", "fetch_tabs", "find_blocks", "key", "main",
           "repair_braces", "run", "wonder_blocks", "words_for", "write"]
