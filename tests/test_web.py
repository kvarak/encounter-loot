import dataclasses
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import DATA, SLING_UNKNOWN_TAG, replace

HX = {"HX-Request": "true"}
CAPTAIN = quote("bandit_captain#1", safe="")


@pytest.fixture
def client():
    return TestClient(create_app(DATA))


@pytest.fixture
def result(client):
    response = client.post("/api/encounters/bandit_roadblock/roll")
    assert response.status_code == 201
    return response.json()


def entries(client, result_id, owner_id):
    """Current entries for one owner, read from the in-memory store without changing anything."""
    result = client.app.state.results[result_id]
    return [dataclasses.asdict(e) for e in result.entries_for(owner_id)]


def owner_snapshot(client, result_id, owner_id):
    return [(e["id"], e["text"], e["pinned"]) for e in entries(client, result_id, owner_id)]


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_list_and_get_encounters(client):
    listed = client.get("/api/encounters").json()
    assert {"id": "bandit_roadblock", "name": "Bandit Roadblock"} in listed
    assert len(listed) == len(client.app.state.catalog.encounters)

    encounter = client.get("/api/encounters/bandit_roadblock").json()
    assert encounter["party_level"] == 3
    assert [g["id"] for g in encounter["creature_groups"]] == ["bandits", "bandit_captain"]


def test_roll_encounter(client, result):
    assert result["encounter_id"] == "bandit_roadblock"
    assert [o["id"] for o in result["owners"]] == [
        "bandits#1", "bandits#2", "bandits#3", "bandits#4", "bandit_captain#1", "toll_chest",
    ]
    assert result["id"] in client.app.state.results


def test_each_roll_gets_a_unique_result_id(client, result):
    other = client.post("/api/encounters/bandit_roadblock/roll").json()

    assert other["id"] != result["id"]


@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("get", "/api/encounters/nope"),
        ("post", "/api/encounters/nope/roll"),
        ("post", "/api/results/nope/reroll"),
        ("post", "/api/results/nope/reset"),
        ("get", "/api/results/nope/markdown"),
        ("get", "/api/results/nope/markdown/download"),
        ("post", "/api/results/{rid}/owners/nope%231/reroll"),
        ("post", "/api/results/{rid}/owners/nope/pin?state=on"),
        ("post", "/api/results/{rid}/groups/nope/reroll"),
        ("post", "/api/results/{rid}/entries/e9999/pin"),
        ("delete", "/api/results/{rid}/entries/e9999"),
    ],
)
def test_unknown_ids_return_404(client, result, method, url):
    response = getattr(client, method)(url.format(rid=result["id"]))

    assert response.status_code == 404
    assert "unknown" in response.json()["detail"]


def test_invalid_pin_state_and_format_are_rejected(client, result):
    assert client.post(f"/api/results/{result['id']}/owners/{CAPTAIN}/pin?state=maybe").status_code == 422
    assert client.get(f"/api/results/{result['id']}/markdown?format=html").status_code == 422


def test_pin_entry_toggles(client, result):
    entry = result["entries"][0]
    url = f"/api/results/{result['id']}/entries/{entry['id']}/pin"

    first = client.post(url)
    assert first.headers["HX-Trigger"] == "result-changed"
    assert next(e for e in first.json()["entries"] if e["id"] == entry["id"])["pinned"] is True
    second = client.post(url).json()
    assert next(e for e in second["entries"] if e["id"] == entry["id"])["pinned"] is False


def test_pin_all_and_unpin_all_for_owner(client, result):
    base = f"/api/results/{result['id']}/owners/{CAPTAIN}/pin"

    pinned = client.post(f"{base}?state=on").json()
    assert pinned["entries"] and all(e["pinned"] for e in pinned["entries"])
    unpinned = client.post(f"{base}?state=off").json()
    assert not any(e["pinned"] for e in unpinned["entries"])


