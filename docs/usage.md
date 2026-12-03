# Using the app

See the [README](../README.md) for an overview.

## Quick items

1. Set **Number of items** (1 to 20).
2. **Magic items** has no slider; for **Mundane items**, move the slider from Poor to Rich. The text under it says what that means:
   - Magic items: any magic item, lasting or one use (potions, scrolls, candles; marked "one use"). Untick **Potions and consumables** to leave the one-use ones out. Rarity and price are not shown, since they can never be judged well for every item.
   - Mundane items: everything that is not magic or a plot item; wealth sets the value band, from 1 gp and less (poor) to 100 gp and up (rich). Categories get a share by the square root of their size, so a band full of poisons still gives varied results.
   - Magic items are picked like Robert's generator: first a kind by the weights copied from his Type table into the app (single use 29, wondrous and rods 25, clothing 16, weapons 12, armor 10, jewelry 8 in 100), then an item of that kind. How many items a kind has does not matter. Weapons, wands and staffs from the loot sheets can be intelligent (2%), with INT, WIS and CHA, a way to communicate, senses, a personality and a purpose.
   - Within a kind, and for mundane items, items are weighted by how many different names they can roll, so a template such as "[prefix] [weapon] [suffix]" comes up more often than one fixed item.
3. Optionally untick some **Include** pills to the right of the buttons. Each pill is a kind of item, such as Weapons or Clothing, from every source and magic or not (✦ feeds magic items, ⚒ mundane items); all are ticked by default. Double-click a pill to tick only that one; double-click it again to tick all. With none ticked for a kind, its card says No items match.
   - The small **Sources** pills at the far right say where items come from: Varlyn (the dnd site), Loot sheets, Open5e, FCG (Fantasy Content Generator) and Custom. Untick a source to leave its items out; hover for what it is. Double-click works the same way. An item must pass both the kind and the source pills.
4. Click the button. A card with the items appears at the top of the results; older cards move down. Items do not repeat within one card when there are enough to choose from.
5. Items with a table of their own (Deck of Many Things, Chaos Weapon, Bag of Beans) show a collapsed **dN effects table** with every entry.
6. ✕ removes one item or a whole card. **Clear** removes everything.

Quick items are not saved anywhere; refreshing the page clears them.

## Credits

The small **credits** link at the top right lists every source with its author and license, and shows the full license texts (Open Game License, ORC notice, Creative Commons attributions and the MIT License).

## Data status

The top right of the page shows where the data comes from, for example "Loot sheets: 8 sources, 673 items, loaded 2 Dec 14:29 UTC · reload". Hover over the sources to see the sheet names.

- **reload** imports the sheets again in the background and shows "reloading…" until done; reload the page to use the new data.
- Clicks while an import runs, or within 5 minutes of the last attempt, are ignored.
- When an import fails, the current data stays and the status says why.
- Data errors (broken records, which are left out) and warnings are listed under the header.
