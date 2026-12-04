# Using the app

1. Set **Number of items** (1 to 20).
2. Click **Magic items**, or set the slider from Poor to Rich and click **Mundane items**. A card with the items appears at the top; items do not repeat within a card when there are enough.
3. Optionally untick **Include** pills (kinds of items: ✦ feed magic items, ⚒ mundane items) or the small **Sources** pills at the far right (Varlyn, Loot sheets, Open5e, FCG, Custom). An item must pass both. Double-click a pill to tick only it; double-click again to tick all.
4. ⧉ copies an item, or a whole card, as Markdown (with its effects table, even collapsed); **Clear** removes everything.

Items with a table of their own (Deck of Many Things, Chaos Weapon) show a collapsed **dN effects table**.

## How items are picked

- **Magic items**, like Robert's generator: first a kind by its weight in `data/weights.toml` (single use 29, wondrous and rods 25, clothing 16, weapons 12, armor 10, jewelry 8, copied from his Type table), then an item of that kind. One-use items are marked "one use". Rarity and price are not shown.
- **Mundane items:** anything not magic or a plot item, in the value band of the slider (1 gp and less up to 100 gp and more). Books and letters and food and spices show up at every wealth. Bands and those kinds are set in `data/weights.toml`. Categories get a share by the square root of their size.
- Potions (and other liquids sold in flasks) sometimes come in a Varlyn flask instead: "Lesser flask (d8) of healing", costing 1.5 to 15 times the potion. A flask is not "one use" and looks like a potion or syrup, never a powder or wafer. Mundane picks only use flasks that fit the wealth band.
- **stats** (under the pills) opens a panel with how many different items the generators can make with the current pills and wealth, and the chance of each magic kind, mundane category and source.
- Within a kind, templates that can roll many names (up to 20) count for more than one fixed item. Each origin's weight in `data/weights.toml` scales its items (0 leaves it out).

## Data status

Top right: "Loot sheets: 8 sources, 673 items, loaded 3 Dec 08:00 UTC · reload" (hover for the sheet names). **reload** imports again in the background; reload the page afterwards. It is ignored while an import runs or within 5 minutes of the last one. A failed import keeps the current data and says why. Data errors and warnings are listed under the header; broken records are left out.

The **credits** link next to it lists every source, author and license.