def test_reroll_owner_only_changes_that_owner(client, result):
    rid = result["id"]
    others = {o["id"]: owner_snapshot(client, rid, o["id"]) for o in result["owners"] if o["id"] != "bandit_captain#1"}
    before = {e["id"] for e in entries(client, rid, "bandit_captain#1")}

    response = client.post(f"/api/results/{rid}/owners/{CAPTAIN}/reroll")

    assert response.status_code == 200
    assert not before & {e["id"] for e in response.json()["entries"]}
    assert {o: owner_snapshot(client, rid, o) for o in others} == others


def test_acceptance_pinned_plot_item_survives_reroll(client):
    # Roll until the captain carries the signet ring (seeded engines are tested in M3).
    for _ in range(200):
        result = client.post("/api/encounters/bandit_roadblock/roll").json()
        ring = next((e for e in result["entries"] if e["owner_id"] == "bandit_captain#1" and e["item_id"] == "silver_signet_ring"), None)
        if ring:
            break
    else:
        pytest.fail("captain never rolled the signet ring")
    rid = result["id"]
    others = {o["id"]: owner_snapshot(client, rid, o["id"]) for o in result["owners"] if o["id"] != "bandit_captain#1"}

    client.post(f"/api/results/{rid}/entries/{ring['id']}/pin")
    captain = client.post(f"/api/results/{rid}/owners/{CAPTAIN}/reroll").json()["entries"]

    assert ring["id"] in {e["id"] for e in captain if e["pinned"]}
    assert all(e["source"] == "equipment" for e in captain[:3])  # natural order: equipment before loot
    assert [e["item_id"] for e in captain].count("silver_signet_ring") == 1
    assert {o: owner_snapshot(client, rid, o) for o in others} == others


def test_reroll_group(client, result):
    rid = result["id"]
    captain = owner_snapshot(client, rid, "bandit_captain#1")
    bandit_ids = {e["id"] for e in result["entries"] if e["owner_id"].startswith("bandits#")}

    after = client.post(f"/api/results/{rid}/groups/bandits/reroll").json()

    assert not bandit_ids & {e["id"] for e in after["entries"] if e["owner_id"].startswith("bandits#")}
    assert owner_snapshot(client, rid, "bandit_captain#1") == captain


def test_reroll_all_unpinned_keeps_pins_and_order(client, result):
    rid = result["id"]
    pinned = result["entries"][0]
    client.post(f"/api/results/{rid}/entries/{pinned['id']}/pin")

    after = client.post(f"/api/results/{rid}/reroll").json()

    assert pinned["id"] in {e["id"] for e in after["entries"] if e["pinned"]}
    assert [o["id"] for o in after["owners"]] == [o["id"] for o in result["owners"]]


def test_fully_pinned_owner_remains_unchanged(client, result):
    rid = result["id"]
    client.post(f"/api/results/{rid}/owners/{CAPTAIN}/pin?state=on")
    finished = owner_snapshot(client, rid, "bandit_captain#1")

    client.post(f"/api/results/{rid}/owners/{CAPTAIN}/reroll")
    client.post(f"/api/results/{rid}/groups/bandit_captain/reroll")
    client.post(f"/api/results/{rid}/reroll")

    assert owner_snapshot(client, rid, "bandit_captain#1") == finished


def test_reset_draft_clears_pins_and_keeps_result_id(client, result):
    rid = result["id"]
    client.post(f"/api/results/{rid}/owners/{CAPTAIN}/pin?state=on")

    after = client.post(f"/api/results/{rid}/reset").json()

    assert after["id"] == rid
    assert not any(e["pinned"] for e in after["entries"])


def test_delete_entry_including_pinned(client, result):
    rid = result["id"]
    entry = result["entries"][0]
    client.post(f"/api/results/{rid}/entries/{entry['id']}/pin")

    response = client.delete(f"/api/results/{rid}/entries/{entry['id']}")

    assert response.status_code == 200
    assert entry["id"] not in {e["id"] for e in response.json()["entries"]}
    assert client.delete(f"/api/results/{rid}/entries/{entry['id']}").status_code == 404


