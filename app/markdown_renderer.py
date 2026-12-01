"""Markdown output for a LootResult.

Pure functions with no web dependencies. Owner order comes from
`result.owners`; entry text is used exactly as generated.
"""

from app.models import Encounter, GeneratedEntry, LootResult, Owner

TAGS = {"usable": " [usable]", "plot_item": " [plot item]"}
NOTHING = "Nothing of note"


def _title(result: LootResult, encounter: Encounter | None) -> str:
    return encounter.name if encounter else result.encounter_name


def _ordered_entries(result: LootResult, owner: Owner) -> list[GeneratedEntry]:
    entries = result.entries_for(owner.id)
    return [e for e in entries if e.pinned] + [e for e in entries if not e.pinned]


def _line(entry: GeneratedEntry) -> str:
    return entry.text + TAGS.get(entry.usability, "")


def _warnings_section(result: LootResult) -> list[str]:
    lines = [
        f"- {owner.label}: {warning}"
        for owner in result.owners
        for warning in result.warnings.get(owner.id, [])
    ]
    return ["## GM warnings", *lines] if lines else []


def render_full(result: LootResult, encounter: Encounter | None = None, include_warnings: bool = False) -> str:
    blocks = [f"# {_title(result, encounter)} - Loot Prep"]
    for owner in result.owners:
        lines = [f"- {_line(e)}" for e in _ordered_entries(result, owner)] or [f"- {NOTHING}"]
        blocks.append("\n".join([f"## {owner.label}", *lines]))
    if include_warnings and (warnings := _warnings_section(result)):
        blocks.append("\n".join(warnings))
    return "\n\n".join(blocks) + "\n"


def render_compact(result: LootResult, encounter: Encounter | None = None, include_warnings: bool = False) -> str:
    blocks = []
    for owner in result.owners:
        items = ", ".join(_line(e) for e in _ordered_entries(result, owner)) or NOTHING
        blocks.append(f"**{owner.label}:** {items}")
    if include_warnings and (warnings := _warnings_section(result)):
        blocks.append("\n".join(warnings))
    return "\n\n".join(blocks) + "\n" if blocks else ""
