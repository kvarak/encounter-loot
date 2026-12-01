"""Markdown output for a LootResult.

Pure functions with no web dependencies. Owner order comes from
`result.owners`; entry text is used exactly as generated.
"""

from app.models import Encounter, GeneratedEntry, LootResult

TAGS = {"usable": " [usable]", "plot_item": " [plot item]"}
NOTHING = "Nothing of note"


def _title(result: LootResult, encounter: Encounter | None) -> str:
    return encounter.name if encounter else result.encounter_name


def _line(entry: GeneratedEntry, include_notes: bool = False) -> str:
    line = entry.text + TAGS.get(entry.usability, "")
    if include_notes and entry.notes:
        line += f": *{entry.notes}*"
    return line


def _warnings_section(result: LootResult) -> list[str]:
    lines = [
        f"- {owner.label}: {warning}"
        for owner in result.owners
        for warning in result.warnings.get(owner.id, [])
    ]
    return ["## GM warnings", *lines] if lines else []


def render_full(
    result: LootResult, encounter: Encounter | None = None, include_warnings: bool = False, include_notes: bool = False
) -> str:
    blocks = [f"# {_title(result, encounter)} - Loot Prep"]
    for owner in result.owners:
        lines = [f"- {_line(e, include_notes)}" for e in result.entries_for(owner.id)] or [f"- {NOTHING}"]
        blocks.append("\n".join([f"## {owner.label}", *lines]))
    if include_warnings and (warnings := _warnings_section(result)):
        blocks.append("\n".join(warnings))
    return "\n\n".join(blocks) + "\n"


def render_compact(
    result: LootResult, encounter: Encounter | None = None, include_warnings: bool = False, include_notes: bool = False
) -> str:
    blocks = []
    for owner in result.owners:
        # Notes contain commas, so entries are separated by semicolons when notes are shown.
        separator = "; " if include_notes else ", "
        items = separator.join(_line(e, include_notes) for e in result.entries_for(owner.id)) or NOTHING
        blocks.append(f"**{owner.label}:** {items}")
    if include_warnings and (warnings := _warnings_section(result)):
        blocks.append("\n".join(warnings))
    return "\n\n".join(blocks) + "\n" if blocks else ""
