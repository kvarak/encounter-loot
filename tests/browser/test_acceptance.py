"""Browser acceptance tests for the full GM workflow (Playwright, Chromium)."""

import re

import pytest
from playwright.sync_api import Page, expect

CAPTAIN = "#owner-bandit_captain-1"


@pytest.fixture
def rolled(page: Page, base_url):
    errors = []
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.console_errors = errors
    page.goto(f"{base_url}/encounters")
    page.select_option("#encounter", "bandit_roadblock")
    page.wait_for_url(re.compile(r"encounter=bandit_roadblock"))
    page.get_by_role("button", name="Roll loot").click()
    expect(page.locator("#md-text")).to_contain_text("# Bandit Roadblock - Loot Prep")
    yield page
    assert errors == []
    expect(page.locator("#error-banner")).to_be_hidden()


def entry_ids(page: Page, owner: str) -> list[str]:
    return page.locator(f"{owner} li.entry .delete").evaluate_all(
        "bs => bs.map(b => b.getAttribute('hx-delete').split('/').pop())"
    )


def expect_preview_current(page: Page, base_url: str, fmt: str = "full") -> str:
    """Wait until the preview shows the server's current Markdown, then return it."""
    rid = page.locator(".markdown").get_attribute("data-result-id")
    server = page.request.get(f"{base_url}/api/results/{rid}/markdown?format={fmt}").text()
    page.wait_for_function("text => document.querySelector('#md-text').textContent === text", arg=server)
    return server


def pin_first(page: Page, owner: str) -> str:
    entry = page.locator(f"{owner} li.entry").first
    text = entry.locator(".text").inner_text()
    entry.locator("button.pin").click()
    expect(page.locator(f"{owner} li.entry.pinned")).to_have_count(1)
    return text


def test_full_workflow(rolled: Page, base_url, tmp_path):
    page = rolled
    page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=base_url)

    # Four bandits, one captain and the strongbox, with no data issues shown.
    expect(page.locator("section.owner h3")).to_have_text(
        ["Bandit 1", "Bandit 2", "Bandit 3", "Bandit 4", re.compile("^Bandit Captain"), "Locked strongbox beside the road"]
    )
    expect(page.locator(".issues")).to_have_count(0)

    # Pin an entry on the captain and reroll only the captain.
    others = {o: entry_ids(page, o) for o in ("#owner-bandits-1", "#owner-bandits-4", "#owner-toll_chest")}
    pinned_text = pin_first(page, CAPTAIN)
    pinned_id = page.locator(f"{CAPTAIN} li.entry.pinned .delete").get_attribute("hx-delete")
    expect(page.locator(f"{CAPTAIN} button.pin[aria-pressed=true]")).to_have_text("★")
    page.get_by_role("button", name="Reroll unpinned for Bandit Captain").click()
    expect(page.locator(f"{CAPTAIN} li.entry").first).to_have_class(re.compile("pinned"))
    assert page.locator(f"{CAPTAIN} li.entry.pinned .delete").get_attribute("hx-delete") == pinned_id
    assert page.locator(f"{CAPTAIN} li.entry.pinned .text").inner_text() == pinned_text
    assert {o: entry_ids(page, o) for o in others} == others

    # Copy full Markdown.
    full = expect_preview_current(page, base_url)
    assert f"## Bandit Captain\n- {pinned_text}\n" in full
    page.get_by_role("button", name="Copy Markdown").click()
    expect(page.locator("#copy-feedback")).to_have_text("Copied!")
    assert page.evaluate("navigator.clipboard.readText()") == full

    expect(page.get_by_role("link", name=re.compile("Download"))).to_have_count(0)

    # Toggle compact and copy it.
    page.get_by_label("Compact").check()
    compact = expect_preview_current(page, base_url, "compact")
    assert compact.startswith("**Bandit 1:** ")
    assert compact != full
    page.get_by_role("button", name="Copy Markdown").click()
    assert page.evaluate("navigator.clipboard.readText()") == compact

    # Show notes adds item notes to the preview and the copied text.
    page.get_by_label("Show notes").check()
    with_notes = page.wait_for_function(
        "() => document.querySelector('#md-text').textContent.includes(': *')").json_value()
    assert with_notes
    noted = expect_preview_current(page, base_url, "compact&notes=true")
    assert "Longsword: *1d8 slashing*" in noted
    page.get_by_role("button", name="Copy Markdown").click()
    assert page.evaluate("navigator.clipboard.readText()") == noted
    page.get_by_label("Show notes").uncheck()
    assert expect_preview_current(page, base_url, "compact") == compact

    # Refreshing loses the draft.
    page.reload()
    expect(page.locator("section.owner")).to_have_count(0)
    expect(page.get_by_role("button", name="Roll loot")).to_be_visible()
    expect(page.locator(".draft-indicator")).to_contain_text("loses the current result and all pins")


