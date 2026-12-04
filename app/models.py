from dataclasses import dataclass, field
from typing import Literal

from app.weights import Weights


# Varlyn usage dice, smallest first, with average uses before running out (Usage Dice table).
USAGE_DICE = ("d4", "d6", "d8", "d10", "d12", "d20")
AVERAGE_USES = {"d4": 2, "d6": 5, "d8": 9, "d10": 14, "d12": 20, "d20": 30}
# Varlyn flasks (Equipment rules, Flasks): flask die -> (average uses, cost as a multiple of the item's price).
FLASKS = {"d4": (1, 1.5), "d6": (3, 3), "d8": (9, 6), "d10": (14, 10), "d12": (20, 15)}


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



@dataclass
class Word:
    """One weighted choice in a word table; `text` may be empty and may hold [placeholders] itself."""

    text: str
    weight: int
    value_gp: float = 0.0  # added to the item's value
    value_multiplier: float = 1.0  # applied after all additions
    notes: str = ""
    effects: str = ""  # word table of effects the item gets when this word is rolled (a Deck of Many Things)



@dataclass
class WordTable:
    id: str
    words: list[Word]
    source: str = ""  # file under the data folder, e.g. "word_tables/varlyn/varlyn_weapon.csv"



@dataclass
class Catalog:
    items: dict[str, Item] = field(default_factory=dict)
    word_tables: dict[str, WordTable] = field(default_factory=dict)
    issues: list[ValidationIssue] = field(default_factory=list)
    item_weights: dict[str, int] = field(default_factory=dict)  # item id -> variety, set by the loader
    weights: Weights = field(default_factory=Weights)  # data/weights.toml
    possibilities: dict[str, int] = field(default_factory=dict)  # item id -> different names; filled when first asked

    def pick_weight(self, item: Item) -> int:
        """Chance of an item in random picks: templates that roll many names count for more."""
        return self.item_weights.get(item.id, 1)

    @property
    def errors(self) -> list[ValidationIssue]:
        return [issue for issue in self.issues if issue.level == "error"]

    @property
    def warnings(self) -> list[ValidationIssue]:
        return [issue for issue in self.issues if issue.level == "warning"]
