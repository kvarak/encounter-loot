# Encounter Loot Prep

A small local-first web app that helps a GM prepare loot for a specific D&D 5e encounter and copy it as clean Markdown.

See `../loot.md` for the spec and `../loot-plan.md` for the implementation plan.

## Mental model

- The app generates a **draft loot sheet**.
- Pins keep entries when you reroll.
- Copying Markdown is the final handoff.
- The app does not track what happens after you copy it.

## Prerequisites

Only `docker` and `make`. Everything builds, runs and tests inside Docker.

## Usage

```sh
make serve   # http://localhost:8040 with auto-reload (override with PORT=...)
make test    # run all tests
make help    # list all targets
```

Source is bind-mounted into the container, so code and data edits apply without a rebuild. Run `make build` after changing `requirements.txt`.

Data is read from `data/` by default. Set `DATA_DIR` to use another folder.