def test_full_and_compact_markdown(client, result):
    rid = result["id"]
    full = client.get(f"/api/results/{rid}/markdown")
    compact = client.get(f"/api/results/{rid}/markdown?format=compact")

    assert full.headers["content-type"].startswith("text/markdown")
    assert full.text.startswith("# Bandit Roadblock - Loot Prep\n\n## Bandit 1\n- ")
    assert compact.text.startswith("**Bandit 1:** ")
    assert "\n\n**Bandit Captain:** " in compact.text
    assert client.get(f"/api/results/{rid}/markdown?format=full").text == full.text


def test_markdown_download_headers(client, result):
    rid = result["id"]
    full = client.get(f"/api/results/{rid}/markdown/download")
    compact = client.get(f"/api/results/{rid}/markdown/download?format=compact")

    assert full.headers["content-disposition"] == 'attachment; filename="bandit_roadblock-loot.md"'
    assert compact.headers["content-disposition"] == 'attachment; filename="bandit_roadblock-loot-compact.md"'
    assert full.headers["content-type"].startswith("text/markdown")
    assert full.text == client.get(f"/api/results/{rid}/markdown").text
    assert compact.text == client.get(f"/api/results/{rid}/markdown?format=compact").text


def test_markdown_excludes_warnings(data_dir):
    replace(data_dir / "encounters/bandit_roadblock.toml", 'creature_id = "bandit_captain"', 'creature_id = "wolf"')
    client = TestClient(create_app(data_dir))
    rid = client.post("/api/encounters/bandit_roadblock/roll").json()["id"]

    page = client.post(f"/api/results/{rid}/owners/{CAPTAIN}/reroll", headers=HX).text
    markdown = client.get(f"/api/results/{rid}/markdown").text

    assert "not in usable_by" in page
    assert "usable_by" not in markdown and "warning" not in markdown.lower()


# --- HTML and HTMX fragments ---


def test_index_lists_encounters_and_draft_warning(client):
    page = client.get("/encounters").text

    assert '<option value="bandit_roadblock"' in page
    assert "Unsaved working draft" in page
    assert "/static/htmx.min.js" in page
    assert "Roll loot" not in page


def test_selecting_encounter_shows_metadata_and_roll_button(client):
    page = client.get("/encounters?encounter=bandit_roadblock").text

    assert "Bandits have blocked the road" in page
    assert "4 x Bandit" in page
    assert 'hx-post="/api/encounters/bandit_roadblock/roll"' in page
    assert client.get("/encounters?encounter=nope").status_code == 404


def test_htmx_roll_returns_result_fragment(client):
    response = client.post("/api/encounters/bandit_roadblock/roll", headers=HX)
    html = response.text

    assert response.headers["content-type"].startswith("text/html")
    assert "<html" not in html
    assert html.count('class="owner ') == 6
    assert 'id="owner-bandit_captain-1"' in html
    assert f"/owners/{CAPTAIN}/reroll" in html
    assert "hx-confirm" not in html  # no "are you sure?" prompts
    assert "Reroll group" in html


def test_htmx_owner_actions_return_only_that_owner(client, result):
    rid = result["id"]

    for response in (
        client.post(f"/api/results/{rid}/owners/{CAPTAIN}/reroll", headers=HX),
        client.post(f"/api/results/{rid}/owners/{CAPTAIN}/pin?state=on", headers=HX),
    ):
        assert response.text.count('class="owner ') == 1
        assert 'id="owner-bandit_captain-1"' in response.text
        assert response.headers["HX-Trigger"] == "result-changed"

    entry = entries(client, rid, "bandit_captain#1")[0]
    pinned = client.post(f"/api/results/{rid}/entries/{entry['id']}/pin", headers=HX)
    assert pinned.text.count('class="owner ') == 1


