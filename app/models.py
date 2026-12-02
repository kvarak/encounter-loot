from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from app.validation import ValidationIssue

Quantity = int | str

# Varlyn usage dice, smallest first, with average uses before running out (Usage Dice table).
USAGE_DICE = ("d4", "d6", "d8", "d10", "d12", "d20")
AVERAGE_USES = {"d4": 2, "d6": 5, "d8": 9, "d10": 14, "d12": 20, "d20": 30}
# Flask cost as a multiple of the base item price, by flask usage die (Varlyn Flasks table).
FLASK_COST = {"d4": 1.5, "d6": 3, "d8": 6, "d10": 10, "d12": 15}


@dataclass
class Creature:
    id: str
    name: str
    cr: float
    size: str
    creature_type: str
    proficiencies: list[str]
    tags: list[str]
    armor_class: int
    hit_points: int
    speed: int
    strength: int
    dexterity: int
    constitution: int
    intelligence: int
    wisdom: int
    charisma: int
    notes: str = ""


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
    effects: str = ""  # word table listing all its effects (a Deck of Many Things), shown in full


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
class AmmunitionTemplate:
    item_id: str
    quantity: Quantity
    chance: float
    usage_die: list[str] | None = None  # for usage-die ammunition; random from the list


@dataclass
class EquipmentTemplate:
    id: str
    weapon: list[str] = field(default_factory=list)  # preferred weapon; more than one = pick one
    backup_weapon: list[str] = field(default_factory=list)  # the other kind (melee/ranged), weaker
    armor: str | None = None
    shield: str | None = None
    ammunition: AmmunitionTemplate | None = None

    def item_ids(self) -> list[str]:
        ids = [*self.weapon, *self.backup_weapon, self.armor, self.shield, self.ammunition and self.ammunition.item_id]
        return [i for i in ids if i]


@dataclass
class LootTableEntry:
    id: str
    weight: int
    type: Literal["coins", "item", "magic_item", "random_item", "gems", "none"]
    tags: list[str] = field(default_factory=list)
    amount: str | None = None  # coins, e.g. "1d6 sp"
    item_id: str | None = None  # item
    quantity: Quantity = 1  # item
    rarity: str | None = None  # magic_item
    category: str | None = None  # random_item filter
    tag: str | None = None  # random_item filter
    max_value_gp: float | None = None  # random_item filter
    flask: bool = False  # item / random_item: generate a flask (random_item: only flask items)
    usage_die: list[str] | None = None  # item / random_item: usage die for stacks, kits and flasks
    count: Quantity | None = None  # gems
    value_each_gp: float | None = None  # gems


@dataclass
class LootTable:
    id: str
    name: str
    entries: list[LootTableEntry]
    rolls: Quantity = 1


@dataclass
class CreatureGroup:
    id: str
    label: str
    creature_id: str
    count: Quantity  # integer or dice string, resolved at roll time
    loot_table: str | None = None
    role: str = ""
    equipment_template: str | None = None
    equipment_budget_gp: str | None = None


@dataclass
class SceneCache:
    id: str
    label: str
    loot_table: str
    lock_dc: int | None = None
    notes: str = ""


@dataclass
class Encounter:
    id: str
    name: str
    creature_groups: list[CreatureGroup]
    scene_caches: list[SceneCache]
    party_level: int = 1
    terrain: str = ""
    summary: str = ""


Usability = Literal["usable", "carried", "plot_item", "cache"]


@dataclass
class GeneratedEntry:
    id: str
    owner_id: str
    owner_label: str
    source: Literal["equipment", "loot", "cache"]
    text: str  # display text including quantity, e.g. "12 arrows" or "23 gp"
    usability: Usability
    value_gp: float
    tags: list[str]
    item_id: str | None = None
    quantity: int = 1
    slot: str | None = None  # weapon, backup_weapon, armor, shield, ammunition or coins
    usage_die: str | None = None  # current usage die of a stack, kit or flask
    notes: str = ""  # item notes (damage, AC, effect); shown in Markdown only on request
    effects: list[str] = field(default_factory=list)  # the item's whole effect table, in order
    coins: dict[str, int] = field(default_factory=dict)  # denomination -> amount, coin entries only
    pinned: bool = False

    @property
    def usable(self) -> bool:
        return self.usability == "usable"


@dataclass
class Owner:
    """One creature instance (bandits#2) or scene cache (toll_chest)."""

    id: str
    label: str
    kind: Literal["creature", "cache"]
    source_id: str  # creature group id or scene cache id


@dataclass
class LootResult:
    id: str
    encounter_id: str
    encounter_name: str
    owners: list[Owner] = field(default_factory=list)  # encounter order
    entries: list[GeneratedEntry] = field(default_factory=list)  # grouped by owner, in owner order
    warnings: dict[str, list[str]] = field(default_factory=dict)  # owner id -> messages
    next_entry_number: int = 1

    def owner(self, owner_id: str) -> Owner | None:
        return next((o for o in self.owners if o.id == owner_id), None)

    def entry(self, entry_id: str) -> GeneratedEntry | None:
        return next((e for e in self.entries if e.id == entry_id), None)

    def entries_for(self, owner_id: str) -> list[GeneratedEntry]:
        return [e for e in self.entries if e.owner_id == owner_id]

    def group_size(self, owner: Owner) -> int:
        """Number of creature instances in the owner's group (0 for caches)."""
        if owner.kind != "creature":
            return 0
        return sum(o.kind == "creature" and o.source_id == owner.source_id for o in self.owners)


@dataclass
class Catalog:
    creatures: dict[str, Creature] = field(default_factory=dict)
    items: dict[str, Item] = field(default_factory=dict)
    word_tables: dict[str, WordTable] = field(default_factory=dict)
    equipment_templates: dict[str, EquipmentTemplate] = field(default_factory=dict)
    loot_tables: dict[str, LootTable] = field(default_factory=dict)
    encounters: dict[str, Encounter] = field(default_factory=dict)
    issues: "list[ValidationIssue]" = field(default_factory=list)
    item_weights: dict[str, int] = field(default_factory=dict)  # item id -> variety, set by the loader

    def pick_weight(self, item: Item) -> int:
        """Chance of an item in random picks: templates that roll many names count for more."""
        return self.item_weights.get(item.id, 1)

    def item_pool(self, entry: LootTableEntry) -> list[Item]:
        """Items a magic_item or random_item entry can pick from, sorted by id for reproducible rolls."""
        def matches(item: Item) -> bool:
            if entry.type == "magic_item":
                return item.category == "magic_item" and item.rarity == entry.rarity
            return (
                (not entry.flask or item.flask)
                and (entry.category is None or item.category == entry.category)
                and (entry.tag is None or entry.tag in item.tags)
                and (entry.max_value_gp is None or item.value_gp <= entry.max_value_gp)
            )
        return sorted((i for i in self.items.values() if matches(i)), key=lambda i: i.id)

    @property
    def errors(self) -> "list[ValidationIssue]":
        return [issue for issue in self.issues if issue.level == "error"]

    @property
    def warnings(self) -> "list[ValidationIssue]":
        return [issue for issue in self.issues if issue.level == "warning"]
