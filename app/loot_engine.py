"""Loot generation, pinning and rerolling.

Pure Python: no web or rendering code. All randomness comes from the injected
`random.Random`. The Catalog is trusted (the loaders already dropped invalid
records), so lookups by id here do not need to handle missing data.
"""

import random
import uuid
from dataclasses import dataclass, field

from app.dice import parse_amount, resolve_quantity, roll_dice, weighted_choice
from app.models import (
    AVERAGE_USES,
    FLASK_COST,
    USAGE_DICE,
    Catalog,
    CreatureGroup,
    Encounter,
    GeneratedEntry,
    Item,
    LootResult,
    LootTable,
    LootTableEntry,
    Owner,
    SceneCache,
    Usability,
)
from app.name_templates import effect_list, fill, is_template
from app.validation import can_use, compatibility_warnings

GP_PER_COIN = {"pp": 10.0, "gp": 1.0, "ep": 0.5, "sp": 0.1, "cp": 0.01}  # also the display order
# Natural order within an owner: equipment slots in this order, then loot (slot None).
SLOT_ORDER = {"weapon": 0, "backup_weapon": 1, "armor": 2, "shield": 3, "ammunition": 4, "coins": 5}


def natural_order(entries: list[GeneratedEntry]) -> list[GeneratedEntry]:
    """Sort by slot, keeping the existing order within a slot (pinned entries never jump)."""
    return sorted(entries, key=lambda e: SLOT_ORDER.get(e.slot, len(SLOT_ORDER)))


class UnknownIdError(LookupError):
    """An encounter, owner, group or entry id that does not exist."""


def item_text(name: str, plural: str, quantity: int) -> str:
    if quantity == 1:
        return name
    if plural:
        return f"{quantity} {plural}"
    return f"{quantity} x {name}"


def lower_first(text: str) -> str:
    return text[:1].lower() + text[1:]


def coins_text(coins: dict[str, int]) -> str:
    return ", ".join(f"{coins[d]} {d}" for d in GP_PER_COIN if coins.get(d))


def gems_text(count: int, value_each_gp: float) -> str:
    noun = "gem" if count == 1 else "gems"
    each = "" if count == 1 else " each"
    return f"{count} {noun} worth {value_each_gp:g} gp{each}"


@dataclass
class ItemDescription:
    text: str  # including quantity or usage die, e.g. "12 arrows" or "Arrows (usage die d8)"
    value_gp: float
    quantity: int
    usage_die: str | None
    notes: str
    effects: list[str] = field(default_factory=list)


def describe_item(
    item: Item,
    quantity: int,
    catalog: Catalog,
    rng: random.Random,
    flask: bool = False,
    usage_die: list[str] | None = None,
) -> ItemDescription:
    """One generated item: placeholders filled, usage dice and flasks applied."""
    filled = fill(item, catalog, rng)
    plural = "" if is_template(item.name) else item.plural
    die = None
    if flask:
        # A flask holds an uncertain number of doses, tracked with a usage die (Varlyn Flasks).
        die = _usage_die(rng, usage_die, "d12")
        text, value, quantity = f"Flask of {lower_first(filled.name)} (usage die {die})", filled.value_gp * FLASK_COST[die], 1
    elif item.usage_die:
        # Stacks and kits: the price buys a full usage die; a smaller die is worth fewer uses.
        die = _usage_die(rng, usage_die, item.usage_die)
        value = filled.value_gp * AVERAGE_USES[die] / AVERAGE_USES[item.usage_die]
        text, quantity = f"{filled.name} (usage die {die})", 1
    else:
        text, value = item_text(filled.name, plural, quantity), filled.value_gp * quantity
    effects = effect_list(item.effects, catalog, rng) if item.effects else []
    return ItemDescription(text, round(value, 2), quantity, die, filled.notes, effects)


def _usage_die(rng: random.Random, requested: list[str] | None, max_die: str) -> str:
    """The requested die (or one of them), else a random die up to the item's maximum."""
    if requested:
        return rng.choice(requested)
    return rng.choice(USAGE_DICE[: USAGE_DICE.index(max_die) + 1])