def test_htmx_pinned_entries_are_marked(client, result):
    rid = result["id"]

    html = client.post(f"/api/results/{rid}/owners/{CAPTAIN}/pin?state=on", headers=HX).text

    assert 'class="entry pinned"' in html
    assert "all pinned" in html
    assert 'aria-pressed="true"' in html and 'aria-pressed="false"' not in html
    assert ">★</button>" in html


def test_htmx_markdown_is_escaped_html(client, result):
    response = client.get(f"/api/results/{result['id']}/markdown", headers=HX)

    assert response.headers["content-type"].startswith("text/html")
    assert response.text.startswith("# Bandit Roadblock - Loot Prep")


def test_static_files_are_served(client):
    assert client.get("/static/htmx.min.js").status_code == 200
    assert "navigator.clipboard.writeText" in client.get("/static/app.js").text


# --- validation and DATA_DIR ---


def test_errors_and_warnings_are_shown_separately_and_block_rolling(data_dir):
    replace(data_dir / "items/weapons_armor.csv", *SLING_UNKNOWN_TAG)
    (data_dir / "loot_tables/broken.toml").write_text("[table\n")
    client = TestClient(create_app(data_dir))

    page = client.get("/encounters?encounter=bandit_roadblock").text

    errors = page.split("Data errors")[1].split("</section>")[0]
    warnings = page.split("Data warnings")[1].split("</details>")[0]
    assert "malformed TOML" in errors and "giant" not in errors
    assert "giant" in warnings and "malformed" not in warnings
    assert "rolling encounter loot is disabled" in page
    assert "malformed TOML" in client.get("/").text  # also shown on the main page
    assert "disabled" in page.split("Roll loot")[0].rsplit("<button", 1)[1]
    assert client.post("/api/encounters/bandit_roadblock/roll").status_code == 409


def test_warnings_only_do_not_block_rolling(data_dir):
    replace(data_dir / "items/weapons_armor.csv", *SLING_UNKNOWN_TAG)
    client = TestClient(create_app(data_dir))

    assert "Data errors" not in client.get("/encounters").text
    assert client.post("/api/encounters/bandit_roadblock/roll").status_code == 201


def test_data_dir_env_is_respected(data_dir, monkeypatch):
    replace(data_dir / "encounters/bandit_roadblock.toml", 'name = "Bandit Roadblock"', 'name = "From DATA_DIR"')
    monkeypatch.setenv("DATA_DIR", str(data_dir))

    client = TestClient(create_app())

    assert {"id": "bandit_roadblock", "name": "From DATA_DIR"} in client.get("/api/encounters").json()


# --- M6 polish ---


def test_only_the_20_most_recent_results_are_kept(client):
    ids = [client.post("/api/encounters/bandit_roadblock/roll").json()["id"] for _ in range(22)]

    assert list(client.app.state.results) == ids[2:]
    assert client.get(f"/api/results/{ids[0]}/markdown").status_code == 404
    assert client.get(f"/api/results/{ids[2]}/markdown").status_code == 200


def test_reset_counts_as_recent_use(client):
    ids = [client.post("/api/encounters/bandit_roadblock/roll").json()["id"] for _ in range(20)]

    client.post(f"/api/results/{ids[0]}/reset")
    client.post("/api/encounters/bandit_roadblock/roll")

    assert ids[0] in client.app.state.results
    assert ids[1] not in client.app.state.results


@pytest.mark.parametrize("url", ["/", "/encounters", "/health", "/api/encounters", "/api/encounters/nope", "/static/app.js"])
def test_security_headers(client, url):
    headers = client.get(url).headers

    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "same-origin"


def test_invalid_query_parameters_return_422(client, result):
    rid = result["id"]

    for url in (
        f"/api/results/{rid}/markdown?format=pdf",
        f"/api/results/{rid}/markdown/download?format=pdf",
        f"/api/results/{rid}/owners/{CAPTAIN}/pin",
        f"/api/results/{rid}/owners/{CAPTAIN}/pin?state=yes",
    ):
        method = client.post if "/pin" in url else client.get
        assert method(url).status_code == 422, url


