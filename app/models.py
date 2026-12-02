from dataclasses import dataclass, field
from typing import Literal


# Varlyn usage dice, smallest first, with average uses before running out (Usage Dice table).
USAGE_DICE = ("d4", "d6", "d8", "d10", "d12", "d20")
AVERAGE_USES = {"d4": 2, "d6": 5, "d8": 9, "d10": 14, "d12": 20, "d20": 30}


@dataclass
class ValidationIssue:
    level: Literal["error", "warning"]
    source: str  # file (and line) or record the problem is in
    message: str


@dataclass
class Item:
    id: str
    name: str
    category: str
    subtype: str
    rarity: str
    value_gp: float
    requires_attunement: bool
    equippable: bool
    usable_by: list[str]
    tags: list[str]
    plural: str = ""
    weight_lb: float = 0.0
    notes: str = ""
    usage_die: str = ""  # max usage die for stacks and kits, e.g. "d12"
    flask: bool = False  # can be bought in a flask
    source: str = ""  # kind folder under items/ (e.g. "weapons"), or the file name for top-level files
    origin: str = ""  # file name without .csv (e.g. "dnd_equipment"); says where the item comes from
    effects: str = ""  # word table listing all its effects (a Deck of Many Things), shown in full
    pick_weight: float = 0.0  # fixed chance in random picks instead of the variety (may be a fraction); 0 = use the variety



@dataclass
class Word:
    """One weighted choice in a word table; `text` may be empty and may hold [placeholders] itself."""

    text: str
    weight: int
    value_gp: float = 0.0  # added to the item's value
    value_multiplier: float = 1.0  # applied after all additions
    notes: str = ""



@dataclass
class WordTable:
    id: str
    words: list[Word]



@dataclass
class Catalog:
    items: dict[str, Item] = field(default_factory=dict)
    word_tables: dict[str, WordTable] = field(default_factory=dict)
    issues: list[ValidationIssue] = field(default_factory=list)
    item_weights: dict[str, float] = field(default_factory=dict)  # item id -> pick_weight or variety, set by the loader

    def pick_weight(self, item: Item) -> int:
        """Chance of an item in random picks: templates that roll many names count for more.
        In hundredths, so fractional pick_weight values work with integer weighted choice."""
        return max(1, round(100 * self.item_weights.get(item.id, 1)))

    @property
    def errors(self) -> list[ValidationIssue]:
        return [issue for issue in self.issues if issue.level == "error"]

    @property
    def warnings(self) -> list[ValidationIssue]:
        return [issue for issue in self.issues if issue.level == "warning"]
