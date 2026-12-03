from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import runtime_import
from app.loaders import load_catalog
from app.main import create_app
from app.runtime_import import DataStatus, ImportFailed, RuntimeImporter, import_fresh, load_starting_data
from tests.conftest import DATA

EXTRA_ITEM = ("id,name,category,subtype,rarity,value_gp,requires_attunement,equippable,usable_by,tags\n"
              "fresh_find,Fresh find,curiosity,oddity,standard,1,false,false,any,\n")


def fake_imports(monkeypatch, loot_csv=EXTRA_ITEM):
    """Stand-ins for the network imports: equipment does nothing, loot writes one item file."""
    monkeypatch.setattr(runtime_import.equipment, "run", lambda data, rules_dir=None, log=None: None)

    def loot_run(data, cache=None, log=None):
        (data / "items/trinkets_and_junk").mkdir(parents=True, exist_ok=True)
        (data / "items/trinkets_and_junk/import_found.csv").write_text(loot_csv)
    monkeypatch.setattr(runtime_import.loot, "run", loot_run)


def write_item(path, id_and_name):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(EXTRA_ITEM.splitlines()[0] + f"\n{id_and_name},curiosity,oddity,standard,1,false,false,any,\n")


def test_import_fresh_works_on_a_copy_and_leaves_the_base_alone(monkeypatch):
    fake_imports(monkeypatch)

    catalog = import_fresh(DATA)

    assert "fresh_find" in catalog.items
    assert "fresh_find" not in load_catalog(DATA).items


def test_import_fresh_rejects_data_with_errors(monkeypatch, tmp_path):
    fake_imports(monkeypatch, loot_csv="id,name\nbroken,Broken\n")

    with pytest.raises(ImportFailed, match="data errors"):
        import_fresh(DATA, tmp_path / "cache")
    assert not (tmp_path / "cache/current").exists()


def test_a_good_import_is_cached_and_used_at_the_next_start(monkeypatch, data_dir, tmp_path):
    fake_imports(monkeypatch)
    cache = tmp_path / "cache"
    import_fresh(data_dir, cache)
    write_item(data_dir / "items/trinkets_and_junk/created_new.csv", "handmade,Handmade thing")

    catalog, status = load_starting_data(data_dir, cache)

    assert status.source == "cache"
    assert {"fresh_find", "handmade", "dagger"} <= catalog.items.keys()  # cached import plus the current data folder


def test_imported_files_in_the_data_folder_are_replaced_by_the_cached_ones(monkeypatch, data_dir, tmp_path):
    fake_imports(monkeypatch)
    cache = tmp_path / "cache"
    import_fresh(data_dir, cache)
    write_item(data_dir / "items/trinkets_and_junk/import_stale.csv", "stale_find,Stale find")

    catalog, _ = load_starting_data(data_dir, cache)

    assert "fresh_find" in catalog.items and "stale_find" not in catalog.items


def test_a_broken_cache_falls_back_to_the_data_folder(monkeypatch, data_dir, tmp_path):
    fake_imports(monkeypatch)
    cache = tmp_path / "cache"
    import_fresh(data_dir, cache)
    (cache / "current/items/trinkets_and_junk/import_found.csv").write_text("id,name\nbroken,Broken\n")

    catalog, status = load_starting_data(data_dir, cache)

    assert status.source == "repository" and catalog.errors == []
    assert "fresh_find" not in catalog.items


def test_without_a_cache_the_data_folder_is_used(tmp_path):
    catalog, status = load_starting_data(DATA, tmp_path / "empty")

    assert status.source == "repository" and "dagger" in catalog.items


def test_a_cached_import_is_only_refreshed_when_it_gets_old():
    now = datetime.now(timezone.utc)
    importer = RuntimeImporter(DATA, print, DataStatus("cache", now - timedelta(hours=20), 10), every_hours=24)

    assert importer.first_wait(now) == 4 * 3600
    importer.status.loaded_at = now - timedelta(hours=30)
    assert importer.first_wait(now) == runtime_import.FIRST_DELAY_SECONDS
    importer.status.source = "repository"
    assert importer.first_wait(now) == runtime_import.FIRST_DELAY_SECONDS


def test_a_good_import_is_swapped_into_the_running_app(monkeypatch):
    fake_imports(monkeypatch)
    app = create_app(DATA, runtime_import=False)
    client = TestClient(app)
    importer = RuntimeImporter(DATA, lambda c: setattr(app.state, "catalog", c), app.state.data_status)

    assert importer.refresh()

    assert "fresh_find" in app.state.catalog.items
    status = client.get("/api/data-status").json()
    assert status["source"] == "live import" and status["last_error"] == ""
    assert "(live import)" in client.get("/").text


def test_a_failed_import_keeps_the_current_data_and_shows_why():
    status = DataStatus("repository", datetime.now(timezone.utc), 10)
    used = []
    importer = RuntimeImporter(DATA, used.append, status)

    def failing(base, cache):
        raise OSError("network unreachable")

    assert not importer.refresh(failing)
    assert used == [] and status.source == "repository"
    assert status.last_error == "OSError: network unreachable"


def test_reload_imports_in_the_background_and_is_ignored_while_busy_or_just_after(monkeypatch):
    import threading

    started, release = threading.Event(), threading.Event()

    def slow_import(base, cache=None):
        started.set()
        release.wait(5)
        raise OSError("sheet unreachable")

    monkeypatch.setattr(runtime_import, "import_fresh", slow_import)
    importer_refresh = RuntimeImporter.refresh
    monkeypatch.setattr(RuntimeImporter, "refresh", lambda self: importer_refresh(self, runtime_import.import_fresh))
    client = TestClient(create_app(DATA, runtime_import=False))
    hx = {"HX-Request": "true"}

    fragment = client.post("/api/data/reload", headers=hx).text
    assert started.wait(5)
    assert "reloading" in fragment and 'hx-trigger="every 5s"' in fragment
    assert not client.app.state.importer.reload_soon()  # busy

    release.set()
    for _ in range(50):
        if not client.app.state.data_status.running:
            break
        threading.Event().wait(0.1)
    status = client.get("/api/data-status").json()
    assert status["running"] is False and status["last_error"] == "OSError: sheet unreachable"
    assert not client.app.state.importer.reload_soon()  # just tried: cooldown
    page = client.get("/").text
    assert 'hx-post="/api/data/reload"' in page and "last import failed" in page


def test_the_status_counts_the_source_sheets():
    page = TestClient(create_app(DATA, runtime_import=False)).get("/").text

    assert "Loot sheets: 8 sources," in page
    assert "In the pockets of..., Loot - nonmagical, Magic Items, Quirk, Things of Wonder, Equipment, Wild, Spells" in page


def test_a_cache_from_an_older_importer_is_ignored(monkeypatch, data_dir, tmp_path):
    fake_imports(monkeypatch)
    cache = tmp_path / "cache"
    import_fresh(data_dir, cache)
    (cache / "current/version").write_text("old")

    catalog, status = load_starting_data(data_dir, cache)

    assert status.source == "repository" and "fresh_find" not in catalog.items
