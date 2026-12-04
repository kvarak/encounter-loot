"""Fetching sheet tabs (from Google or saved CSVs) and parsing them into tables (blocks)."""

import codecs
import csv
import io
import re
import urllib.request
from pathlib import Path

from app.importers.loot.common import Block, Entry, NUM, SOURCE_LENGTH


def fetch(url: str) -> str:
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.read().decode("utf-8")


def fetch_tabs(sheet_id: str) -> list[tuple[str, list[list[str]]]]:
    page = fetch(f"https://docs.google.com/spreadsheets/d/{sheet_id}/htmlview")
    tabs = re.findall(r'items\.push\(\{name: "((?:[^"\\]|\\.)*)", pageUrl: "[^"]*", gid: "(\d+)"', page)
    result = []
    for name, gid in tabs:
        text = fetch(f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}")
        result.append((codecs.decode(name, "unicode_escape"), list(csv.reader(io.StringIO(text)))))
    return result


def cached_tabs(cache: Path, sheet: str) -> list[tuple[str, list[list[str]]]]:
    """Tabs saved as <sheet>--<tab>.csv (tab names with spaces and symbols replaced by _)."""
    return [(path.stem.split("--", 1)[1], list(csv.reader(path.open(encoding="utf-8"))))
            for path in sorted(cache.glob(f"{sheet}--*.csv"))]


def find_blocks(sheet: str, tab: str, raw: list[list[str]]) -> list[Block]:
    width = max((len(r) for r in raw), default=0) + 8
    rows = [[c.strip() for c in r] + [""] * (width - len(r)) for r in raw]

    def is_entry(r: int, t: int) -> bool:
        row = rows[r]
        sized = NUM.match(row[t + 1]) or (row[t + 1] == "" and NUM.match(row[t + 2]))
        if not (NUM.match(row[t]) and sized) or row[t - 1] not in ("-", ""):
            return False
        if row[t - 1] == "" and t >= 2 and NUM.match(row[t - 2]):
            return False
        return bool(row[t + 2] or row[t + 3])

    blocks = []
    for t in range(1, width - 8):
        r = 0
        while r < len(rows):
            if not is_entry(r, t):
                r += 1
                continue
            start = r
            while r < len(rows) and is_entry(r, t):
                r += 1
            blocks.append(_block(sheet, tab, rows, t, start, r))
    return blocks


def _block(sheet: str, tab: str, rows: list[list[str]], t: int, start: int, end: int) -> Block:
    run = rows[start:end]
    first = t + 3 if sum(bool(NUM.match(row[t + 2])) for row in run) > len(run) / 2 else t + 2
    columns = []
    for c in range(first, first + 5):
        values = [row[c] for row in run]
        if any(v == "-" for v in values) and any(NUM.match(v) for v in values) or (
                c > first and all(NUM.match(v) or not v for v in values) and any(values)):
            break  # the next block's range columns
        columns.append(c)
    header_row = next((h for h in range(start - 1, -1, -1)
                       if any(rows[h][c] and not NUM.match(rows[h][c]) for c in range(t + 2, first + 5))), None)
    labels = {c: rows[header_row][c] for c in columns} if header_row is not None else {}
    att = next((c for c in columns if labels.get(c, "").lower().startswith("att")), None)
    if att is None:
        att = next((c for c in columns[1:] if any(row[c] == "Yes" for row in run)
                    and all(row[c] in ("Yes", "-", "") for row in run)), None)
    rest = [c for c in columns if c != att]
    name = rest[0] if rest else first
    desc = _description_column(run, rest[1:])
    header = ""
    for h in range(start - 1, -1, -1):  # the nearest short label above the entries (some sit in the "to" column)
        cells = [rows[h][c] for c in [name, *range(t + 2, first + 5), t]]
        label = next((c for c in cells if re.search(r"[A-Za-z]", c) and len(c) < 60
                      and not c.lower().startswith("att")), "")
        if label:
            header = label
            break
    entries = []
    for offset, row in enumerate(run):
        low = int(row[t - 2]) if row[t - 1] == "-" else int(row[t])
        if row[name]:
            entries.append(Entry(int(row[t]) - low + 1, row[name], row[desc] if desc else "",
                                 att is not None and row[att] == "Yes", start + offset))
    return Block(sheet, tab, header, entries, start, end - 1)


def _description_column(run: list[list[str]], columns: list[int]) -> int | None:
    """The column with the longest texts, if most rows fill it; short columns ("Here", "DMG", "Table A") are sources."""
    filled = [c for c in columns if sum(bool(row[c]) for row in run) >= len(run) / 2]
    if not filled:
        return None
    best = max(filled, key=lambda c: sum(len(row[c]) for row in run))
    return best if sum(len(row[best]) for row in run) / len(run) > SOURCE_LENGTH else None


def wonder_blocks(tab: str, raw: list[list[str]]) -> list[tuple[str, str, list[str]]]:
    """Things of Wonder: a column per item with its name, a description and numbered effects."""
    width = max(len(r) for r in raw)
    rows = [r + [""] * (width - len(r)) for r in raw]
    found = []
    for c in range(1, width):
        name = rows[0][c].strip()
        if not name or name.startswith("-") or name.lower().startswith("d") and NUM.match(name[1:]):
            continue  # dice labels and second columns of the same deck ("-- Discarding")
        card = c - 1 if tab == "Decks" else None
        effects = []
        for row in rows[1:]:
            text = row[c].strip()
            if not text or (card is None and NUM.match(text)):
                continue
            label = row[card].strip() if card is not None else ""
            effects.append(f"{label}: {text}" if label and not NUM.match(label) else text)
        # The row under the name is the description when it has text and no effect number (an empty one with only
        # the dice label, "d73", is not: the first effect is then effect 1).
        first = rows[1][c].strip() if len(rows) > 1 else ""
        described = tab != "Decks" and first and not NUM.match(first) and not NUM.match(rows[1][c - 1].strip() or "x")
        desc = effects.pop(0) if described and effects else ""
        if len(effects) >= 2:
            found.append((name.split("\n")[0].split(" -- ")[0].strip(" -"), desc, effects))
    return found