def test_reroll_all_keeps_pinned_entry_without_prompt(rolled: Page):
    page = rolled
    pinned_text = pin_first(page, "#owner-bandits-2")
    before = entry_ids(page, "#owner-bandits-1")
    dialogs = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))

    with page.expect_response(re.compile(r"/reroll$")):
        page.get_by_role("button", name="Reroll all unpinned").click()

    assert dialogs == []
    expect(page.locator("#owner-bandits-2 li.entry.pinned .text")).to_have_text(pinned_text)
    assert not set(before) & set(entry_ids(page, "#owner-bandits-1"))


def test_reset_draft_clears_pins_without_prompt(rolled: Page):
    page = rolled
    page.get_by_role("button", name="Pin all for Bandit Captain", exact=True).click()
    expect(page.locator(f"{CAPTAIN}.all-pinned")).to_have_count(1)
    dialogs = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))

    with page.expect_response(re.compile(r"/reset$")):
        page.get_by_role("button", name="Reset draft").click()

    assert dialogs == []
    expect(page.locator("li.entry.pinned")).to_have_count(0)
    expect(page.locator("section.owner")).to_have_count(6)


def test_delete_pinned_entry(rolled: Page):
    page = rolled
    text = pin_first(page, CAPTAIN)
    count = page.locator(f"{CAPTAIN} li.entry").count()

    page.locator(f"{CAPTAIN} li.entry.pinned .delete").click()

    expect(page.locator(f"{CAPTAIN} li.entry")).to_have_count(count - 1)
    expect(page.locator("#md-text")).not_to_contain_text(f"## Bandit Captain\n- {text}\n")


def test_error_banner_shows_useful_message(rolled: Page, base_url):
    page = rolled
    page.evaluate(
        """() => document.querySelector('#owner-bandits-1 .actions button')
                 .setAttribute('hx-post', '/api/results/expired/owners/x/reroll')"""
    )
    page.evaluate("htmx.process(document.querySelector('#owner-bandits-1'))")

    page.get_by_role("button", name="Reroll unpinned for Bandit 1").click()

    expect(page.locator("#error-banner")).to_be_visible()
    expect(page.locator("#error-banner")).to_contain_text("draft may have expired")
    assert any("404" in e for e in page.console_errors)
    page.console_errors.clear()
    page.locator("#error-banner").evaluate("b => b.hidden = true")


def test_narrow_layout_and_focus(rolled: Page):
    page = rolled
    page.set_viewport_size({"width": 390, "height": 800})

    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    preview = page.locator("#md-text").bounding_box()
    assert preview["x"] >= 0 and preview["x"] + preview["width"] <= 390
    assert page.locator("#md-text").evaluate("e => getComputedStyle(e).whiteSpace") == "pre-wrap"

    page.locator("h1").click()
    for _ in range(5):
        page.keyboard.press("Tab")
        if page.evaluate("['SELECT', 'BUTTON', 'A'].includes(document.activeElement.tagName)"):
            break
    assert page.evaluate("document.activeElement.matches(':focus-visible')")
    assert page.evaluate("getComputedStyle(document.activeElement).outlineStyle") == "solid"

    names = page.locator("button, a.button").evaluate_all(
        "els => els.map(e => (e.getAttribute('aria-label') || e.textContent).trim())"
    )
    assert names and all(names)