def test_unexpected_errors_hide_internal_details(monkeypatch):
    app = create_app(DATA)
    monkeypatch.setattr(app.state.results, "get", lambda *_: (_ for _ in ()).throw(RuntimeError("secret internals")))
    client = TestClient(app, raise_server_exceptions=False)

    response = client.get("/api/results/x/markdown")

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert "secret" not in response.text and "Traceback" not in response.text


def test_buttons_have_accessible_names_and_pinned_state(client, result):
    rid = result["id"]
    html = client.post(f"/api/results/{rid}/owners/{CAPTAIN}/pin?state=on", headers=HX).text

    assert 'aria-label="Unpin Longsword"' in html
    assert 'aria-label="Reroll unpinned for Bandit Captain"' in html
    # Pinned state is shown by shape (filled star), border class and aria-pressed, not colour alone.
    assert 'title="Unpin"' in html and ">★</button>" in html


def test_markdown_notes_parameter(client, result):
    rid = result["id"]

    plain = client.get(f"/api/results/{rid}/markdown").text
    noted = client.get(f"/api/results/{rid}/markdown?notes=true").text
    downloaded = client.get(f"/api/results/{rid}/markdown/download?format=compact&notes=true").text

    assert ": *" not in plain
    assert "Longsword: *1d8 slashing*" in noted
    assert "Longsword: *1d8 slashing*" in downloaded and downloaded.startswith("**")
    assert client.get(f"/api/results/{rid}/markdown?notes=maybe").status_code == 422


def test_result_has_show_notes_and_no_download_button(client):
    html = client.post("/api/encounters/bandit_roadblock/roll", headers=HX).text

    assert 'name="notes"' in html and "Show notes" in html
    assert "download" not in html.lower()


def test_quick_items_json(client):
    response = client.post("/api/quick-items", data={"kind": "magic", "wealth": 0, "count": 3})

    assert response.status_code == 200
    body = response.json()
    assert body["kind"] == "magic" and "wealth" not in body and len(body["items"]) == 3
    assert set(body["items"][0]) == {"text", "value_gp", "notes", "category", "effects"}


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
    assert '<a href="/" aria-current="page">Quick items</a>' in page


def test_quick_items_sources(client):
    only_magic = client.post("/api/quick-items", data={"kind": "magic", "source": ["", "magic_items"]}).json()["items"]
    none_ticked = client.post("/api/quick-items", data={"kind": "magic", "source": [""]}).json()["items"]

    assert len(only_magic) == 5
    assert none_ticked == []
    assert 'name="source" value="magic_items" checked' in client.get("/").text


def test_goatcounter_is_off_by_default_and_on_with_an_https_endpoint(monkeypatch):
    assert "goatcounter" not in TestClient(create_app(DATA)).get("/").text

    monkeypatch.setenv("GOATCOUNTER_URL", "https://stats.example.com/count")
    page = TestClient(create_app(DATA)).get("/").text

    assert 'data-goatcounter="https://stats.example.com/count"' in page
    assert 'src="https://stats.example.com/count.js"' in page


def test_goatcounter_ignores_an_endpoint_that_is_not_https(monkeypatch):
    monkeypatch.setenv("GOATCOUNTER_URL", "http://stats.example.com/count")

    assert "data-goatcounter" not in TestClient(create_app(DATA)).get("/").text


def test_quick_magic_items_have_no_price_but_mundane_items_do(client):
    magic = client.post("/api/quick-items", data={"kind": "magic", "count": 2}, headers=HX).text
    mundane = client.post("/api/quick-items", data={"kind": "mundane", "count": 2}, headers=HX).text

    assert 'class="value"' not in magic
    assert 'class="value"' in mundane
