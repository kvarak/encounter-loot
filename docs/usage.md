# Using the app

See the [README](../README.md) for an overview.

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