def test_reroll_group_replaces_only_that_group(rolled: Page):
    page = rolled
    bandits = entry_ids(page, "#owner-bandits-3")
    captain = entry_ids(page, CAPTAIN)

    with page.expect_response(re.compile(r"/groups/bandits/reroll$")):
        page.locator("#owner-bandits-1").get_by_role("button", name="Reroll group bandits").click()

    expect(page.locator("section.owner")).to_have_count(6)
    assert not set(bandits) & set(entry_ids(page, "#owner-bandits-3"))
    assert entry_ids(page, CAPTAIN) == captain


def test_pinning_does_not_move_entries(rolled: Page):
    page = rolled
    owner = "#owner-bandit_captain-1"
    before = page.locator(f"{owner} li.entry .text").all_inner_texts()

    page.locator(f"{owner} li.entry").nth(3).locator("button.pin").click()
    expect(page.locator(f"{owner} li.entry").nth(3)).to_have_class(re.compile("pinned"))
    page.locator(f"{owner} li.entry").last.locator("button.pin").click()
    expect(page.locator(f"{owner} li.entry").last).to_have_class(re.compile("pinned"))

    assert page.locator(f"{owner} li.entry .text").all_inner_texts() == before


def test_quick_items(page: Page, base_url):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{base_url}/")
    batches = page.locator(".quick-batch")

    expect(page.locator("#magic-wealth")).to_have_count(0)
    page.locator("#mundane-wealth").fill("0")
    expect(page.locator('output[for="mundane-wealth"]')).to_have_text("Poor · 0 to 1 gp")
    page.locator("#mundane-wealth").fill("2")
    page.locator("#quick-count").fill("3")
    page.get_by_role("button", name="✦ Magic items").click()
    expect(page.locator(".quick-batch.magic .quick-item")).to_have_count(3)
    expect(batches.first.locator("h3")).to_have_text("✦ Magic items")
    expect(page.locator(".quick-batch.magic .tag")).to_have_count(0)  # rarity is not shown

    page.get_by_role("button", name="⚒ Mundane items").click()
    expect(batches).to_have_count(2)
    expect(batches.first.locator("h3")).to_contain_text("Mundane items (average)")

    page.locator(".quick-batch.magic .remove-item").first.click()
    expect(page.locator(".quick-batch.magic .quick-item")).to_have_count(2)
    batches.first.locator(".remove-batch").click()
    expect(batches).to_have_count(1)

    page.get_by_role("button", name="Clear").click()
    expect(batches).to_have_count(0)
    assert page.locator(".markdown").count() == 0
    assert errors == []


def test_quick_items_sources_can_be_deselected(page: Page, base_url):
    page.goto(f"{base_url}/")
    pills = page.locator("#quick-sources input[type=checkbox]")
    expect(pills.first).to_be_checked()
    for n in range(pills.count()):
        if pills.nth(n).get_attribute("value") != "weapons_armor":
            page.locator("#quick-sources label").nth(n).click()
    expect(page.locator("#quick-sources input:checked")).to_have_count(1)

    page.get_by_role("button", name="⚒ Mundane items").click()
    expect(page.locator(".quick-batch .tag.category").first).to_be_visible()
    categories = set(page.locator(".quick-batch .tag.category").all_text_contents())
    assert categories <= {"weapon", "armor"}

    page.get_by_role("button", name="✦ Magic items").click()
    expect(page.locator(".quick-batch.magic .entry.empty")).to_have_text("No items match.")


def test_double_click_selects_only_one_source_and_again_selects_all(page: Page, base_url):
    page.goto(f"{base_url}/")
    pill = page.locator("label.pill:has(input[value=magic_items])")
    checked = page.locator("#quick-sources input:checked")
    total = page.locator("#quick-sources input[type=checkbox]").count()

    pill.dblclick()
    expect(checked).to_have_count(1)
    expect(pill.locator("input")).to_be_checked()

    pill.dblclick()
    expect(checked).to_have_count(total)