class LootEngine:
    def __init__(self, catalog: Catalog, rng: random.Random | None = None):
        self.catalog = catalog
        self.rng = rng or random.Random()

    # --- public API ---

    def roll_encounter(self, encounter_id: str, result_id: str | None = None) -> LootResult:
        encounter = self.catalog.encounters.get(encounter_id)
        if encounter is None:
            raise UnknownIdError(f"unknown encounter '{encounter_id}'")

        result = LootResult(
            id=result_id or uuid.uuid4().hex,
            encounter_id=encounter.id,
            encounter_name=encounter.name,
            owners=self._owners(encounter),
        )
        for owner in result.owners:
            result.entries.extend(self._generate(result, owner, kept=[]))
            self._refresh_warnings(result, owner)
        return result

    def reroll_owner(self, result: LootResult, owner_id: str) -> LootResult:
        self._reroll(result, [self._owner(result, owner_id)])
        return result

    def reroll_group(self, result: LootResult, group_id: str) -> LootResult:
        owners = [o for o in result.owners if o.kind == "creature" and o.source_id == group_id]
        if not owners:
            raise UnknownIdError(f"unknown creature group '{group_id}'")
        self._reroll(result, owners)
        return result

    def reroll_all_unpinned(self, result: LootResult) -> LootResult:
        self._reroll(result, result.owners)
        return result

    def reset_draft(self, result: LootResult) -> LootResult:
        """Throw away all entries and pins and roll fresh, keeping the result id."""
        return self.roll_encounter(result.encounter_id, result_id=result.id)

    def toggle_pin(self, result: LootResult, entry_id: str) -> GeneratedEntry:
        entry = self._entry(result, entry_id)
        entry.pinned = not entry.pinned
        return entry

    def set_pins_for_owner(self, result: LootResult, owner_id: str, pinned: bool) -> LootResult:
        self._owner(result, owner_id)
        for entry in result.entries_for(owner_id):
            entry.pinned = pinned
        return result

    def delete_entry(self, result: LootResult, entry_id: str) -> LootResult:
        """Remove an entry immediately, even if it is pinned."""
        entry = self._entry(result, entry_id)
        result.entries.remove(entry)
        self._refresh_warnings(result, result.owner(entry.owner_id))
        return result

    # --- owners ---

    def _owners(self, encounter: Encounter) -> list[Owner]:
        owners = []
        for group in encounter.creature_groups:
            count = max(1, resolve_quantity(group.count, self.rng))
            for n in range(1, count + 1):
                label = group.label if count == 1 else f"{group.label} {n}"
                owners.append(Owner(id=f"{group.id}#{n}", label=label, kind="creature", source_id=group.id))
        for cache in encounter.scene_caches:
            owners.append(Owner(id=cache.id, label=cache.label, kind="cache", source_id=cache.id))
        return owners

    def _owner(self, result: LootResult, owner_id: str) -> Owner:
        owner = result.owner(owner_id)
        if owner is None:
            raise UnknownIdError(f"unknown owner '{owner_id}'")
        return owner

    def _entry(self, result: LootResult, entry_id: str) -> GeneratedEntry:
        entry = result.entry(entry_id)
        if entry is None:
            raise UnknownIdError(f"unknown entry '{entry_id}'")
        return entry

    def _group(self, result: LootResult, owner: Owner) -> CreatureGroup:
        encounter = self.catalog.encounters[result.encounter_id]
        return next(g for g in encounter.creature_groups if g.id == owner.source_id)

    def _cache(self, result: LootResult, owner: Owner) -> SceneCache:
        encounter = self.catalog.encounters[result.encounter_id]
        return next(c for c in encounter.scene_caches if c.id == owner.source_id)

    # --- reroll ---

    def _reroll(self, result: LootResult, owners: list[Owner]) -> None:
        targets = {o.id for o in owners}
        rebuilt: list[GeneratedEntry] = []
        for owner in result.owners:
            current = result.entries_for(owner.id)
            kept = [e for e in current if e.pinned]
            # A fully pinned owner is finished: rerolling must not add anything to it.
            if owner.id not in targets or (current and len(kept) == len(current)):
                rebuilt.extend(current)
                continue
            rebuilt.extend(natural_order(kept + self._generate(result, owner, kept)))
        result.entries = rebuilt
        for owner in owners:
            self._refresh_warnings(result, owner)

    # --- generation ---

    def _generate(self, result: LootResult, owner: Owner, kept: list[GeneratedEntry]) -> list[GeneratedEntry]:
        """Fresh entries for one owner. `kept` are pinned entries that stay."""
        fresh: list[GeneratedEntry] = []
        plot_ids = {e.item_id for e in kept if e.usability == "plot_item" and e.item_id}

        def add(entry: GeneratedEntry | None) -> None:
            if entry is None:
                return
            if entry.usability == "plot_item" and entry.item_id:
                if entry.item_id in plot_ids:
                    return
                plot_ids.add(entry.item_id)
            fresh.append(entry)

        if owner.kind == "cache":
            table = self.catalog.loot_tables[self._cache(result, owner).loot_table]
            for entry in self._roll_table(result, owner, table, source="cache"):
                add(entry)
        else:
            group = self._group(result, owner)
            for entry in self._equipment(result, owner, group, kept):
                add(entry)
            add(self._purse(result, owner, group, kept))
            if group.loot_table:
                for entry in self._roll_table(result, owner, self.catalog.loot_tables[group.loot_table], source="loot"):
                    add(entry)
        return natural_order(self._merge_coins(result, owner, fresh, kept))

    def _merge_coins(
        self, result: LootResult, owner: Owner, fresh: list[GeneratedEntry], kept: list[GeneratedEntry]
    ) -> list[GeneratedEntry]:
        """All coins for one owner become a single entry, e.g. "9 gp, 3 sp".

        A pinned coin entry is kept as it is, so fresh coins are dropped instead of piling up on rerolls.
        """
        coin_entries = [e for e in fresh if e.coins]
        others = [e for e in fresh if not e.coins]
        if not coin_entries or any(e.coins for e in kept):
            return others
        total: dict[str, int] = {}
        for entry in coin_entries:
            for denomination, amount in entry.coins.items():
                total[denomination] = total.get(denomination, 0) + amount
        sources = {e.source for e in coin_entries}
        source = sources.pop() if len(sources) == 1 else "loot"
        return [*others, self._coin_entry(result, owner, total, source)]

    def _coin_entry(self, result: LootResult, owner: Owner, coins: dict[str, int], source: str) -> GeneratedEntry:
        return self._new_entry(
            result, owner, source=source, text=coins_text(coins),
            usability=self._usability(result, owner, None, []),
            value_gp=round(sum(n * GP_PER_COIN[d] for d, n in coins.items()), 2),
            tags=["coins"], slot="coins", coins=dict(coins),
        )

    def _new_entry(self, result: LootResult, owner: Owner, **fields) -> GeneratedEntry:
        entry = GeneratedEntry(id=f"e{result.next_entry_number}", owner_id=owner.id, owner_label=owner.label, **fields)
        result.next_entry_number += 1
        return entry

    def _item_entry(
        self,
        result: LootResult,
        owner: Owner,
        item: Item,
        quantity: int,
        source: str,
        entry_tags: list[str] | None = None,
        slot: str | None = None,
        flask: bool = False,
        usage_die: list[str] | None = None,
    ) -> GeneratedEntry:
        tags = list(entry_tags) if entry_tags else list(item.tags)
        described = describe_item(item, quantity, self.catalog, self.rng, flask, usage_die)
        return self._new_entry(
            result,
            owner,
            source=source,
            text=described.text,
            usability=self._usability(result, owner, item, tags),
            value_gp=described.value_gp,
            tags=tags,
            item_id=item.id,
            quantity=described.quantity,
            slot=slot,
            usage_die=described.usage_die,
            notes=described.notes,
            effects=described.effects,
        )

    def _usability(self, result: LootResult, owner: Owner, item: Item | None, tags: list[str]) -> Usability:
        if "plot_item" in tags:
            return "plot_item"
        if owner.kind == "cache":
            return "cache"
        if "usable" in tags and item is not None:
            creature = self.catalog.creatures[self._group(result, owner).creature_id]
            return "usable" if can_use(creature, item) else "carried"
        return "carried"

    def _equipment(
        self, result: LootResult, owner: Owner, group: CreatureGroup, kept: list[GeneratedEntry]
    ) -> list[GeneratedEntry]:
        if not group.equipment_template:
            return []
        template = self.catalog.equipment_templates[group.equipment_template]
        filled = {e.slot: e for e in kept if e.slot}
        entries = []

        weapons = []
        for slot, choices in (("weapon", template.weapon), ("backup_weapon", template.backup_weapon)):
            entry = filled.get(slot)
            if entry is None and choices:
                entry = self._item_entry(result, owner, self.catalog.items[self.rng.choice(choices)], 1, "equipment", slot=slot)
                entries.append(entry)
            if entry is not None:
                weapons.append(self.catalog.items[entry.item_id])

        for slot in ("armor", "shield"):
            item_id = getattr(template, slot)
            if item_id and slot not in filled:
                entries.append(self._item_entry(result, owner, self.catalog.items[item_id], 1, "equipment", slot=slot))

        ammo = template.ammunition
        if ammo and "ammunition" not in filled:
            # Ammunition comes with whichever weapon fires it, preferred or backup.
            if any("ammunition" in w.tags for w in weapons) and self.rng.random() < ammo.chance:
                item = self.catalog.items[ammo.item_id]
                quantity = 1 if item.usage_die else resolve_quantity(ammo.quantity, self.rng)
                if quantity > 0:
                    entries.append(self._item_entry(
                        result, owner, item, quantity, "equipment", slot="ammunition", usage_die=ammo.usage_die))
        return entries

    def _purse(
        self, result: LootResult, owner: Owner, group: CreatureGroup, kept: list[GeneratedEntry]
    ) -> GeneratedEntry | None:
        """Incidental gold from equipment_budget_gp; merged with the owner's other coins."""
        if not group.equipment_budget_gp or any(e.coins for e in kept):
            return None
        gp = resolve_quantity(group.equipment_budget_gp, self.rng)
        if gp <= 0:
            return None
        return self._coin_entry(result, owner, {"gp": gp}, "equipment")

    def _roll_table(self, result: LootResult, owner: Owner, table: LootTable, source: str) -> list[GeneratedEntry]:
        # Each pick is independent; a "none" result uses up its pick.
        picks = (weighted_choice(table.entries, self.rng) for _ in range(resolve_quantity(table.rolls, self.rng)))
        return [entry for pick in picks if (entry := self._pick(result, owner, pick, source))]

    def _pick(self, result: LootResult, owner: Owner, pick: LootTableEntry, source: str) -> GeneratedEntry | None:
        """One loot-table result as an entry, or None for "none", zero rolls or an empty pool."""
        match pick.type:
            case "coins":
                dice, denomination = parse_amount(pick.amount)
                amount = roll_dice(dice, self.rng)
                if amount <= 0:
                    return None
                return self._coin_entry(result, owner, {denomination: amount}, source)
            case "item":
                quantity = resolve_quantity(pick.quantity, self.rng)
                if quantity <= 0:
                    return None
                return self._item_entry(result, owner, self.catalog.items[pick.item_id], quantity, source, pick.tags,
                                        flask=pick.flask, usage_die=pick.usage_die)
            case "magic_item" | "random_item":
                pool = self.catalog.item_pool(pick)
                quantity = resolve_quantity(pick.quantity, self.rng) if pick.type == "random_item" else 1
                if not pool or quantity <= 0:
                    return None
                item = weighted_choice(pool, self.rng, weight=self.catalog.pick_weight)
                return self._item_entry(result, owner, item, quantity, source, pick.tags,
                                        flask=pick.flask, usage_die=pick.usage_die)
            case "gems":
                count = resolve_quantity(pick.count, self.rng)
                if count <= 0:
                    return None
                return self._new_entry(
                    result, owner, source=source, text=gems_text(count, pick.value_each_gp),
                    usability=self._usability(result, owner, None, pick.tags),
                    value_gp=round(count * pick.value_each_gp, 2), tags=["gems", *pick.tags], quantity=count,
                )
        return None


    # --- warnings ---

    def _refresh_warnings(self, result: LootResult, owner: Owner | None) -> None:
        """Compatibility warnings for the owner's current equipment. Never filters entries."""
        if owner is None or owner.kind != "creature":
            return
        creature = self.catalog.creatures[self._group(result, owner).creature_id]
        messages = []
        for entry in result.entries_for(owner.id):
            if entry.source == "equipment" and entry.item_id:
                messages.extend(compatibility_warnings(creature, self.catalog.items[entry.item_id]))
        if messages:
            result.warnings[owner.id] = list(dict.fromkeys(messages))
        else:
            result.warnings.pop(owner.id, None)
