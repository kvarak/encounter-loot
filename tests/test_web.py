import os
import re

import pytest
from fastapi.testclient import TestClient

from app import main
from app.loaders import load_catalog
from app.main import create_app
from tests.conftest import DATA, replace

HX = {"HX-Request": "true"}


@pytest.fixture
def client():
    return TestClient(create_app(DATA, runtime_import=False))


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_static_files_are_served(client):
    assert client.get("/static/htmx.min.js").status_code == 200
    assert "wealthLabel" in client.get("/static/app.js").text
    assert '/static/app.js?v=' in client.get("/").text  # versioned, so browsers fetch a changed file


def test_errors_and_warnings_are_shown_separately(data_dir):
    replace(data_dir / "items/consumables.csv", ",50,0.5,false,false", ",fifty,0.5,false,false")
    path = data_dir / "items/treasure.csv"
    lines = path.read_text().splitlines()
    path.write_text("\n".join([lines[0] + ",colour"] + [line + ",gold" for line in lines[1:]]) + "\n")

    page = TestClient(create_app(data_dir, runtime_import=False)).get("/").text

    errors = page.split("Data errors")[1].split("</section>")[0]
    warnings = page.split("Data warnings")[1].split("</details>")[0]
    assert "value_gp&#39; must be a number" in errors and "colour" not in errors
    assert "colour" in warnings and "value_gp" not in warnings


def test_errors_while_the_sheets_import_are_explained_not_shown_as_broken(data_dir):
    replace(data_dir / "items/consumables.csv", ",50,0.5,false,false", ",fifty,0.5,false,false")
    app = create_app(data_dir, runtime_import=False)
    app.state.data_status.running = True

    page = TestClient(app).get("/").text

    assert "Data errors" not in page
    assert "being imported" in page and "need imported items" in page


def test_data_dir_env_is_respected(data_dir, monkeypatch):
    replace(data_dir / "items/weapons_armor.csv", "dagger,Dagger,", "dagger,From DATA_DIR,")
    monkeypatch.setenv("DATA_DIR", str(data_dir))

    app = create_app(runtime_import=False)

    assert app.state.catalog.items["dagger"].name == "From DATA_DIR"


@pytest.mark.parametrize("url", ["/", "/health", "/api/data-status", "/static/app.js"])
def test_security_headers(client, url):
    headers = client.get(url).headers

    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "same-origin"


def test_unexpected_errors_hide_internal_details(monkeypatch):
    monkeypatch.setattr(main, "generate", lambda *_: (_ for _ in ()).throw(RuntimeError("secret internals")))
    client = TestClient(create_app(DATA, runtime_import=False), raise_server_exceptions=False)

    response = client.post("/api/quick-items", data={"kind": "magic"})

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert "secret" not in response.text and "Traceback" not in response.text


def test_quick_items_json(client):
    response = client.post("/api/quick-items", data={"kind": "magic", "wealth": 0, "count": 3})

    assert response.status_code == 200
    body = response.json()
    assert body["kind"] == "magic" and "wealth" not in body and len(body["items"]) == 3
    assert set(body["items"][0]) == {"text", "value_gp", "notes", "category", "effects", "unpriced", "spells", "flask"}


def test_quick_items_htmx_fragment(client):
    response = client.post("/api/quick-items", data={"kind": "mundane", "wealth": 4, "count": 2}, headers=HX)

    assert "Mundane items (rich)" in response.text
    assert response.text.count('class="entry quick-item"') == 2


@pytest.mark.parametrize("data", [{"kind": "cursed"}, {"kind": "magic", "wealth": 5}, {"kind": "magic", "count": 21}, {"kind": "magic", "count": 0}])
def test_quick_items_rejects_bad_input(client, data):
    assert client.post("/api/quick-items", data=data).status_code == 422


def test_quick_page(client):
    page = client.get("/").text

    assert 'aria-label="Mundane items wealth"' in page and 'aria-label="Magic items wealth"' not in page


