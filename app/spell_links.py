"""Spell names in shown notes and effects (never in item names), linked to their entry on the dnd site's spell list.

The spell list is the spells_level_N word tables (Robert's Spells sheet, the same sheet the site's spell list is built
from). Many spells are common words ("Light", "Sleep", "Shield"), so a name is linked when it was rolled from the spell
tables, when it has several words and is written as on the site ("Planar Binding"), or when the text marks it as a
spell in any case ("the planar binding spell", "cast Frostbite").
"""

import re

from markupsafe import Markup, escape

from app.models import Catalog
from app.name_templates import SPELL_TABLE_PREFIX

SPELLS_URL = "https://dnd.rigo.nu/RulesMagic/spells.html#"  # anchors are the spell names without spaces
START, END = r"(?<![\w>#])", r"(?![\w<])"  # not inside a word or a link already made
_cache: list[tuple[Catalog, re.Pattern | None, dict[str, str]]] = []


def spell_url(spell: str) -> str:
    return SPELLS_URL + re.sub(r"\s", "", spell)


def link_spells(text: str, catalog: Catalog, rolled=()) -> Markup:
    """The text, escaped, with the spells in it linked."""
    html = str(escape(text))
    if rolled:
        html = _link(re.compile(START + f"({_alternatives(rolled)})" + END), html, {r.lower(): r for r in rolled})
    pattern, names = _spell_list(catalog)
    return Markup(_link(pattern, html, names) if pattern else html)


def _link(pattern: re.Pattern, html: str, names: dict[str, str]) -> str:
    def link(match: re.Match) -> str:
        found = next(g for g in match.groups() if g)
        url = escape(spell_url(names.get(found.lower(), found)))
        tag = f'<a class="spell" href="{url}" target="_blank" rel="noopener">{found}</a>'
        start = match.start(match.groups().index(found) + 1) - match.start()
        return match.group(0)[:start] + tag + match.group(0)[start + len(found):]
    return pattern.sub(link, html)


def _alternatives(spells) -> str:
    return "|".join(re.escape(str(escape(s))) for s in sorted(set(spells), key=len, reverse=True))


def _spell_list(catalog: Catalog) -> tuple[re.Pattern | None, dict[str, str]]:
    """The pattern for the catalog's spell list, made once per loaded catalog."""
    if _cache and _cache[0][0] is catalog:
        return _cache[0][1], _cache[0][2]
    spells = sorted({w.text.strip() for table_id, table in catalog.word_tables.items()
                     if table_id.startswith(SPELL_TABLE_PREFIX) for w in table.words if w.text.strip()})
    pattern = None
    if spells:
        every, several = _alternatives(spells), _alternatives([s for s in spells if " " in s])
        pattern = re.compile("|".join(filter(None, [
            START + f"({several})" + END if several else "",
            rf"(?i:{START}({every})(?=\s+spells?\b))",
            rf"(?i:\bcast(?:s|ing)?\s+(?:the\s+)?)({every}){END}",
        ])))
    _cache[:] = [(catalog, pattern, {s.lower(): s for s in spells})]
    return pattern, _cache[0][2]
