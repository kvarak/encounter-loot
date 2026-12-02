# Using the app

See the [README](../README.md) for an overview.

The app has two pages, linked at the top: **[Quick items](#quick-items)** (the main page, `/`) and **[Encounters](#encounters)** (`/encounters`).

## Encounters

1. **Choose an encounter** from the dropdown. Its summary, creatures and caches are shown.
2. Click **Roll loot**. Every creature (Bandit 1, Bandit 2, ...) and scene cache gets a card with equipment, coins and loot.
3. **Pin** entries you want to keep with ☆. Pinned entries show a filled ★ and a green edge. In each card header, ★ pins all and ☆ unpins all entries of that card. Pinning never moves an entry.
4. **Reroll** unpinned entries:
   - ↻ in a card header: that creature or cache.
   - ↻ all: every creature in that group (for example all bandits).
   - **Reroll all unpinned** above the cards: the whole encounter.
   A card whose entries are all pinned is never changed by a reroll.
5. ✕ **deletes** an entry immediately, even if it is pinned.
6. **Reset draft** throws away everything (pins included) and rolls fresh.
7. Choose **Full** or **Compact** Markdown and tick **Show notes** to add item notes (damage, AC, effects) in italics.
8. **Copy Markdown** copies exactly what the preview shows.

None of the buttons ask for confirmation. Compatibility warnings (for example a creature without proficiency in its weapon) appear in orange on the card; they are never part of the Markdown.

The server keeps the 20 most recent drafts in memory. Refreshing the page or restarting the app loses the current draft; copy the Markdown to keep it.

## Quick items

For a handful of items without an encounter, for example a shop shelf, a pickpocket's haul or a chest you did not prepare.

1. Set **Number of items** (1 to 20).
2. **Magic items** has no slider; for **Mundane items**, move the slider from Poor to Rich. The text under it says what that means:
   - Magic items: any magic item, lasting or one use (potions, scrolls, candles; marked "one use"). Untick **Potions and consumables** to leave the one-use ones out. Rarity and price are not shown, since they can never be judged well for every item.
   - Mundane items: everything that is not magic or a plot item; wealth sets the value band, from 1 gp and less (poor) to 100 gp and up (rich). Categories get a share by the square root of their size, so a band full of poisons still gives varied results.
   - Both: items are weighted by how many different names they can roll, so a template such as "[prefix] [weapon] [suffix]" comes up more often than one fixed item.
3. Optionally untick some **Include** pills to the right of the buttons. Each pill is a kind of item, such as Weapons or Clothing, from every source and magic or not (✦ feeds magic items, ⚒ mundane items); all are ticked by default. Double-click a pill to tick only that one; double-click it again to tick all. With none ticked for a kind, its card says No items match.
4. Click the button. A card with the items appears at the top of the results; older cards move down. Items do not repeat within one card when there are enough to choose from.
5. Items with a table of their own (Deck of Many Things, Chaos Weapon, Bag of Beans) show a collapsed **dN effects table** with every entry. In encounter Markdown with **Show notes**, Full lists the table under the item and Compact says how big it is.
6. ✕ removes one item or a whole card. **Clear** removes everything.

Quick items are not saved anywhere; refreshing the page clears them.

## Example output

Full:

```markdown
# Bandit Roadblock - Loot Prep

## Bandit Captain
- Longsword
- Hand crossbow
- Studded leather armor
- Crossbow bolts (usage die d10)
- 23 gp
- Signet ring with an unknown crest [plot item]
```

Compact:

```markdown
**Bandit Captain:** Longsword, Hand crossbow, Studded leather armor, Crossbow bolts (usage die d10), 23 gp, Signet ring with an unknown crest [plot item]
```