def test_quick_items_sources(client):
    only_magic = client.post("/api/quick-items", data={"kind": "magic", "source": ["", "magic_items"]}).json()["items"]
    none_ticked = client.post("/api/quick-items", data={"kind": "magic", "source": [""]}).json()["items"]

    assert len(only_magic) == 5
    assert none_ticked == []
    assert 'name="source" value="magic_items" checked' in client.get("/").text


def test_goatcounter_is_off_by_default_and_on_with_an_https_endpoint(monkeypatch):
    assert "goatcounter" not in TestClient(create_app(DATA, runtime_import=False)).get("/").text

    monkeypatch.setenv("GOATCOUNTER_URL", "https://stats.example.com/count")
    page = TestClient(create_app(DATA, runtime_import=False)).get("/").text

    assert 'data-goatcounter="https://stats.example.com/count"' in page
    assert 'src="https://stats.example.com/count.js"' in page


def test_goatcounter_ignores_an_endpoint_that_is_not_https(monkeypatch):
    monkeypatch.setenv("GOATCOUNTER_URL", "http://stats.example.com/count")

    assert "data-goatcounter" not in TestClient(create_app(DATA, runtime_import=False)).get("/").text


def test_quick_magic_items_have_no_price_but_mundane_items_do(client):
    magic = client.post("/api/quick-items", data={"kind": "magic", "count": 2}, headers=HX).text
    mundane = client.post("/api/quick-items", data={"kind": "mundane", "count": 2}, headers=HX).text

    assert 'class="value"' not in magic
    assert 'class="value"' in mundane


def test_quick_items_origins(client):
    custom = client.post("/api/quick-items", data={"kind": "magic", "origin": ["", "custom"]}).json()["items"]
    none_ticked = client.post("/api/quick-items", data={"kind": "magic", "origin": [""]}).json()["items"]
    page = client.get("/").text

    assert custom and none_ticked == []
    assert 'id="quick-origins"' in page and 'name="origin" value="custom"' in page


def test_credits_page_lists_the_sources_and_license_texts(data_dir):
    (data_dir / "OPEN5E.md").write_text("OPEN GAME LICENSE Version 1.0a")
    client = TestClient(create_app(data_dir, runtime_import=False))

    page = client.get("/credits").text

    assert 'href="/credits"' in client.get("/").text
    assert "Fantasy Content Generator" in page and "OPEN GAME LICENSE Version 1.0a" in page
    assert "docs.google.com/spreadsheets/d/" in page


def test_the_version_is_shown_at_the_top(monkeypatch):
    monkeypatch.setenv("APP_VERSION", "0.1-31-gdae7095")

    page = TestClient(create_app(DATA, runtime_import=False)).get("/").text

    assert 'class="app-version"' in page and "0.1-31-gdae7095" in page


def test_creator_api_lists_tables_and_rolls_templates(data_dir):
    (data_dir / "word_tables").mkdir()
    (data_dir / "word_tables/metal.csv").write_text("text,weight\niron,3\nsilver,1\n")
    (data_dir / "word_tables/trim.csv").write_text("text,weight\n[metal] trim,1\n")
    client = TestClient(create_app(data_dir, runtime_import=False))

    listed = client.get("/api/word-tables", params={"q": "met"}).json()
    metal = client.get("/api/word-tables/metal").json()
    rolled = client.get("/api/try", params={"template": "[trim] [category=weapon]", "n": 3}).json()

    assert listed == [{"id": "metal", "file": "word_tables/metal.csv", "words": 2, "examples": ["iron", "silver"]}]
    assert [w["chance"] for w in metal["words"]] == ["75.0%", "25.0%"] and metal["used_by_tables"] == ["trim"]
    assert len(rolled["rolls"]) == 3 and all(" trim " in r["name"] for r in rolled["rolls"])
    assert client.get("/api/try", params={"template": "[nope]"}).json() == {"detail": "unknown word table 'nope'"}
    assert client.get("/api/word-tables/nope").status_code == 404


def test_changed_weights_apply_without_a_restart(data_dir):
    client = TestClient(create_app(data_dir, runtime_import=False))
    path = data_dir / "weights.toml"
    path.write_text(path.read_text().replace("poor = [0, 1]", "poor = [0, 2]"))
    os.utime(path, (path.stat().st_atime, path.stat().st_mtime + 5))

    assert "0 to 2 gp" in client.get("/").text


