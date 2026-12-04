"""Browser acceptance tests for the quick items page (Playwright, Chromium)."""

from playwright.sync_api import Page, expect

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

    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.locator(".quick-batch.magic .copy-item").first.click()
    expect(page.locator(".quick-batch.magic .copy-item").first).to_have_text("✓")
    assert page.evaluate("navigator.clipboard.readText()").startswith("**")
    batches.first.locator(".copy-batch").click()
    copied = page.evaluate("navigator.clipboard.readText()")
    assert copied.startswith("### Mundane items (average)") and copied.count("\n**") == 3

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


def test_double_click_works_on_the_source_pills_too(page: Page, base_url):
    page.goto(f"{base_url}/")
    pill = page.locator("#quick-origins label.pill").first
    checked = page.locator("#quick-origins input:checked")
    total = page.locator("#quick-origins input[type=checkbox]").count()

    pill.dblclick()
    expect(checked).to_have_count(1)
    expect(page.locator("#quick-sources input[type=checkbox]:not(:checked)")).to_have_count(0)  # the kind pills are left alone

    pill.dblclick()
    expect(checked).to_have_count(total)
