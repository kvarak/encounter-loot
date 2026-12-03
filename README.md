# Encounter Loot Prep

Live at **https://loot.kvarak.net**.

Random loot for D&D 5e with the Varlyn rules: pick a number and roll magic items, or mundane items from poor to rich. Nothing is saved; refreshing the page clears the results.

## Credits

**Data made by people, not AI.** Every item, list and description was written by people; the app only rolls dice on them. The app's code and the parser were written with LLM assistance. Thank you to everyone who shares their work openly:

- **Loot sheets:** the loot generator Google Sheets by [Robertrigo](https://github.com/Robertrigo).
- **Varlyn:** equipment, rules and gods from [dnd.rigo.nu](https://dnd.rigo.nu).
- **Open5e:** magic items and gear from [Open5e](https://open5e.com) and the [Black Flag Reference Document](https://bfrd.net): the SRD 5.1 and 5.2 (Wizards of the Coast), Level Up Advanced 5e (EN Publishing), Vault of Magic and Tome of Heroes (Kobold Press), the Black Flag Reference Document (Kobold Press) and the Tal'Dorei Campaign Setting (Green Ronin). Open Game License 1.0a, CC BY 4.0 and ORC; see [data/OPEN5E.md](data/OPEN5E.md).
- **FCG:** loot, magic weapons and names from [Fantasy Content Generator](https://github.com/thomascgray/fantasy-content-generator) by Tom Gray, MIT License; see [data/FCG.md](data/FCG.md).

## Quick start

Requires `docker` and `make`.

```sh
make serve    # http://localhost:8040, with auto-reload and run-time import
make test     # unit, API and browser tests
make help     # all targets
```

## Data

- **Imported while the app runs** (not committed): Varlyn equipment and rules pages from the dnd site (`dnd_` files) and Robert's loot generator sheets (`import_` files, `word_tables/imported/`). The last good import is cached, and the **reload** link at the top right imports again.
- **Committed:** Open5e magic items and gear (`created_open5e`), Fantasy Content Generator loot and weapons (`created_fcg`) and the Varlyn gods (`word_tables/deity*.csv`).

## Documentation

- [docs/usage.md](docs/usage.md): using the app and how items are picked
- [docs/data.md](docs/data.md): data files, sources and name templates
- [docs/api.md](docs/api.md): routes
- [docs/development.md](docs/development.md): make targets and tests
- [docs/deployment.md](docs/deployment.md): https://loot.kvarak.net and the run-time import

## License

Code, docs and the app's own data are public domain ([CC0 1.0](LICENSE)). Third-party content keeps its license: Open5e and Black Flag ([data/OPEN5E.md](data/OPEN5E.md)), Fantasy Content Generator ([data/FCG.md](data/FCG.md)) and htmx (Zero-Clause BSD).