def test_unpriced_items_show_that_their_value_varies(data_dir):
    (data_dir / "items/books_and_letters").mkdir()
    (data_dir / "items/books_and_letters/letters.csv").write_text(
        "id,name,category,subtype,rarity,value_gp,requires_attunement,equippable,usable_by,tags\n"
        "love_letter,Love letter,gear,text,standard,0,false,false,any,unpriced\n")
    client = TestClient(create_app(data_dir, runtime_import=False))

    page = client.post("/api/quick-items", data={"kind": "mundane", "count": 20, "source": "books_and_letters"},
                       headers=HX).text

    assert "Love letter" in page and "value varies" in page and "worthless" not in page


def test_stats_count_possibilities_and_chances_for_the_pills(data_dir):
    (data_dir / "word_tables").mkdir()
    (data_dir / "word_tables/metal.csv").write_text("text,weight\niron,1\nsilver,1\ngold,1\n")
    (data_dir / "items/wondrous").mkdir()
    (data_dir / "items/wondrous/rings.csv").write_text(
        "id,name,category,subtype,rarity,value_gp,requires_attunement,equippable,usable_by,tags\n"
        "metal_ring,[metal] ring of {fire;ice},magic_item,ring,rare,0,false,false,any,\n")
    client = TestClient(create_app(data_dir, runtime_import=False))

    everything = client.get("/api/stats").json()
    rings = client.get("/api/stats", params={"source": "wondrous"}).json()
    fragment = client.get("/api/stats", params={"source": "wondrous"}, headers=HX).text

    assert rings["possibilities"]["magic"] == 6 and everything["possibilities"]["magic"] > 6
    assert rings["magic_kinds"] == [["Wondrous", 100.0]] and rings["magic_origins"] == [["Custom", 100.0]]
    assert round(sum(p for _, p in everything["mundane_categories"])) == 100
    assert "6 magic" in fragment and "Wondrous" in fragment


def test_spells_link_to_the_dnd_site_when_rolled_or_clearly_named(data_dir):
    from app.spell_links import link_spells

    (data_dir / "word_tables").mkdir()
    (data_dir / "word_tables/spells_level_1.csv").write_text("text,weight\nLight,1\nFeather Fall,1\nFrostbite,1\n")
    catalog = load_catalog(data_dir)

    def links(text, rolled=()):
        return re.findall(r'#(\w+)"[^>]*>([^<]+)<', str(link_spells(text, catalog, rolled)))

    assert links("It sheds bright Light. Feather Fall. The light spell. Cast Frostbite. <b>") == [
        ("FeatherFall", "Feather Fall"), ("Light", "light"), ("Frostbite", "Frostbite")]
    assert links("Scroll with the Planar Binding spell.", ["Planar Binding"]) == [("PlanarBinding", "Planar Binding")]
    assert "&lt;b&gt;" in str(link_spells("<b>", catalog))


def test_items_carry_their_markdown_for_copying(data_dir):
    import html

    (data_dir / "word_tables").mkdir()
    (data_dir / "word_tables/spells_level_1.csv").write_text("text,weight\nFeather Fall,1\n")
    (data_dir / "items/scrolls").mkdir()
    (data_dir / "items/scrolls/scrolls.csv").write_text(
        "id,name,category,subtype,rarity,value_gp,requires_attunement,equippable,usable_by,tags,notes\n"
        "test_scroll,Scroll of [spells_level_1],magic_consumable,scroll,rare,0,false,false,any,,Burns | fast.\n")
    client = TestClient(create_app(data_dir, runtime_import=False))

    page = client.post("/api/quick-items", data={"kind": "magic", "count": 1, "source": "scrolls"}, headers=HX).text
    markdown = [html.unescape(m) for m in re.findall(r'data-markdown="([^"]*)"', page)]

    assert markdown == ["### Magic items", "**Scroll of Feather Fall** (one use)  \nBurns | fast."]
    assert 'class="spell"' not in page.split('class="name">')[1].split("</span>")[0]  # names are never linked
