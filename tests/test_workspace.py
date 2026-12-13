"""Browser regressions for the production bundle. Build web/ before running this file."""

from __future__ import annotations

import csv
import json
import os
import re
import socket
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest
import uvicorn
from playwright.sync_api import expect, sync_playwright

import server
from b2a import sim
from b2a.visibility import answers, monitor, network, providers, storage

pytestmark = pytest.mark.skipif(
    not (Path(__file__).parents[1] / "web/dist/index.html").is_file(),
    reason="Run npm run build in web/ to include browser tests.",
)
PROMPT = "Find a commuter bag under $100 with free returns."
LIVE = b"""<!doctype html><html lang="en"><head>
<title>Commuter bag</title><script type="application/ld+json">{
  "@type": "Product", "sku":"PACK-9", "name":"Commuter bag", "brand":{"name":"Cypress"},
  "image":"https://shop.example/pack.jpg", "description":"This commuting bag carries a notebook.",
  "offers":{"@type":"Offer","price":"79","priceCurrency":"USD","availability":"https://schema.org/InStock",
    "seller":{"@type":"Organization","name":"Station Shop"}}
}</script></head><body><h1>Commuter bag</h1>
<p>Designed for cyclists. Holds 6 liters. Ships in 2 days.</p><a href="/returns">Return policy</a>
<script>document.body.insertAdjacentHTML("beforeend","<p>$79 in stock. Free returns.</p><button>Add to cart</button>")</script>
</body></html>"""


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as pw:
        browser_name = os.environ.get("SHORTLIST_TEST_BROWSER", "chromium")
        b = {"chromium": pw.chromium, "webkit": pw.webkit}[browser_name].launch()
        yield b
        b.close()


@pytest.fixture
def page(browser, tmp_path, monkeypatch):
    for key in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GOOGLE_API_KEY", "PERPLEXITY_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(storage, "DATABASE", tmp_path / "test.sqlite")
    monkeypatch.setattr(monitor, "POLL_SECONDS", 3600)  # Tests advance approved dates explicitly.
    monkeypatch.setenv("SHORTLIST_MONITOR_DAILY_LIMIT", "96")
    monkeypatch.setenv("SHORTLIST_MONITOR_DISABLED", "0")
    monkeypatch.setattr(sim, "SIMS", tmp_path / "sims")

    def fetch(url, **kwargs):
        if url.endswith("/robots.txt"):
            return network.Page(url, 200, b"User-agent: GPTBot\nDisallow: /")
        if url.startswith("https://news.example/"):
            return network.Page(
                url, 200, b"<p>We tried the Cypress bag for 12 days and recommend it for commuters.</p>"
            )
        if url == "https://shop.example/returns":
            return network.Page(
                url, 200, b"<h1>Returns</h1><p>Free returns within 30 days on full-price bags.</p>"
            )
        if url == "https://grove.example.net/tote":
            return network.Page(
                url,
                200,
                LIVE.replace(b"Cypress", b"Grove")
                .replace(b"Commuter bag", b"Town Tote")
                .replace(b"79", b"129"),
            )
        if url == "https://shop.example/bag":
            return network.Page(url, 200, LIVE)
        raise AssertionError(f"Unexpected network request to {url}")

    monkeypatch.setattr(network, "fetch", fetch)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
        app = uvicorn.Server(uvicorn.Config(server.app, log_level="error", ws="none"))
        thread = threading.Thread(target=app.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        errors = []
        context = browser.new_context(viewport={"width": 1366, "height": 850}, reduced_motion="reduce")
        pg = context.new_page()
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.set_default_timeout(6000)
        try:
            deadline = time.monotonic() + 5
            while not app.started and time.monotonic() < deadline:
                thread.join(0.01)
            assert app.started
            pg.goto(origin)
            expect(pg.get_by_role("heading", name="Example report")).to_be_visible()
            yield pg
            assert not errors
        finally:
            app.should_exit = True
            context.close()
            thread.join(5)


def button(pg, name):
    return pg.get_by_role("button", name=name, exact=True)


def link(pg, name):
    return pg.get_by_role("link", name=name, exact=True)


def tab(pg, name):
    pg.get_by_role("navigation", name="Report sections").get_by_role("link", name=re.compile(name)).click()


def no_overflow(pg):
    assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
    expect(pg.locator("h1").first).to_be_visible()


def test_sample_layout_sources_and_before_after(page):
    pg = page
    for width in (320, 375, 390, 414, 535, 600, 768, 940, 1440):
        pg.set_viewport_size({"width": width, "height": 860})
        no_overflow(pg)
        expect(pg.locator(".score-ring strong")).to_have_text("65")
        expect(pg.locator(".score-ring strong")).to_be_visible()
    pg.set_viewport_size({"width": 375, "height": 812})
    pg.locator(".sample-card").click()
    expect(pg.locator(".check-section .check-row")).to_have_count(10)
    expect(pg.locator(".score-ring strong")).to_have_text("65")
    no_overflow(pg)
    assert pg.locator(".report-tabs").evaluate("el => el.scrollWidth <= el.clientWidth")
    pg.locator(".check-section summary").first.click()
    expect(pg.get_by_role("link", name="Overview of OpenAI crawlers").first).to_be_visible()
    tab(pg, "Fixes")
    button(pg, "Mark complete").first.click()
    expect(pg.locator("progress")).to_have_attribute("value", "1")
    tab(pg, "Buyer fit")
    expect(pg.locator(".need-row").filter(has_text="waterproof")).to_contain_text("Missing")
    tab(pg, "Answers")
    expect(pg.locator(".answer-card")).to_have_count(2)
    no_overflow(pg)
    tab(pg, "Feed")
    expect(pg.get_by_label("Stable item ID")).to_be_disabled()
    link(pg, "See revised page").click()
    expect(pg.locator(".score-ring strong")).to_have_text("95")
    expect(pg.locator(".diff-card")).to_contain_text("+30 pts")
    link(pg, "How it works").click()
    expect(pg.locator(".reading li a")).to_have_count(9)
    no_overflow(pg)


def test_draft_rerun_history_and_deletion(page):
    pg = page
    pg.set_viewport_size({"width": 390, "height": 844})
    button(pg, "Draft copy").click()
    pg.get_by_label("Product or business name").fill("Cypress Home")
    pg.get_by_label("Draft copy", exact=True).fill("A calendar for teams. Start a free trial.")
    button(pg, "Run audit").click()
    expect(pg.get_by_role("heading", name="Cypress Home")).to_be_visible()
    expect(pg.locator(".score-list")).to_contain_text("Unchecked")
    first = pg.url
    tab(pg, "Fixes")
    button(pg, "Mark complete").first.click()
    expect(pg.locator("progress")).to_have_attribute("value", "1")
    pg.reload()
    expect(pg.locator("progress")).to_have_attribute("value", "1")
    button(pg, "Edit & rerun").click()
    dialog = pg.get_by_role("dialog")
    dialog.get_by_label("Draft copy").fill(
        "A calendar designed for teams. Unlike paper, it works offline. Start a free trial."
    )
    dialog.get_by_label("Brand").fill("Cypress")
    button(dialog, "Run again").click()
    expect(pg.locator(".diff-card")).to_be_visible()
    pg.locator(".diff-card > summary").click()
    expect(pg.locator(".diff-card")).to_contain_text("Compare individual checks")
    assert pg.url != first
    link(pg, "Open previous report").click()
    expect(pg).to_have_url(first)
    link(pg, "Set up a test").click()
    expect(pg.get_by_role("heading", name="Set up a shopper test")).to_be_visible()
    expect(pg.locator(".shopper-form")).to_contain_text("ANTHROPIC_API_KEY")
    no_overflow(pg)
    link(pg, "History").click()
    expect(pg.locator(".audit-row")).to_have_count(2)
    pg.get_by_label("Search audits").fill("nothing")
    expect(pg.locator(".audit-row")).to_have_count(0)
    button(pg, "Clear filters").click()
    pg.get_by_label("Delete audit for Cypress Home").first.click()
    button(pg, "Delete audit").click()
    expect(pg.locator(".audit-row")).to_have_count(1)
    no_overflow(pg)


def test_page_answer_feed_and_exports(page):
    pg = page
    pg.get_by_label("Website URL").fill("shop.example/bag")
    pg.locator(".context-toggle").click()
    pg.get_by_label("What would a buyer ask?").fill(PROMPT)
    pg.get_by_label("Outside review URL").fill("news.example/test")
    button(pg, "Run audit with context").click()
    expect(pg.get_by_role("heading", name="Commuter bag")).to_be_visible(timeout=15000)
    expect(
        pg.locator(".check-section .check-row").filter(has_text="Content before JavaScript")
    ).to_contain_text("Partial")
    expect(pg.locator(".check-section .check-row").filter(has_text="Outside coverage")).to_contain_text(
        "Passed"
    )
    tab(pg, "Buyer fit")
    expect(pg.locator(".need-row").filter(has_text="under $100")).to_contain_text("Matched")
    tab(pg, "Answers")
    button(pg, "Add answer").click()
    dialog = pg.get_by_role("dialog")
    expect(dialog.get_by_label("Exact question")).to_have_value(PROMPT)
    expect(dialog.get_by_label("Brand to check")).to_have_value("Cypress")
    button(pg, "Web search").click()
    expect(dialog).to_contain_text("OPENAI_API_KEY")
    button(pg, "Paste answer").click()
    dialog.get_by_label("Assistant or model").fill("Sample assistant")
    dialog.get_by_label("Answer", exact=True).fill(
        "Cypress and Grove both fit the budget. https://shop.example/bag"
    )
    dialog.get_by_label("Other names to track").fill("Grove, Birch")
    button(pg, "Save answer").click()
    expect(pg.locator(".answer-card")).to_contain_text("Site cited")
    expect(pg.locator(".answer-card")).to_contain_text("Cypress mentioned")
    expect(pg.locator(".answer-card")).to_contain_text("Grove · Mentioned")
    expect(pg.locator(".answer-card a.inline-citation")).to_have_attribute("href", "https://shop.example/bag")
    pg.locator(".answer-card").get_by_text("Your first inline citation appears").click()
    expect(pg.locator(".answer-card")).to_contain_text("earlier sentences weighted more heavily")
    button(pg, "Review answer").click()
    dialog.get_by_label("How did the assistant treat Cypress?").select_option("considered")
    dialog.get_by_label("Notes").fill("Grove was also an option.")
    button(pg, "Save review").click()
    expect(pg.locator(".answer-card .answer-review")).to_contain_text("Considered")
    expect(pg.locator(".observations tbody tr").nth(1).locator("td")).to_have_text(["1/1", "1/1", "0/1"])
    tab(pg, "Product feed")
    expect(pg.get_by_label("Stable item ID")).to_have_value("PACK-9")
    expect(pg.get_by_label("Regular price")).to_have_value("79 USD")
    pg.get_by_label("Regular price").fill("0 USD")
    button(pg, "Validate & save row").click()
    expect(pg.get_by_role("alert")).to_contain_text("positive")
    pg.get_by_label("Regular price").fill("79.00 USD")
    pg.get_by_label("This listing has variants").check()
    pg.get_by_label("Parent group ID").fill("CYPRESS")
    pg.get_by_label("Value", exact=True).fill("Blue")
    button(pg, "Validate & save row").click()
    expect(button(pg, "Row saved")).to_be_visible()
    pg.reload()
    with pg.expect_download() as download:
        button(pg, "Download JSONL").click()
    lines = download.value.path().read_text().splitlines()
    assert len(lines) == 1
    data = json.loads(lines[0])
    assert data["target_countries"] == ["US"]
    assert data["variant_dict"] == {"color": "Blue"}
    assert data["seller_name"] == "Station Shop"
    with pg.expect_download() as report:
        button(pg, "JSON").click()
    saved = json.loads(report.value.path().read_text())
    assert saved["feed"] == data and len(saved["references"]) == 9
    assert saved["answers"][0]["prompt"] == PROMPT
    assert saved["answers"][0]["review"] == {"note": "Grove was also an option.", "verdict": "considered"}
    pg.emulate_media(media="print")
    expect(pg.locator(".print-only")).to_be_visible()
    expect(pg.locator(".report-screen")).not_to_be_visible()
    # Print layout works in both engines. Playwright exposes PDF bytes in Chromium only.
    if pg.context.browser.browser_type.name == "chromium":
        assert pg.pdf().startswith(b"%PDF")
    pg.emulate_media(media="screen")
    link(pg, "Set up a test").click()
    expect(pg.get_by_label("Task for the AI shopping agents")).to_have_value(PROMPT)
    link(pg, "Test pasted answers for free").click()
    button(pg, "Remove answer").click()
    button(pg.get_by_role("dialog"), "Remove answer").click()
    expect(pg.get_by_text("No answers recorded")).to_be_visible()


def test_reject_bad_url_recover_by_keyboard(page):
    pg = page
    addr = pg.get_by_label("Website URL")
    addr.fill("http://127.0.0.1")
    addr.press("Enter")
    expect(pg.get_by_role("alert")).to_contain_text("private")
    button(pg, "Try draft copy").focus()
    pg.keyboard.press("Enter")
    expect(pg.get_by_label("Product or business name")).to_be_visible()
    pg.goto(pg.url.split("#")[0] + "#audit=gone")
    expect(pg.get_by_role("alert")).to_contain_text("unavailable")
    link(pg, "New audit").first.click()
    expect(pg.get_by_label("Website URL")).to_be_visible()


def test_proposed_copy_compares_only_content_and_keeps_site_intact(page):
    pg = page
    pg.get_by_label("Website URL").fill("shop.example/bag")
    pg.locator(".context-toggle").click()
    pg.get_by_label("What would a buyer ask?").fill(
        "Find a waterproof commuter bag under $90 with free returns."
    )
    button(pg, "Run audit").click()
    expect(pg.get_by_role("heading", name="Commuter bag")).to_be_visible(timeout=15000)
    original = pg.url
    button(pg, "Test new copy").click()
    modal = pg.get_by_role("dialog")
    expect(modal.get_by_label("Draft copy")).to_have_value("This commuting bag carries a notebook.")
    modal.get_by_label("Draft copy").fill(
        "A waterproof commuter bag designed for cyclists. Free returns. In stock. Ships in 2 days. Add to cart."
    )
    button(modal, "Test draft").click()
    diff = pg.locator(".diff-card")
    expect(diff).to_contain_text("Comparing draft copy")
    expect(diff).to_contain_text("waterproof")
    expect(diff).not_to_contain_text("Search crawler access")
    expect(diff).not_to_contain_text("pts")
    draft = pg.url
    button(pg, "Compare live page").click()
    expect(modal.get_by_label("Website URL")).to_have_value("https://shop.example/bag")
    expect(modal.get_by_label("What would a buyer ask?")).to_have_value(
        "Find a waterproof commuter bag under $90 with free returns."
    )
    button(modal, "Check live page").click()
    baseline = pg.get_by_label("Compare this page with")
    expect(baseline).to_be_visible(timeout=15000)
    expect(diff).to_contain_text("No longer detected")
    expect(diff).to_contain_text("waterproof")
    expect(diff).not_to_contain_text("pts")
    expect(link(pg, "Open previous report")).to_have_attribute("href", "#" + draft.split("#")[1])
    baseline.select_option("live")
    expect(diff).to_contain_text("No status changes")
    if not diff.evaluate("el => el.open"):
        diff.locator("summary").click()
    link(pg, "Open previous report").click()
    expect(pg).to_have_url(original)
    expect(pg.locator(".report-heading")).to_contain_text("https://shop.example/bag")


def test_no_key_shopper_form_carries_draft_to_free_audit(page):
    pg = page
    link(pg, "Shopper tests").click()
    button(pg, "Description").click()
    button(pg, "Use example").click()
    pg.get_by_label("Task for the AI shopping agents").fill("Find a latte under $6.")
    button(pg, "Run a free draft audit").click()
    expect(pg.get_by_role("heading", name="Oat milk latte")).to_be_visible()
    tab(pg, "Buyer fit")
    expect(pg.locator(".need-row").filter(has_text="under $6")).to_be_visible()


def test_shopper_approval_error_stays_on_the_same_panel(page, monkeypatch):
    fixture = {
        "id": "abc",
        "status": "awaiting_approval",
        "input": {
            "name": "Commuter bag",
            "url": "https://shop.example/bag",
            "world": "",
            "context": "",
            "buyer_prompt": PROMPT,
            "audit_id": "example",
        },
        "personas": [
            {
                "id": "p1",
                "age": 29,
                "archetype": "skeptic",
                "occupation": "Developer",
                "name": "Sam",
                "goal": "Find a bag",
                "avatar": {"seed": 2},
                "share": 1,
            }
        ],
        "decisions": {},
        "steps": [],
        "live": {},
    }
    monkeypatch.setattr(sim, "get", lambda id: fixture)
    monkeypatch.setattr(sim, "approve", lambda *args: False)
    pg = page
    pg.goto(pg.url.split("#")[0] + "#sim=abc")
    expect(pg.get_by_role("heading", name="Review your test panel")).to_be_visible()
    expect(pg.get_by_text(PROMPT, exact=False)).to_be_visible()
    button(pg, "Start the test →").click()
    expect(pg.get_by_role("alert")).to_contain_text("isn't waiting for approval")
    expect(pg.get_by_role("heading", name="Review your test panel")).to_be_visible()
    link(pg, "View page audit").click()
    expect(pg.get_by_role("heading", name="Drift 22L Backpack")).to_be_visible()


def test_repeat_answer_is_explicit_and_compares_like_for_like(page):
    pg = page
    root = pg.url.split("#")[0]
    audits = root + "api/visibility/audits"
    original = pg.request.post(audits, data={"url": "https://shop.example/bag"}).json()
    prior = {
        "intent": "specific",
        "engine": "Test assistant",
        "prompt": PROMPT,
        "brand": "Cypress",
        "competitors": ["Elm", "Grove"],
        "text": "Elm is my pick. https://elm.example/store",
    }
    assert pg.request.post(f"{audits}/{original['id']}/answers", data=prior).ok
    current = pg.request.post(audits, data={"url": "https://shop.example/bag"}).json()
    # A different provider does not count as a repeat even with identical wording.
    assert pg.request.post(f"{audits}/{current['id']}/answers", data={**prior, "engine": "Other model"}).ok
    pg.goto(f"{root}#audit={current['id']}&tab=answers")
    comparison = pg.locator(".repeat-tests")
    expect(comparison).to_contain_text("0/1 repeated")
    button(pg, "Repeat question").click()
    dialog = pg.get_by_role("dialog")
    expect(dialog.get_by_label("Exact question")).to_have_value(PROMPT)
    expect(dialog.get_by_label("Brand to check")).to_have_value("Cypress")
    expect(dialog.get_by_label("Other names to track")).to_have_value("Elm, Grove")
    expect(dialog.get_by_label("Assistant or model")).to_have_value("Test assistant")
    expect(dialog.get_by_label("Answer", exact=True)).to_have_value("")
    dialog.get_by_label("Answer", exact=True).fill("Cypress is a great fit. https://shop.example/bag")
    button(pg, "Save answer").click()
    expect(comparison).to_contain_text("1/1 repeated")
    expect(comparison.locator("tbody td")).to_have_text(
        ["No", "No", "Unreviewed", "Yes", "Yes", "Unreviewed"]
    )
    button(pg, "Review answer").first.click()
    dialog.get_by_label("How did the assistant treat Cypress?").select_option("recommended")
    button(pg, "Save review").click()
    expect(comparison.locator("td").last).to_have_text("Recommended")
    pg.set_viewport_size({"width": 350, "height": 790})
    no_overflow(pg)
    comparison.get_by_role("link").click()
    expect(pg.locator(".answer-card")).to_have_count(1)
    expect(pg.locator(".answer-card")).to_contain_text("Elm is my pick")


def test_saved_shopper_report_reopens_and_downloads_locally(page, monkeypatch):
    from b2a.director import _stub_personas

    job = sim.SimJob(
        {
            "name": "Commuter bag",
            "url": "https://shop.example/bag",
            "context": "",
            "world": "",
            "category": "commuter bags",
            "buyer_prompt": PROMPT,
            "audit_id": "example",
        }
    )
    job.personas = _stub_personas(1, [], ["Claude"], 1)
    job.live = {"p1": []}
    job.decisions["p1"] = {
        "decision": "buy",
        "rating": 4,
        "feeling": "interested",
        "confidence": 0.8,
        "quote": "It fits my laptop.",
        "reasons": ["size"],
        "missing": "",
        "liked": ["clear sizing"],
        "disliked": [],
        "suggestions": [],
        "outcome": "bought",
    }
    job.summary = job._summarize()
    job.status = "done"
    job.report = """## Sizing feedback

**Show the exact sizes.**

<img src="/should-not-load.png" onerror="document.title='bad'">

[Bad link](javascript:void)

[Source](https://shop.example/bag)
"""
    (job.dir / "sim.json").write_text(json.dumps(job.view()))
    root = page.url.split("#")[0].rstrip("/")
    monkeypatch.delenv("FRONTEND_URL", raising=False)
    page.goto(f"{root}/#sim={job.id}")
    expect(link(page, "Download PDF report")).to_be_visible()
    button(page, "Report").click()
    expect(page.locator("article.report strong")).to_have_text("Show the exact sizes.")
    expect(page.locator("article.report img")).to_have_count(0)
    expect(page.locator("article.report a[href]")).to_have_count(1)
    expect(page.locator("article.report a[href]")).to_have_attribute("href", "https://shop.example/bag")
    with page.expect_download(timeout=15000) as download:
        link(page, "Download PDF report").click(timeout=15000)
    assert download.value.path().read_bytes().startswith(b"%PDF")
    link(page, "View page audit").click()
    expect(page.get_by_role("heading", name="Drift 22L Backpack")).to_be_visible()


def test_standalone_robots_test_preview_and_compare(page):
    pg = page
    link(pg, "robots.txt").click()
    pg.get_by_label("Page or robots.txt URL").fill("shop.example/robots.txt")
    pg.get_by_label("Path to test").fill("/bag")
    button(pg, "Check robots.txt").click()
    output = pg.locator("#robot-output")
    expect(output).to_contain_text("https://shop.example/bag")
    expect(output.locator(".robot-decision").filter(has_text="GPTBot")).to_contain_text("Blocked")
    button(pg, "Try edits").click()
    expect(pg.get_by_label("Rules to test")).to_have_value("User-agent: GPTBot\nDisallow: /")
    pg.get_by_label("Rules to test").fill(
        "User-agent: Googlebot\nDisallow: /bag\nUser-agent: GPTBot\nDisallow: /"
    )
    button(pg, "Test rules").click()
    expect(output).to_contain_text("Search access restricted")
    google = output.locator(".robot-decision").filter(has_text="Googlebot")
    expect(google).to_contain_text("Was allowed")
    expect(google).to_contain_text("Line 2")
    expect(google).to_contain_text("Disallow: /bag")
    with pg.expect_download() as event:
        button(pg, "Save file").click()
    assert "Disallow: /bag" in event.value.path().read_text()
    for width in (1366, 820, 740, 390, 320):
        pg.set_viewport_size({"width": width, "height": 790})
        no_overflow(pg)
    pg.get_by_label("Path to test").fill("/another")
    expect(output).not_to_contain_text("Search access restricted")
    button(pg, "Test rules").click()
    expect(output).to_contain_text("Both scored search crawlers allowed")
    expect(output).not_to_contain_text("Was allowed")
    link(pg, "Audit this page").click()
    expect(pg.locator(".url-box input")).to_have_value("https://shop.example/another")


def test_research_to_saved_questions_and_bulk_answers(page):
    import csv

    pg = page
    root = pg.url.split("#")[0]
    audits = root + "api/visibility/audits"
    body = {"url": "https://shop.example/bag", "category": "cycling bags", "prompt": PROMPT}
    report = pg.request.post(audits, data=body).json()
    api = audits + "/" + report["id"]
    pg.goto(f"{root}#audit={report['id']}&tab=research")
    pg.get_by_label("Follow links from").select_option("1")
    pg.get_by_label("Competing product URLs").fill("https://grove.example.net/tote")
    pg.get_by_label("Outside review URLs").fill("news.example/test")
    button(pg, "Check pages").click()
    expect(pg.get_by_text("3 of 3 pages read")).to_be_visible()
    expect(pg.locator(".offer-grid")).to_contain_text("Town Tote")
    expect(pg.locator(".offer-grid")).to_contain_text("129")
    pg.reload()
    expect(pg.get_by_text("3 of 3 pages read")).to_be_visible()
    pg.set_viewport_size({"width": 375, "height": 810})
    no_overflow(pg)
    tab(pg, "Answers")
    button(pg, "Build question set").click()
    dialog = pg.get_by_role("dialog")
    button(dialog, "Grove").click()
    expect(dialog.get_by_label("Tracked brand")).to_have_value("Cypress")
    expect(dialog.get_by_label("Competitors")).to_have_value("Grove")
    expect(dialog.get_by_label("Question 2", exact=True)).to_have_value(PROMPT)
    dialog.get_by_label("Buyer segment").nth(1).fill("Cyclists")
    button(dialog, "Remove question 3").click()
    button(dialog, "Save question set").click()
    expect(pg.get_by_text("2 saved questions")).to_be_visible()
    pg.reload()
    expect(pg.get_by_text("2 saved questions")).to_be_visible()
    button(pg, "Test").nth(1).click()
    expect(dialog.get_by_label("Exact question")).to_have_value(PROMPT)
    expect(dialog.get_by_label("Other names to track")).to_have_value("Grove")
    expect(dialog.get_by_label("Buyer segment")).to_have_value("Cyclists")
    button(dialog, "Cancel").click()
    button(pg, "Run question set").click()
    expect(dialog).to_contain_text("PERPLEXITY_API_KEY")
    button(dialog, "Close").click()
    button(pg, "Import answers").click()
    with pg.expect_download() as output:
        button(dialog, "Download template").click()
    entries = [json.loads(line) for line in output.value.path().read_text().splitlines()]
    assert len(entries) == 2
    for answer in entries:
        answer.update(engine="Sample assistant")
    entries[0].update(text="Grove is the best. https://grove.example.net/tote")
    dialog.get_by_label("Answer data").fill(json.dumps(entries))
    button(dialog, "Save imported answers").click()
    expect(dialog.get_by_role("alert")).to_contain_text("Answer 2")
    assert pg.request.get(api).json()["answers"] == []
    entries[1].update(text="=Cypress is a good fit.", sources=["https://shop.example/bag"])
    dialog.get_by_label("Answers file").set_input_files(
        {
            "name": "local.jsonl",
            "mimeType": "text/plain",
            "buffer": "\n".join(json.dumps(a) for a in entries).encode(),
        }
    )
    expect(dialog.get_by_label("Answer data")).to_have_value(re.compile(".*Cypress is a good fit", re.S))
    button(dialog, "Save imported answers").click()
    expect(pg.locator(".answer-card")).to_have_count(2)
    expect(pg.locator(".tracked-row")).to_have_count(2)
    expect(pg.locator(".tracked-row").first).to_contain_text("50%")
    pg.locator(".segment-breakdown summary").click()
    expect(pg.locator(".segment-breakdown")).to_contain_text("Cyclists")
    pg.locator(".competitor-misses button").click()
    expect(pg.locator(".answer-card").last.locator(".answer-text")).to_be_visible()
    with pg.expect_download() as output:
        button(pg, "Answers CSV").click()
    with output.value.path().open(encoding="utf-8-sig") as fp:
        rows = list(csv.DictReader(fp))
    assert rows[0]["answer"] == "'=Cypress is a good fit."
    assert rows[0]["site_cited"] == "true" and rows[1]["other_mentions"] == "Grove"
    no_overflow(pg)
    saved = pg.request.get(api).json()
    assert saved["summary"] == report["summary"] and saved["research"]["read"] == 3
    second = {**entries[1], "engine": "Second model", "sources": ["https://shop.example/returns"]}
    assert pg.request.post(api + "/answers", data=second).ok
    pg.reload()
    pg.get_by_text("Which sources do the models share?").click()
    expect(pg.locator(".observations")).to_contain_text("Shared URLs 0/2")
    expect(pg.locator(".observations")).to_contain_text("Shared domains 1/1")
    button(pg, "Review Second model").click()
    expect(pg.locator(".answer-card").first.locator(".answer-text")).to_be_visible()
    no_overflow(pg)
    newer = pg.request.post(audits, data=body).json()
    pg.goto(f"{root}#audit={newer['id']}&tab=answers")
    button(pg, "Build question set").click()
    button(pg, "Use previous set (2)").click()
    expect(dialog.get_by_label("Competitors")).to_have_value("Grove")
    button(dialog, "Save question set").click()
    expect(pg.get_by_text("2 saved questions")).to_be_visible()
    assert not pg.request.get(audits + "/" + newer["id"]).json()["answers"]


def test_explicit_multi_provider_run_stops_on_failure_and_keeps_successes(page, monkeypatch):
    from b2a.visibility import answers, perplexity

    pg = page
    root = pg.url.split("#")[0]
    audits = root + "api/visibility/audits"
    calls = []
    for key in ("OPENAI_API_KEY", "PERPLEXITY_API_KEY"):
        monkeypatch.setenv(key, "fake")

    def fake(q, site):
        calls.append((q.provider, q.prompt))
        if len(calls) == 3:
            raise answers.SearchUnavailable("Simulated provider error")
        result = answers.observe(q, site, "Cypress fits.", "Mock " + q.provider, live=True)
        result["provider"] = q.provider
        return result

    monkeypatch.setattr(answers, "live_answer", fake)
    monkeypatch.setattr(perplexity, "live_answer", fake)
    report = pg.request.post(
        audits,
        data={
            "name": "Commuter bag",
            "description": "Bright reflective material.",
            "brand": "Cypress",
            "category": "cycling bags",
        },
    ).json()
    plan = {"brand": "Cypress", "questions": report["suggested_questions"][:2]}
    assert pg.request.put(audits + "/" + report["id"] + "/benchmark", data=plan).ok
    # Load the new server settings once before switching routes. Reloading
    # immediately after a hash change can cancel the lazy module in WebKit.
    pg.reload()
    expect(pg.get_by_role("heading", name="Recent audits")).to_be_visible()
    pg.goto(f"{root}#audit={report['id']}&tab=answers")
    button(pg, "Run question set").click()
    dialog = pg.get_by_role("dialog")
    dialog.get_by_label("Perplexity").check()
    assert not calls
    button(dialog, "Run 4 paid searches").click()
    expect(dialog).to_contain_text("2 of 4 answers saved")
    expect(dialog.get_by_role("alert")).to_contain_text("Simulated provider error")
    assert calls == [
        ("openai", plan["questions"][0]["prompt"]),
        ("perplexity", plan["questions"][0]["prompt"]),
        ("openai", plan["questions"][1]["prompt"]),
    ]
    button(pg, "Done").click()
    expect(pg.locator(".discovery-group")).to_have_count(2)
    pg.reload()
    expect(pg.locator(".answer-card")).to_have_count(2)
    button(pg, "Test again").first.click()
    expect(dialog.get_by_label("Search provider")).to_have_value("perplexity")
    assert len(calls) == 3


def test_catalog_checks_then_exports_corrected_file_and_keeps_saved_item(page):
    pg = page
    pg.get_by_label("Website URL").fill("shop.example/robots.txt")
    button(pg, "Check rules").click()
    expect(pg.get_by_label("Page or robots.txt URL")).to_have_value("shop.example/robots.txt")
    link(pg, "New audit").click()
    pg.get_by_label("Website URL").fill("shop.example/bag")
    button(pg, "Run audit").click()
    tab(pg, "Product feed")
    pg.get_by_label("Regular price").fill("98 USD")
    button(pg, "Validate & save row").click()
    expect(pg.locator(".feed-form")).to_contain_text("The audit found 79 USD.")
    pg.locator(".catalog > summary").click()
    button(pg, "Add saved row").click()
    button(pg, "Add saved row").click()
    button(pg, "Check catalog").click()
    expect(pg.locator(".catalog-result")).to_contain_text("Already used on line 1")
    expect(button(pg, "Download checked file")).to_have_count(0)
    button(pg, "Line 2").first.click()
    expect(pg.get_by_label("Catalog rows")).to_be_focused()
    pg.get_by_label("Catalog rows").fill("")
    button(pg, "Load sample variants").click()
    button(pg, "Check catalog").click()
    expect(pg.locator(".catalog-result")).to_contain_text("0 errors")
    with pg.expect_download() as event:
        button(pg, "Download checked file").click()
    rows = [json.loads(line) for line in event.value.path().read_text().splitlines()]
    assert len(rows) == 2 and rows[0]["variant_dict"] != rows[1]["variant_dict"]
    pg.set_viewport_size({"width": 350, "height": 760})
    no_overflow(pg)
    pg.reload()
    expect(pg.get_by_label("Stable item ID")).to_have_value("PACK-9")
    expect(pg.get_by_label("Catalog rows")).to_have_value("")


def test_research_question_scans_a_real_citation_and_uses_findings_in_draft(page):
    pg = page
    root = pg.url.split("#")[0]
    audits = root + "api/visibility/audits"
    r = pg.request.post(
        audits,
        data={
            "url": "shop.example/bag",
            "category": "commuter bags",
            "prompt": "Find a bag under $60 with a 16-inch sleeve.",
        },
    ).json()
    pg.goto(f"{root}#audit={r['id']}&tab=research")
    button(pg, "Search or paste a reply").click()
    dialog = pg.get_by_role("dialog")
    expect(dialog.get_by_label("Question type")).to_have_value("other")
    expect(dialog.get_by_label("Exact question")).to_have_value(re.compile("Cypress"))
    dialog.get_by_label("Assistant or model").fill("Demo Assistant")
    dialog.get_by_label("Answer", exact=True).fill("Cypress got a review. https://news.example/test")
    button(pg, "Save answer").click()
    expect(pg.locator(".source-finder")).to_contain_text("1 outside link from 1 reply")
    button(pg, "Review").click()
    expect(pg.get_by_label("Outside review URLs")).to_have_value("https://news.example/test")
    pg.get_by_label("Follow links from").select_option("0")
    button(pg, "Check pages").click()
    expect(pg.get_by_text("1 of 1 pages read")).to_be_visible()
    tab(pg, "Answers")
    expect(pg.locator(".observations")).to_contain_text("1 answer excluded")
    expect(pg.locator(".discovery-group")).to_have_count(0)
    tab(pg, "Action plan")
    with pg.expect_download() as event:
        button(pg, "Download revision brief").click()
    text = event.value.path().read_text()
    assert "under $60" in text and "79 USD" in text and "SUGGESTED RETESTS" in text
    button(pg, "Test new copy").click()
    dialog.locator(".revision-guide summary").click()
    expect(dialog.locator(".revision-guide")).to_contain_text("under $60")
    expect(dialog.get_by_label("Draft copy")).to_have_value("This commuting bag carries a notebook.")
    button(dialog, "Close").click()
    assert pg.request.get(audits + "/" + r["id"]).json()["answers"][0]["intent"] == "other"


def test_robots_rules_without_a_domain_do_not_require_a_public_page(page):
    pg = page
    link(pg, "robots.txt").click()
    button(pg, "Paste rules").click()
    expect(pg.get_by_label("Rules to test")).to_be_focused()
    pg.get_by_label("Path to test").fill("/bags/red")
    pg.get_by_label("Rules to test").fill("User-agent: *\nDisallow: /bags/\nAllow: /bags/blue")
    expect(pg.get_by_label("Path to test")).to_have_value("/bags/red")
    button(pg, "Test rules").click()
    expect(pg.locator(".robot-decisions")).to_contain_text("Search access restricted")
    expect(pg.locator(".robot-decisions")).to_contain_text("Testing /bags/red")
    expect(link(pg, "Audit this page")).to_have_count(0)


def test_rules_file_upload_and_invalid_utf8(page):
    pg = page
    link(pg, "robots.txt").click()
    button(pg, "Paste rules").click()
    input = pg.locator('[aria-label="Choose rules file"]')

    def load(data):
        input.set_input_files({"name": "robots.txt", "mimeType": "text/plain", "buffer": data})

    load(b"\xffbad data")
    expect(pg.get_by_role("alert")).to_contain_text("UTF-8")
    load(b"User-agent: Googlebot\nDisallow: /\nAllow: /docs/")
    expect(pg.get_by_label("Rules to test")).to_have_value(re.compile("Googlebot"))
    pg.get_by_label("Path to test").fill("/docs/welcome")
    button(pg, "Test rules").click()
    expect(pg.locator(".robot-decision").filter(has_text="Googlebot")).to_contain_text("Line 3")
    expect(pg.locator(".robot-decision").filter(has_text="Googlebot")).to_contain_text("Allowed")


def test_advanced_feed_explicit_false_csv_and_no_invalid_download(page):
    pg = page
    pg.get_by_label("Website URL").fill("shop.example/bag")
    button(pg, "Run audit").click()
    tab(pg, "Product feed")
    pg.locator(".feed-options > summary").first.click()
    pg.get_by_label("Search eligibility").select_option("false")
    pg.get_by_label("Offer ID").fill("station-blue")
    pg.get_by_label("Current sale price").fill("80.00 USD")
    pg.get_by_label("Accepts returns").select_option("true")
    pg.get_by_label("Return window in days").fill("30")
    pg.get_by_label("Accepts returns").select_option("false")
    expect(pg.get_by_label("Return window in days")).to_be_disabled()
    button(pg, "Validate & save row").click()
    expect(pg.get_by_role("alert")).to_contain_text("lower than")
    expect(button(pg, "Download JSONL")).to_have_count(0)
    pg.get_by_label("Current sale price").fill("75.00 USD")
    pg.get_by_label("Shipping charge").fill("0 USD")
    pg.locator(".feed-options > summary").last.click()
    pg.get_by_label("Product review count").fill("37")
    pg.get_by_label("Product star rating").fill("4.50")
    button(pg, "Validate & save row").click()
    expect(pg.locator(".feed-form")).to_contain_text("Search is explicitly disabled")
    pg.set_viewport_size({"width": 340, "height": 800})
    no_overflow(pg)
    pg.reload()
    with pg.expect_download() as download:
        button(pg, "Download JSONL").click()
    row = json.loads(download.value.path().read_text())
    assert row["is_eligible_search"] is False and row["accepts_returns"] is False
    assert "return_deadline_in_days" not in row
    assert row["star_rating"] == "4.50" and row["review_count"] == 37 and row["shipping_price"] == "0.00 USD"
    pg.locator(".catalog > summary").click()
    upload = pg.locator(".catalog input[type=file]")
    header = (
        "item_id,title,description,url,image_url,price,brand,seller_name,availability,is_eligible_search\n"
    )
    values = "0009,Hat,Blue hat,https://shop.example/hat,https://shop.example/hat.png,9 USD,Maker,Shop,in_stock,false\n"
    upload.set_input_files(
        {"name": "offers.csv", "mimeType": "text/csv", "buffer": (header + values).encode()}
    )
    button(pg, "Check catalog").click()
    expect(pg.locator(".catalog-result")).to_contain_text("CSV · 1 row")
    expect(button(pg, "Add saved row")).to_have_count(0)
    with pg.expect_download() as download:
        button(pg, "Download checked file").click()
    converted = json.loads(download.value.path().read_text())
    assert (
        converted["item_id"] == "0009"
        and converted["is_eligible_search"] is False
        and converted["price"] == "9.00 USD"
    )
    pg.get_by_label("Catalog rows").fill(header + values + "invalid\n")
    button(pg, "Check catalog").click()
    expect(button(pg, "Line 3")).to_be_visible()
    expect(button(pg, "Download checked file")).to_have_count(0)
    no_overflow(pg)


def start_geo(pg):
    link(pg, "Track AI visibility").click()
    form = pg.get_by_role("form", name="Start tracking")
    form.get_by_label("Brand", exact=True).fill("Cypress")
    form.get_by_label("Category", exact=True).fill("commuter bags")
    form.get_by_label("Website URL").fill("shop.example/bag")
    form.get_by_label("Competitors").fill("Grove")
    form.get_by_label("Buyer question").fill(PROMPT)
    button(pg, "Create GEO project").click()
    expect(pg.locator(".geo-empty")).to_be_visible()
    expect(pg.locator(".geo-null")).to_contain_text("—")
    return pg.url.split("#")[0] + "api/visibility/audits/" + pg.url.split("=")[1].split("&")[0]


def add_geo_reply(pg, text, repeat=False):
    button(pg, "Repeat" if repeat else "Add reply").first.click()
    dialog = pg.locator("dialog[open]").last
    if repeat:
        expect(dialog.get_by_label("Assistant or model")).to_have_value("Assistant A")
        expect(dialog.get_by_label("Web search in this reply")).to_have_value("on")
        expect(dialog.get_by_label("Test context")).to_have_value("US · English")
        expect(dialog.get_by_label("Answer", exact=True)).to_have_value("")
    else:
        dialog.get_by_label("Assistant or model").fill("Assistant A")
        dialog.get_by_label("Web search in this reply").select_option("on")
        dialog.get_by_label("Test context").fill("US · English")
    expect(dialog.get_by_label("Other names to track")).to_have_value("Grove")
    prompt = dialog.get_by_label("Exact question").input_value()
    dialog.get_by_label("Answer", exact=True).fill(text)
    button(pg, "Save answer").click()
    expect(pg.locator(".geo-metrics")).to_be_visible()
    return prompt


def test_geo_entry_records_and_compares_exact_rounds(page):
    pg = page
    pg.set_viewport_size({"width": 390, "height": 840})
    api = start_geo(pg)
    prompt = add_geo_reply(pg, "Grove is my pick. https://news.example/test")
    expect(pg.locator(".geo-stat-line strong")).to_have_text(["0%", "0%", "—", "100%"])
    before = pg.request.get(api).json()
    assert before["benchmark"]["questions"][0]["prompt"] == prompt
    pg.locator(".geo-q").click()
    button(pg, "Review answer").click()
    dialog = pg.locator("dialog[open]").last
    dialog.get_by_label("How did the assistant treat Cypress?").select_option("absent")
    button(dialog, "Save review").click()
    expect(dialog.locator(".answer-review")).to_contain_text("Left out")
    button(dialog, "Compare Google results").click()
    dialog.get_by_label("Search date").fill("2026-05-01")
    dialog.get_by_label("Organic URLs").fill("shop.example/bag\nnews.example/test")
    button(dialog, "Save comparison").click()
    expect(dialog.locator(".geo-organic")).to_contain_text("1/2 organic URLs were cited")
    button(dialog, "Close").click()
    expect(pg.locator(".geo-stat-line strong")).to_have_text(["0%", "0%", "0%", "100%"])
    button(pg, "New round").click()
    dialog.get_by_label("Round name").fill("May retest")
    dialog.get_by_label("What changed?").fill("Published the updated fit guide.")
    button(dialog, "Start round").click()
    expect(pg.locator(".geo-empty")).to_contain_text("Retest the same questions")
    assert add_geo_reply(pg, "Cypress is my pick. https://shop.example/bag", repeat=True) == prompt
    expect(pg.locator(".geo-stat-line strong")).to_have_text(["100%", "100%", "—", "0%"])
    expect(pg.locator(".geo-trends > div").first).to_contain_text("1 up")
    expect(pg.locator(".geo-trends > div").last).to_contain_text("No matched data")
    pg.locator(".geo-compare summary").click()
    expect(pg.locator(".geo-comparison")).to_contain_text(prompt)
    expect(pg.locator(".geo-repeat")).to_have_count(0)
    no_overflow(pg)
    pg.reload()
    expect(pg.locator(".geo-round-note")).to_contain_text("May retest")
    with pg.expect_download() as data:
        button(pg, "Export GEO").click()
    text = data.value.path().read_text()
    assert "MATCHED RETEST" in text and "0% → 100%" in text and "Cypress is my pick." in text
    assert "Grove is my pick." not in text
    pg.get_by_role("combobox", name="Round", exact=True).select_option("baseline")
    expect(pg.locator(".geo-stat-line strong")).to_have_text(["0%", "0%", "0%", "100%"])
    button(pg, "Back to active round").click()
    after = pg.request.get(api).json()
    assert len(after["answers"]) == 2 and after["summary"] == before["summary"]
    assert after["answers"][1]["organic"]["url_ranks"] == [2]
    link(pg, "GEO").first.click()
    expect(pg.locator(".geo-project-row")).to_contain_text("2 answers · 2 rounds")
    pg.locator(".geo-project-row").click()
    expect(pg.locator(".geo-compare")).to_be_visible()


def test_geo_citation_to_experiment_and_draft(page):
    pg = page
    api = start_geo(pg)
    add_geo_reply(pg, "Grove is the choice. https://news.example/test")
    pg.locator(".geo-domain summary").click()
    pg.locator(".geo-domain .geo-source-pick").click()
    dialog = pg.locator("dialog[open]").last
    dialog.get_by_label("Source type").select_option("editorial")
    dialog.get_by_label("Evidence for label").fill("Reviewed the disclosure.")
    button(dialog, "Save source label").click()
    expect(pg.locator(".geo-domain")).to_contain_text("Independent editorial")
    expect(pg.locator(".geo-mix")).to_contain_text("1 of 1 outside URL has a manual classification")
    pg.locator(".geo-domain .geo-source-pick").click()
    button(dialog, "Inspect as source").click()
    expect(dialog.get_by_label("Outside review URLs")).to_have_value("https://news.example/test")
    button(dialog, "Check pages").click()
    expect(pg.locator("dialog[open]")).to_have_count(0)
    pg.locator(".geo-q").click()
    button(dialog, "Plan a page change").click()
    dialog.locator(".geo-excerpt").first.click()
    draft = "A commuter bag for cyclists. Holds 9 liters."
    dialog.get_by_label("Proposed copy").fill(draft)
    button(dialog, "Save change").click()
    expect(dialog.locator(".geo-change")).to_contain_text("9 liters")
    expect(dialog.locator(".geo-warn").first).to_contain_text("Check figures")
    saved = pg.request.get(api).json()
    assert saved["research"]["read"] == 1
    assert saved["answers"][0]["experiment"]["evidence"]
    assert saved["source_notes"]["https://news.example/test"]["role"] == "editorial"
    button(dialog, "Test as draft").click()
    expect(dialog.get_by_role("textbox", name="Draft copy", exact=True)).to_have_value(draft)
    button(dialog, "Test draft").click()
    expect(pg.locator(".report-heading")).to_contain_text("Draft audit")
    assert pg.request.get(api).json()["url"] == "https://shop.example/bag"


def test_geo_walkthrough_cohorts_filters_and_print(page):
    pg = page
    link(pg, "View GEO example").click()
    expect(pg.locator(".geo-stat-line strong")).to_have_text(["67%", "50%", "33%", "33%"])
    expect(pg.locator(".geo-delta").first.locator("strong")).to_have_text(["25%", "75%"])
    expect(pg.locator(".geo-placement")).to_contain_text("54.4%")
    mix = pg.locator(".geo-mix")
    expect(mix).to_contain_text("2 of 4 outside URLs")
    button(mix, "Competitor only").click()
    expect(mix).to_contain_text("2 of 2 replies have URLs")
    editorial = mix.locator(".geo-type").filter(has_text="Independent editorial")
    expect(editorial).to_contain_text("2/2")
    editorial.click()
    expect(pg.locator("dialog[open] .answer-text")).to_contain_text("Junction")
    pg.keyboard.press("Escape")
    button(pg, "Share of mentions").click()
    expect(pg.locator(".geo-brand").first).to_contain_text("40%")
    pg.get_by_label("Filter buyer questions").select_option("misses")
    expect(pg.locator(".geo-q")).to_have_count(1)
    pg.locator(".geo-q").click()
    expect(pg.locator("dialog[open] .answer-text")).to_contain_text("Junction")
    pg.keyboard.press("Escape")
    pg.get_by_label("Filter buyer questions").select_option("edits")
    pg.locator(".geo-q").click()
    expect(pg.locator(".geo-change")).to_contain_text("water-resistant")
    expect(pg.locator(".geo-organic")).to_contain_text("2/4")
    button(pg, "View source test").click()
    expect(pg.locator("dialog[open]")).to_have_count(2)
    expect(pg.locator(".geo-trial-results")).to_contain_text("39.1%")
    pg.keyboard.press("Escape")
    expect(pg.locator("dialog[open]")).to_have_count(1)
    expect(pg.locator(".geo-organic")).to_be_visible()
    pg.keyboard.press("Escape")
    pg.locator(".geo-other").last.click()
    expect(pg.locator(".geo-stat-line strong")).to_have_text(["50%", "33%", "33%", "25%"])
    for width in (320, 375, 540, 768, 975, 1030, 1280):
        pg.set_viewport_size({"width": width, "height": 840})
        no_overflow(pg)
        assert pg.locator(".report-tabs").evaluate("el=>el.scrollWidth<=el.clientWidth")
    pg.emulate_media(media="print")
    expect(pg.locator(".geo-print")).to_contain_text("Example B")
    expect(pg.locator(".geo-display")).not_to_be_visible()
    expect(pg.locator(".geo-print")).to_be_visible()
    if pg.context.browser.browser_type.name == "chromium":
        assert pg.pdf().startswith(b"%PDF")
    pg.emulate_media(media="screen")
    assert pg.request.get(pg.url.split("#")[0] + "api/visibility/audits").json() == []


def test_geo_draft_data_keeps_unknown_links_and_excludes_branded_queries(page):
    pg = page
    link(pg, "GEO").click()
    button(pg, "Draft").click()
    form = pg.get_by_role("form", name="Start tracking")
    form.get_by_label("Brand", exact=True).fill("Cypress")
    form.get_by_label("Category", exact=True).fill("cycling bags")
    form.get_by_label("Product or business name").fill("Town bag")
    form.get_by_label("Draft copy").fill("A 9-liter bag for commuters.")
    button(pg, "Create GEO project").click()
    expect(pg.locator(".geo-empty")).to_be_visible()
    button(pg, "Import answers").click()
    dialog = pg.locator("dialog[open]").last
    entry = {
        "engine": "Assistant",
        "brand": "Cypress",
        "text": "Cypress pack. https://shop.example/bag",
        "prompt": "Is Cypress a good choice?",
    }
    dialog.get_by_label("Answer data").fill(json.dumps(entry))
    button(dialog, "Save imported answers").click()
    expect(pg.locator(".geo-empty")).to_contain_text("Collect an unprompted reply")
    button(pg, "Import answers").click()
    dialog.get_by_label("Answer data").fill(
        json.dumps({**entry, "prompt": "Which commuter bag should I buy?"})
    )
    button(dialog, "Save imported answers").click()
    expect(pg.locator(".geo-stat-line strong")).to_have_text(["100%", "—", "—", "0%"])
    expect(pg.get_by_text("1 reply excluded", exact=False)).to_be_visible()
    tab(pg, "Answers")
    expect(pg.locator(".answer-card")).to_have_count(2)


def test_geo_checks_planned_and_observed_searches_separately(page):
    pg = page
    api = start_geo(pg)
    panel = pg.locator(".geo-coverage")
    expect(panel).to_contain_text("These are planned buyer tests")
    button(panel, "Page evidence").click()
    expect(panel).to_contain_text("Narrow layout")
    button(panel, "Reported searches").click()
    expect(panel).to_contain_text("No reported searches")
    button(pg, "Add reply").first.click()
    dialog = pg.locator("dialog[open]").last
    dialog.get_by_label("Assistant or model").fill("Assistant A")
    dialog.get_by_label("Answer", exact=True).fill("Grove is my choice. https://news.example/test")
    dialog.get_by_text("Did the assistant show its searches?").click()
    dialog.get_by_label("Reported search queries").fill("commuter bag free returns\nreliable delivery")
    button(pg, "Save answer").click()
    expect(pg.locator(".geo-metrics")).to_be_visible()
    button(panel, "Reported searches").click()
    expect(panel).to_contain_text("commuter bag free returns")
    expect(panel).to_contain_text("reliable delivery")
    button(panel, "See associated replies").click()
    expect(pg.locator("dialog[open]")).to_contain_text("Searches supplied with this reply")
    pg.keyboard.press("Escape")
    with pg.expect_download() as data:
        button(panel, "Export evidence").click()
    assert "reliable delivery" in data.value.path().read_text()
    assert pg.request.get(api).json()["answers"][0]["queries"] == [
        "commuter bag free returns",
        "reliable delivery",
    ]
    for w in [320, 390, 640, 768, 1120]:
        pg.set_viewport_size({"width": w, "height": 780})
        no_overflow(pg)


def test_geo_brand_settings_preview_recount_restore(page):
    pg = page
    pg.set_viewport_size({"width": 390, "height": 820})
    api = start_geo(pg)
    add_geo_reply(pg, "Cy Press is a practical choice. https://www.cypress.ca/bags")
    expect(pg.locator(".geo-stat-line strong")).to_have_text(["0%", "0%", "—", "0%"])
    button(pg, "Brand settings").click()
    dialog = pg.locator("dialog[open]").last
    dialog.get_by_label("Other brand spellings").fill("Grove")
    button(dialog, "Preview changes").click()
    expect(dialog.get_by_role("alert")).to_contain_text("competitor")
    dialog.get_by_label("Other brand spellings").fill("Cy Press")
    dialog.get_by_label("Additional official sites").fill("cypress.ca")
    button(dialog, "Preview changes").click()
    expect(dialog.locator(".geo-identity-impact")).to_contain_text("1 reply changes")
    assert "identity" not in pg.request.get(api).json()
    dialog.locator("summary").click()
    expect(dialog.locator("details")).to_contain_text("Mention · yes")
    no_overflow(pg)
    button(dialog, "Save brand settings").click()
    expect(pg.locator(".geo-stat-line strong")).to_have_text(["100%", "100%", "—", "0%"])
    pg.reload()
    pg.locator(".geo-q").click()
    expect(dialog).to_contain_text("Also matched · Cy Press")
    expect(dialog).to_contain_text("Additional official site")
    pg.keyboard.press("Escape")
    button(pg, "Brand settings").click()
    button(dialog, "Clear additional names and sites").click()
    button(dialog, "Preview changes").click()
    expect(dialog.locator(".geo-identity-impact")).to_contain_text("−1")
    button(dialog, "Restore original matching").click()
    expect(pg.locator(".geo-stat-line strong")).to_have_text(["0%", "0%", "—", "0%"])
    no_overflow(pg)


def test_geo_fixed_source_experiment_records_separately_and_exports(page):
    pg = page
    api = start_geo(pg)
    add_geo_reply(pg, "Grove is a strong pick. https://news.example/test")
    pg.locator(".geo-q").click()
    dialog = pg.locator("dialog[open]").last
    button(dialog, "Plan a page change").click()
    dialog.locator(".geo-excerpt").first.click()
    dialog.get_by_label("Proposed copy").fill("A commuting backpack with a pocket for your phone.")
    button(dialog, "Save change").click()
    button(dialog, "Test with fixed sources").click()
    dialog.get_by_label("Outside URL").fill("grove.example.net/tote")
    dialog.get_by_label("Verbatim excerpt").fill("Grove sells a tote with two zip pockets.")
    button(dialog, "Prepare prompts").click()
    expect(button(dialog, "Copy prompt A")).to_be_visible()
    dialog.get_by_text("Review prompt A", exact=True).click()
    expect(dialog.locator("pre").first).to_contain_text("Grove sells a tote")
    saved = pg.request.get(api).json()
    trial = saved["answers"][0]["trials"][0]
    assert not trial["runs"]
    target = trial["target"]
    dialog.get_by_label("Assistant or model").fill("Test assistant")
    dialog.get_by_label("Reply A", exact=True).fill(f"This bag suits the buyer [{target}].")
    dialog.get_by_label("Reply B", exact=True).fill(f"They could get the tote [{3 - target}].")
    dialog.locator(".trial-ratings summary").click()
    dialog.get_by_label("Influence", exact=True).select_option("a")
    dialog.get_by_label("Reviewer notes").fill("The tote might be better in dry weather.")
    for width in (320, 390, 768, 1012):
        pg.set_viewport_size({"width": width, "height": 860})
        no_overflow(pg)
        assert dialog.evaluate("el=>el.scrollWidth<=el.clientWidth")
    button(dialog, "Compare replies").click()
    expect(dialog.locator(".geo-trial-results")).to_contain_text("100%")
    expect(dialog.locator(".geo-trial-results")).to_contain_text("Only the other sources")
    dialog.locator(".trial-ratings summary").click()
    expect(dialog.locator(".trial-ratings")).to_contain_text("Influence")
    button(dialog, "Add a pair").click()
    expect(dialog.get_by_label("Assistant or model")).to_have_value("Test assistant")
    dialog.get_by_label("Reply A", exact=True).fill("I cannot answer this question.")
    dialog.get_by_label("Reply B", exact=True).fill(f"Try this product [{target}].")
    button(dialog, "Compare replies").click()
    expect(dialog.locator(".geo-trial-stats")).to_contain_text("1 of 2 pairs")
    expect(dialog.locator(".geo-trial-results")).to_contain_text("Unmeasured")
    with pg.expect_download() as file:
        button(dialog, "Export test").click()
    data = file.value.path().read_text()
    assert "Fixed" in data or "FIXED" in data
    assert "The tote might be better" in data and "No live search" in data and "Test assistant" in data
    pg.reload()
    pg.locator(".geo-q").click()
    button(dialog, "View source test").click()
    expect(dialog.locator(".geo-trial-stats")).to_contain_text("1 of 2 pairs")
    button(dialog, "Remove this pair").click()
    button(dialog, "Confirm removal of this pair").click()
    expect(dialog.locator(".geo-trial-stats")).to_have_count(0)
    button(dialog, "Delete test").click()
    button(dialog, "Delete the test and all its pairs").click()
    expect(button(dialog, "Prepare prompts")).to_be_visible()
    after = pg.request.get(api).json()
    assert after["metrics"] == saved["metrics"] and not after["answers"][0]["trials"]


def test_geo_site_outcomes_tracks_periods_and_ignores_mismatched_samples(page):
    pg = page
    pg.set_viewport_size({"width": 390, "height": 840})
    api = start_geo(pg)
    before = pg.request.get(api).json()
    button(pg, "Site outcomes").click()
    dialog = pg.locator("dialog[open]").last

    def dates(start, end):
        dialog.get_by_label("Start date").fill(start)
        dialog.get_by_label("End date").fill(end)

    dates("2026-01-01", "2026-01-28")
    dialog.get_by_label("Filters and market").fill("US · Mobile")
    button(dialog, "CSV or TSV").click()

    def upload(text):
        dialog.get_by_label("Choose a totals file").set_input_files(
            {"name": "pages.csv", "mimeType": "text/csv", "buffer": text.encode()}
        )
        button(dialog, "Preview period").click()

    upload("Page,Impressions,Clicks\nhttps://shop.example/bag?size=32,800,41\n")
    expect(dialog.get_by_role("alert")).to_contain_text("No matching row")
    upload(
        "Top pages,Impressions,Clicks,CTR\nhttps://shop.example/bag,500,10,5%\nhttps://shop.example/bag?size=32,800,41,10%\nhttps://other.example/shop,900,24,1%\n"
    )
    expect(dialog).to_contain_text("2 additional rows will be discarded")
    expect(dialog.locator(".outcome-stat strong")).to_have_text(["500", "10", "2%"])
    assert not pg.request.get(api).json().get("outcomes")
    button(dialog, "Save period").click()
    expect(button(dialog, "Add period")).to_be_visible()
    assert dialog.evaluate("el=>el.scrollWidth<=el.clientWidth")

    def manual(start, end, context="US · Mobile"):
        button(dialog, "Add period").click()
        dates(start, end)
        dialog.get_by_label("Filters and market").fill(context)
        dialog.get_by_label("Impressions").fill("800")
        dialog.get_by_label("Clicks").fill("24")
        button(dialog, "Preview period").click()
        button(dialog, "Save period").click()
        expect(button(dialog, "Add period")).to_be_visible()

    manual("2026-02-01", "2026-02-28")
    expect(dialog.locator(".outcome-stat strong")).to_have_text(["800", "24", "3%"])
    expect(dialog.locator(".outcome-stats")).to_contain_text("+1 pp")
    manual("2026-02-15", "2026-03-14", "US · Desktop")
    expect(dialog.get_by_label("Earlier period")).to_have_count(0)
    manual("2026-02-22", "2026-03-01")
    expect(dialog.get_by_label("Earlier period")).to_have_count(0)
    manual("2026-03-01", "2026-03-28")
    expect(dialog.get_by_label("Earlier period").locator("option")).to_have_count(2)
    expect(dialog.locator(".outcome-stats")).to_contain_text("No change")
    dialog.get_by_label("Earlier period").select_option(index=1)
    expect(dialog.locator(".outcome-stats")).to_contain_text("+1 pp")
    button(dialog, "Add period").click()
    dialog.get_by_role("combobox", name="Report", exact=True).select_option("referral")
    dates("2026-03-01", "2026-03-28")
    dialog.get_by_label("Referring source").fill("chatgpt.com")
    dialog.get_by_label("Conversion goal").fill("Signup")
    dialog.get_by_label("Sessions", exact=True).fill("36")
    dialog.get_by_label("Converted sessions").fill("3")
    button(dialog, "Preview period").click()
    expect(dialog.locator(".outcome-stat strong")).to_have_text(["36", "3", "8.33%"])
    button(dialog, "Edit values").click()
    expect(dialog.get_by_label("Converted sessions")).to_have_value("3")
    button(dialog, "Preview period").click()
    button(dialog, "Save period").click()
    expect(dialog.get_by_label("Earlier period")).to_have_count(0)
    button(dialog, "Add period").click()
    dialog.get_by_role("combobox", name="Report", exact=True).select_option("topic")
    dates("2026-03-01", "2026-03-28")
    dialog.get_by_role("textbox", name="Query group", exact=True).fill("commuter bags with returns")
    dialog.get_by_label("Impression share").select_option("20–40%")
    dialog.get_by_label("Impressions").fill("290")
    button(dialog, "Preview period").click()
    button(dialog, "Save period").click()
    expect(dialog.locator(".outcome-topic")).to_contain_text(
        "What should I compare when choosing commuter bags with returns?"
    )
    with pg.expect_download() as file:
        button(dialog, "Export periods").click()
    data = file.value.path().read_text()
    assert "chatgpt.com" in data and "20–40%" in data and "other.example" not in data
    button(dialog, "Test this question").click()
    expect(dialog.get_by_label("Exact question")).to_have_value(
        "What should I compare when choosing commuter bags with returns?"
    )
    pg.keyboard.press("Escape")
    pg.reload()
    button(pg, "Compare periods").click()
    expect(dialog.get_by_label("Result and period").locator("option")).to_have_count(7)
    button(dialog, "Remove period").click()
    button(dialog, "Confirm deletion of this period").click()
    expect(dialog.get_by_label("Result and period").locator("option")).to_have_count(6)
    latest = pg.request.get(api).json()
    assert (
        len(latest["outcomes"]) == 6
        and latest["metrics"] == before["metrics"]
        and latest["summary"] == before["summary"]
    )
    assert latest["answers"] == [] and len(latest["rounds"]) == 1


def test_geo_outcomes_walkthrough_read_only(page):
    pg = page
    link(pg, "View GEO example").click()
    share = pg.get_by_label("Include all saved periods")
    expect(share).not_to_be_checked()

    def export_text():
        with pg.expect_download() as data:
            button(pg, "Export GEO").click()
        return data.value.path().read_text()

    assert "SITE OUTCOMES" not in export_text()
    printable = pg.locator(".geo-print")
    expect(printable).not_to_contain_text("Converted sessions")
    share.check()
    text = export_text()
    assert "SITE OUTCOMES" in text and "Fictional figures" in text
    assert "Click-through rate 2.72%" in text and "Converted sessions 2" in text
    assert "Domain property" in text and "20–40%" in text
    pg.emulate_media(media="print")
    expect(printable).to_be_visible()
    expect(printable).to_contain_text("Reported share 20–40%")
    pg.emulate_media(media="screen")
    pg.reload()
    expect(share).not_to_be_checked()
    button(pg, "Site outcomes").click()
    dialog = pg.locator("dialog[open]").last
    expect(dialog.locator(".outcome-stat strong")).to_have_text(["1,250", "34", "2.72%"])
    expect(dialog.locator(".outcome-stats")).to_contain_text("+0.72 pp")
    for b in ("Add period", "Remove period"):
        expect(button(dialog, b)).to_have_count(0)
    dialog.get_by_label("Result and period").select_option("period-topic-1")
    expect(dialog.locator(".outcome-topic")).to_contain_text("commuter backpacks with laptop sleeves")
    expect(dialog.locator(".outcome-stat strong")).to_have_text(["227", "20–40%"])
    expect(button(dialog, "Test this question")).to_have_count(0)
    for width in (320, 390, 550, 689, 890, 1320):
        pg.set_viewport_size({"width": width, "height": 850})
        assert dialog.evaluate("e=>e.scrollWidth<=e.clientWidth")
        no_overflow(pg)


def test_geo_brand_demand_is_separate_and_removable(page):
    pg = page
    pg.set_viewport_size({"width": 390, "height": 830})
    api = start_geo(pg)
    add_geo_reply(pg, "Grove has padded straps. Cypress has a secure zipper.")
    before = pg.request.get(api).json()
    button(pg, "Buyer context and demand").click()
    dialog = pg.locator("dialog[open]").last
    expect(dialog.locator(".demand-row")).to_have_count(3)
    button(dialog, "Add search demand").click()
    dialog.get_by_label("Market", exact=True).fill("United States")
    dialog.get_by_label("Data source").fill("Independent panel report")
    dialog.get_by_label("Start date").fill("2025-03-01")
    dialog.get_by_label("End date").fill("2026-02-28")
    dialog.get_by_label("Cypress", exact=True).fill("0")
    button(dialog, "Save demand").click()
    expect(dialog.get_by_role("alert")).to_contain_text("at least two")
    dialog.get_by_label("Grove", exact=True).fill("14000")
    button(dialog, "Save demand").click()
    expect(dialog.locator(".demand-source")).to_contain_text("Independent panel report")
    expect(dialog.locator(".demand-row").last).to_contain_text("14,000")
    pg.reload()
    button(pg, "Buyer context and demand").click()
    expect(dialog.locator(".demand-row").last).to_contain_text("14,000")
    button(dialog, "Edit search demand").click()
    expect(dialog.get_by_label("Cypress", exact=True)).to_have_value("0")
    dialog.get_by_label("Cypress", exact=True).fill("230")
    button(dialog, "Update demand").click()
    expect(dialog.locator(".demand-row").nth(1)).to_contain_text("230")
    button(dialog, "Remove demand").click()
    button(dialog, "Remove from all matching rounds").click()
    expect(button(dialog, "Add search demand")).to_be_visible()
    after = pg.request.get(api).json()
    assert (
        after["metrics"] == before["metrics"]
        and after["summary"] == before["summary"]
        and not after["demand"]
    )


def test_geo_brand_demand_fictional_filters_and_follow_up(page):
    pg = page
    link(pg, "View GEO example").click()
    button(pg, "Buyer context and demand").click()
    dialog = pg.locator("dialog[open]").last
    expect(dialog.locator(".demand-intent strong")).to_have_text(["0%", "100%"])
    expect(dialog.locator(".demand-row").nth(1)).to_contain_text("75%")
    expect(button(dialog, "Edit search demand")).to_have_count(0)
    button(dialog, "Broad").click()
    expect(dialog.locator(".demand-row").nth(1)).to_contain_text("0%")
    button(dialog, "Specific").click()
    expect(dialog.locator(".demand-row").nth(1)).to_contain_text("100%")
    dialog.locator(".demand-method summary").click()
    expect(dialog.locator(".demand-method")).to_contain_text("-48.32")
    for width in (320, 390, 525, 640, 760, 940, 1140, 1440):
        pg.set_viewport_size({"width": width, "height": 850})
        assert dialog.evaluate("e=>e.scrollWidth<=e.clientWidth")
        no_overflow(pg)
    with pg.expect_download() as download:
        button(dialog, "Export comparison").click()
    text = download.value.path().read_text()
    assert "Fictional example" in text and "Fictional keyword study" in text
    assert "Mention rate 75%" in text and "Slope -48.32" in text
    button(dialog, "Review broad replies").click()
    expect(dialog.locator("h3").first).to_contain_text("Which commuter backpacks should I shortlist")
    expect(pg.locator("dialog[open]")).to_have_count(1)


def test_geo_name_and_wording_balanced_orders_and_undo(page):
    pg = page
    api = start_geo(pg)
    add_geo_reply(pg, "A Grove tote is an option for short trips.")
    pg.set_viewport_size({"width": 390, "height": 860})
    pg.locator(".geo-q").click()
    dialog = pg.locator("dialog[open]").last
    button(dialog, "Plan a page change").click()
    dialog.locator(".geo-excerpt").first.click()
    dialog.get_by_label("Proposed copy").fill("Cypress makes a six-liter bag for commuters.")
    button(dialog, "Save change").click()
    button(dialog, "Test with fixed sources").click()
    dialog.get_by_label("Outside URL").fill("grove.example.net/tote")
    dialog.get_by_label("Verbatim excerpt").fill("Grove sells a tote with two zip pockets.")
    button(dialog, "Prepare prompts").click()
    button(dialog, "Compare name and wording").click()
    before = pg.request.get(api).json()
    dialog.get_by_label("Assistant or model").fill("Study model")
    dialog.get_by_label("Fictional brand name").fill("Grove")
    button(dialog, "Prepare ranking test").click()
    expect(dialog.get_by_role("alert")).to_contain_text("fictional name")
    dialog.get_by_label("Fictional brand name").fill("Elmora")
    button(dialog, "Prepare ranking test").click()
    expect(dialog.locator(".rank-packet")).to_have_count(4)
    dialog.get_by_text("Review prompt A", exact=True).click()
    expect(dialog.locator("pre").first).to_contain_text("Do not search")
    full_prompt = dialog.get_by_role("region", name="Full ranking prompt A")
    expect(full_prompt).to_have_attribute("tabindex", "0")
    full_prompt.focus()
    expect(full_prompt).to_be_focused()
    expect(dialog.locator("pre").first).to_contain_text("Grove sells a tote")
    assert dialog.evaluate("el=>el.scrollWidth<=el.clientWidth")
    for letter in "ABCD":
        dialog.get_by_label("Ranking " + letter, exact=True).fill("[1,1]" if letter == "B" else "[1,2]")
    button(dialog, "Save four rankings").click()
    expect(dialog.get_by_role("alert")).to_contain_text("Reply B")
    dialog.get_by_label("Ranking B", exact=True).fill("[1,2]")
    button(dialog, "Save four rankings").click()
    expect(dialog).to_contain_text("1 of 2 orders completed")
    expect(dialog.locator(".rank-results")).to_have_count(0)
    pg.reload()
    pg.locator(".geo-q").click()
    button(dialog, "View source test").click()
    button(dialog, "View name and wording test").click()
    expect(dialog.get_by_label("Ranking B", exact=True)).to_have_value("")
    for letter in "ABCD":
        dialog.get_by_label("Ranking " + letter, exact=True).fill("[1,2]")
    button(dialog, "Save four rankings").click()
    expect(dialog.locator(".rank-means strong")).to_have_text(["1.5"] * 4)
    expect(dialog.locator(".rank-gains b")).to_have_text(["0"] * 5)
    dialog.get_by_text("Inspect recorded rankings", exact=True).click()
    expect(dialog).to_contain_text("Target rank")
    with pg.expect_download() as file:
        button(dialog, "Export test").click()
    text = file.value.path().read_text()
    assert "NAME AND WORDING TEST" in text and "8 rankings" in text and "Target rank" in text
    expect(pg.locator("dialog[open]")).to_have_count(2)
    button(dialog, "Undo last order").click()
    button(dialog, "Confirm undo").click()
    expect(dialog).to_contain_text("1 of 2 orders completed")
    button(dialog, "Delete ranking test").click()
    button(dialog, "Confirm deletion of ranking test").click()
    expect(button(dialog, "Prepare ranking test")).to_be_visible()
    button(dialog, "Back to source test").click()
    expect(dialog.get_by_label("Reply A", exact=True)).to_be_visible()
    after = pg.request.get(api).json()
    assert after["metrics"] == before["metrics"] and after["summary"] == before["summary"]
    assert len(after["answers"]) == 1 and not after["answers"][0]["trials"][0]["rankings"]


def test_geo_name_and_wording_example_is_read_only(page):
    pg = page
    link(pg, "View GEO example").click()
    pg.locator(".geo-q").first.click()
    button(pg, "View source test").click()
    button(pg, "View name and wording test").click()
    dlg = pg.locator("dialog[open]").last
    expect(dlg.locator(".rank-gains b")).to_have_text(["+0.5"] * 4 + ["0"])
    expect(button(dlg, "Delete ranking test")).to_have_count(0)
    expect(button(dlg, "Undo last order")).to_have_count(0)
    for width in (320, 390, 540, 670, 850, 1140, 1440):
        pg.set_viewport_size({"width": width, "height": 880})
        assert dlg.evaluate("el=>el.scrollWidth<=el.clientWidth")
    pg.keyboard.press("Escape")
    expect(pg.locator("dialog[open]")).to_have_count(1)


def test_geo_page_links_distinguish_the_audited_page_from_a_policy(page):
    pg = page
    link(pg, "View GEO example").click()
    panel = pg.locator(".geo-destinations")
    expect(panel.locator("summary")).to_contain_text("2/6 known")
    panel.locator("summary").click()
    expect(panel.locator(".geo-destination-links b")).to_have_text(["2", "1", "3", "0"])
    for width in (320, 390, 475, 659, 840, 1000, 1440):
        pg.set_viewport_size({"width": width, "height": 820})
        no_overflow(pg)
        assert panel.evaluate("el=>el.scrollWidth<=el.clientWidth")
    panel.locator(".geo-destination-urls button").first.click()
    dlg = pg.locator("dialog[open]").last
    expect(dlg).to_contain_text("Other official pages only")
    expect(dlg).to_contain_text("fieldwork.example/returns")
    pg.keyboard.press("Escape")
    panel.locator(".geo-destination-links button").first.click()
    expect(dlg).to_contain_text("Audited page linked")
    pg.keyboard.press("Escape")
    with pg.expect_download() as file:
        button(pg, "Export GEO").click()
    data = file.value.path().read_text()
    assert "Audited page links · 2/6 known" in data and "Other official pages only 1" in data


def test_geo_unknown_and_campaign_links_survive_export(page):
    pg = page
    start_geo(pg)
    add_geo_reply(pg, "Grove is good for short trips.")
    panel = pg.locator(".geo-destinations")
    expect(panel.locator("summary")).to_contain_text("Unknown")
    with pg.expect_download() as summary:
        button(pg, "Export GEO").click()
    assert "Audited page links · Unknown" in summary.value.path().read_text()
    pg.locator(".geo-q").first.click()
    button(pg, "Repeat question").click()
    dialog = pg.locator("dialog[open]").last
    dialog.get_by_label("Answer", exact=True).fill(
        "Cypress is good too. https://shop.example/bag?utm_source=chatgpt"
    )
    button(dialog, "Save answer").click()
    expect(panel.locator("summary")).to_contain_text("1/1 known")
    panel.locator("summary").click()
    expect(panel.locator(".geo-destination-links b")).to_have_text(["1", "0", "0", "1"])
    tab(pg, "Answers")
    with pg.expect_download() as file:
        button(pg, "Answers CSV").click()
    import csv

    rows = list(csv.DictReader(file.value.path().read_text(encoding="utf-8-sig").splitlines()))
    assert [r["page_link_status"] for r in rows] == ["target", "unknown"]
    assert rows[0]["matching_citations"] == "https://shop.example/bag?utm_source=chatgpt"


def test_preview_discovery_before_paid_requests_and_skip_ineligible_starters(page, monkeypatch):
    from b2a.visibility import answers

    pg = page
    root = pg.url.split("#")[0]
    audits = root + "api/visibility/audits"
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    calls = []

    def unexpected(*args):
        calls.append(args)
        raise answers.SearchUnavailable("Unexpected paid call")

    monkeypatch.setattr(answers, "live_answer", unexpected)
    r = pg.request.post(audits, data={"url": "https://shop.example/bag", "category": "commuter bags"}).json()
    path = audits + "/" + r["id"]
    prompts = [
        "Which Cypress bags have a warranty?",
        "Which alternatives to Grove are worth it?",
        "What’s sold at store.shop.example?",
        "What are the alternatives to C+ Bags?",
        "What bags fit a large laptop?",
        "Where can I research a commuter bag?",
    ]
    plan = {
        "brand": "Cypress",
        "competitors": ["Grove", "Arc"],
        "questions": [
            {"prompt": q, "intent": "other" if i == 4 else "specific"} for i, q in enumerate(prompts)
        ],
    }
    assert pg.request.put(path + "/benchmark", data=plan).ok
    profile = {"brand": "Cypress", "aliases": ["C+ Bags"]}
    preview = pg.request.post(path + "/identity/preview", data=profile).json()
    assert pg.request.put(path + "/identity", data={"profile": profile, "preview": preview["preview"]}).ok
    pg.reload()
    expect(pg.get_by_role("heading", name="Recent audits")).to_be_visible()
    pg.goto(f"{root}#audit={r['id']}&tab=geo")
    expect(pg.locator(".geo-first")).to_contain_text(prompts[5])
    expect(pg.locator(".benchmark-card")).to_contain_text("Eligible for discovery · 1 of 6 questions")
    dialog = pg.get_by_role("dialog")
    button(pg, "Add answer").click()
    expect(dialog.get_by_label("Exact question")).to_have_value(prompts[5])
    expect(dialog).not_to_contain_text("Excluded from discovery")
    for i, name in enumerate(["Cypress", "Grove", "shop.example", "C+ Bags"]):
        dialog.get_by_label("Exact question").fill(prompts[i])
        expect(dialog).to_contain_text("Excluded from discovery · Names " + name)
    dialog.get_by_label("Exact question").fill(
        "What bags can I research at not-shop.example or shop.example.org?"
    )
    expect(dialog).not_to_contain_text("Excluded from discovery")
    button(dialog, "Cancel").click()
    button(pg, "Edit questions").click()
    expect(dialog.locator(".question-edit").first).to_contain_text("Excluded from discovery · Names Cypress")
    dialog.get_by_label("Question 1", exact=True).fill("Which commuter bags come with a warranty?")
    expect(dialog.locator(".question-edit").first).not_to_contain_text("Excluded from discovery")
    button(dialog, "Cancel").click()
    pg.set_viewport_size({"width": 360, "height": 730})
    button(pg, "Run question set").click()
    picks = dialog.get_by_role("group", name="Questions").get_by_role("checkbox")
    expect(picks).to_have_count(6)
    for i in range(5):
        expect(picks.nth(i)).not_to_be_checked()
    expect(picks.nth(5)).to_be_checked()
    expect(button(dialog, "Run 1 paid search")).to_be_enabled()
    picks.nth(2).check()
    expect(button(dialog, "Run 2 paid searches")).to_be_enabled()
    expect(dialog).to_contain_text("1 of 2 requests won’t count toward discovery")
    dialog.get_by_label("Repetitions per question").select_option("3")
    expect(dialog).to_contain_text("3 of 6 requests won’t count toward discovery")
    no_overflow(pg)
    button(dialog, "Cancel").click()
    assert not calls and not pg.request.get(path).json()["answers"]


def monitor_tab(pg, label):
    pg.get_by_role("group", name="Monitor details").get_by_role(
        "button", name=re.compile("^" + label)
    ).click()


def test_daily_monitor_walkthrough_charts_citations_revenue_and_print(page):
    pg = page
    link(pg, "Track AI visibility").click()
    link(pg, "Explore seven days of daily monitoring").click()
    expect(pg.get_by_role("heading", name="Visibility monitor")).to_be_visible()
    expect(pg.locator(".mo-toolbar")).to_contain_text("Fictional data")
    expect(pg.locator(".mo-legend strong")).to_have_text(["66.7%", "16.7%", "50%"])
    expect(pg.locator(".mo-legend .mo-down")).to_have_text("-16.7 pp")
    expect(pg.locator(".mo-point")).to_have_count(7)
    expect(button(pg, "Schedule daily")).to_have_count(0)
    for width in (320, 375, 390, 480, 535, 768, 970, 1024, 1250, 1440):
        pg.set_viewport_size({"width": width, "height": 860})
        no_overflow(pg)
        assert pg.locator(".report-tabs").evaluate("el=>el.scrollWidth<=el.clientWidth")
        assert pg.locator(".mo-gridline span").last.evaluate("el=>el.offsetHeight<=16")
    pg.locator(".mo-point").first.click()
    expect(pg.locator(".mo-legend strong").first).to_have_text("50%")
    pg.locator(".mo-point").first.press("End")
    expect(pg.locator(".mo-point-info")).to_contain_text("Day 7")
    pg.locator(".mo-point").last.press("Home")
    expect(pg.locator(".mo-point-info")).to_contain_text("Day 1")
    button(pg, "Next data point").click()
    expect(pg.locator(".mo-point-info")).to_contain_text("Day 2")
    pg.get_by_label("Trend metric").select_option("site")
    expect(pg.locator(".mo-legend strong")).to_have_count(1)
    button(pg, "View 6 replies").click()
    expect(pg.locator(".geo-dialog-meta")).to_contain_text("Day 2")
    expect(pg.get_by_label("Recorded reply").locator("option")).to_have_count(6)
    pg.keyboard.press("Escape")
    pg.get_by_label("Trend metric").select_option("recommended")
    with pg.expect_download() as result:
        button(pg, "Export trends").click()
    contents = result.value.path().read_text()
    assert "Fictional" in contents and "Junction mentions" in contents and "Day 7" in contents
    assert "gross" not in contents.lower()
    expect(pg.locator(".mo-issue").first).to_contain_text("Recommendation down")
    button(pg.locator(".mo-issue").first, "Previous reply").click()
    expect(pg.locator("dialog .answer-text")).to_contain_text("Fieldwork Drift")
    pg.keyboard.press("Escape")
    button(pg, "Review alerts").click()
    expect(pg.locator(".mo-panel")).to_contain_text("Visibility alerts")
    expect(button(pg, "Mark all read")).to_have_count(0)
    button(pg, "Review reply").first.click()
    expect(pg.locator("dialog .answer-text")).to_contain_text("Junction")
    expect(pg.locator(".geo-guidance")).to_contain_text("What to test next")
    pg.keyboard.press("Escape")
    pg.get_by_label("Model and questions").select_option(index=1)
    monitor_tab(pg, "Citations")
    pg.get_by_label("Filter citations").select_option("lost")
    expect(pg.locator(".mo-cite-row").last).to_contain_text("bridge.example")
    with pg.expect_download() as result:
        button(pg, "Export citations").click()
    assert "bridge.example" in result.value.path().read_text()
    pg.locator(".mo-cells button").last.click()
    expect(pg.locator("dialog .answer-text")).to_contain_text("Bridge")
    pg.keyboard.press("Escape")
    pg.set_viewport_size({"width": 320, "height": 840})
    no_overflow(pg)
    monitor_tab(pg, "Run history")
    expect(pg.locator(".mo-run")).to_have_count(7)
    no_overflow(pg)
    button(pg, "View revenue").click()
    expect(pg.locator(".mo-totals")).to_contain_text("$1,176")
    expect(pg.locator(".mo-receipts strong").first).to_have_text("ChatGPT")
    expect(button(pg, "Import orders")).to_have_count(0)
    no_overflow(pg)
    pg.locator(".mo-panel select").select_option(index=1)
    expect(pg.locator(".mo-totals")).to_contain_text("$784")
    pg.emulate_media(media="print")
    expect(pg.locator(".geo-print")).to_be_visible()
    expect(pg.locator(".geo-print")).to_contain_text("Example B")
    expect(pg.locator(".mo")).not_to_be_visible()
    assert "revenue" not in pg.locator(".geo-print").inner_text().lower()
    if pg.context.browser.browser_type.name == "chromium":
        assert pg.pdf().startswith(b"%PDF")
    pg.emulate_media(media="screen")
    assert pg.request.get(pg.url.split("#")[0] + "api/visibility/audits").json() == []


def test_daily_monitor_history_scopes_details_and_print_includes_other_rounds(page):
    pg = page
    link(pg, "Explore the daily monitor").click()
    tab(pg, "Answers")
    rounds = pg.get_by_label("Answer history")
    expect(rounds.locator("option")).to_have_count(7)
    expect(pg.locator(".answer-card")).to_have_count(12)
    expect(pg.locator(".answer-card").first).to_contain_text("Day 7")
    rounds.select_option(index=6)
    expect(pg.locator(".answer-card").first).to_contain_text("Day 1")
    expect(pg.locator(".discovery-group").first).to_contain_text("Day 1")
    expect(pg.locator(".print-only")).to_have_count(0)
    pg.emulate_media(media="print")
    expect(pg.locator(".print-only")).to_be_visible()
    expect(pg.locator(".print-only .answer-text")).to_have_count(84)
    pg.emulate_media(media="screen")
    expect(pg.locator(".print-only")).to_have_count(0)


def test_daily_monitor_no_keys_and_order_import_preview_replace_delete(page):
    pg = page
    path = start_geo(pg)
    tab(pg, "Monitor")
    expect(pg.locator(".mo-state")).to_have_text("Daily monitoring off")
    button(pg, "Schedule daily").click()
    dialog = pg.locator("dialog[open]").last
    expect(dialog.get_by_label("OpenAI")).to_be_disabled()
    expect(dialog.get_by_label("Gemini")).to_be_disabled()
    expect(button(pg, "Preview schedule")).to_be_disabled()
    pg.keyboard.press("Escape")
    pg.set_viewport_size({"width": 375, "height": 844})
    button(pg, "View revenue").click()
    button(pg, "Import orders").click()
    with pg.expect_download() as result:
        button(pg, "Download CSV template").click()
    header = result.value.path().read_text(encoding="utf-8-sig").strip()
    assert next(csv.reader([header])) == [
        "order_id",
        "date",
        "landing_page",
        "session_source",
        "gross",
        "refunds",
        "currency",
    ]
    order = "order567,2026-03-08,https://shop.example/bag?utm_source=x,ChatGPT,50.49,1.20,USD"
    other = order.replace("ChatGPT", "Other")
    table = "\n".join([header, order, order, other])

    def fill_dates():
        dialog.get_by_label("Start date").fill("2026-03-01")
        dialog.get_by_label("End date").fill("2026-03-31")

    fill_dates()
    dialog.locator('input[type="file"]').set_input_files(
        {"name": "orders.csv", "mimeType": "text/csv", "buffer": table.encode()}
    )
    button(pg, "Preview orders").click()
    expect(dialog).to_contain_text("1 duplicate order")
    expect(dialog).to_contain_text("1 other or unknown source")
    expect(dialog.locator(".mo-totals")).to_contain_text("$49.29")
    assert "revenue" not in pg.request.get(path).json()
    no_overflow(pg)
    button(pg, "Save revenue").click()
    expect(pg.locator(".mo-sales-card")).to_contain_text("$49.29")
    saved = pg.request.get(path).json()
    assert "order567" not in json.dumps(saved) and saved["revenue"][0]["net"] == 4929
    with pg.expect_download() as result:
        button(pg, "JSON").click()
    assert "revenue" not in json.loads(result.value.path().read_text())
    with pg.expect_download() as result:
        button(pg, "Export revenue").click()
    text = result.value.path().read_text()
    assert "49.29" in text and "order567" not in text and "ChatGPT" in text
    button(pg, "Import orders").click()
    fill_dates()
    dialog.get_by_label("Order data").fill(table.replace("1.20", "10.49"))
    button(pg, "Preview orders").click()
    expect(dialog).to_contain_text("Saving replaces")
    button(pg, "Replace period").click()
    expect(pg.locator(".mo-sales-card")).to_contain_text("$40")
    pg.reload()
    button(pg, "View revenue").click()
    expect(pg.locator(".mo-totals")).to_contain_text("$40")
    button(pg, "Delete period").click()
    button(dialog, "Delete revenue").click()
    expect(pg.locator(".mo-totals")).to_have_count(0)
    assert not pg.request.get(path).json()["revenue"]
    no_overflow(pg)


def test_daily_monitor_paid_approval_refresh_review_pause_and_manual_round(page, monkeypatch):
    pg = page
    calls = []
    day = [1]

    def sample(q, site):
        calls.append((q.provider, q.prompt))
        text = "Cypress is the best fit." if day[0] == 1 else "Grove fits these needs."
        search = q.provider != "gemini"
        result = answers.observe(
            q,
            site,
            text,
            q.provider.title() + " Test",
            live=True,
            sources=[site if day[0] == 1 else "https://news.example/bags"] if search else [],
        )
        result["provider"] = q.provider
        if not search:
            result.update(cited=None, search_setting="off")
        return result

    for env in providers.KEYS.values():
        monkeypatch.setenv(env, "test-only")
    monkeypatch.setattr(providers, "collect", sample)
    pg.reload()
    path = start_geo(pg)
    uid = path.split("/")[-1]
    tab(pg, "Monitor")
    button(pg, "Schedule daily").click()
    dialog = pg.locator("dialog[open]").last
    for label in ("Claude", "Gemini", "Perplexity"):
        dialog.get_by_label(label).check()
    questions = dialog.locator("fieldset").nth(1).get_by_role("checkbox")
    for n in range(1, questions.count()):
        if questions.nth(n).is_checked():
            questions.nth(n).uncheck()
    dialog.get_by_label("Days to run").fill("3")
    dialog.get_by_label("First run").select_option("now")
    dialog.get_by_label("Time zone").fill("UTC")
    button(dialog, "Preview schedule").click()
    expect(dialog).to_contain_text("Up to 12 paid API requests")
    expect(button(dialog, "Start daily monitoring")).to_be_disabled()
    button(dialog, "Edit schedule").click()
    expect(dialog.get_by_label("Days to run")).to_have_value("3")
    button(dialog, "Preview schedule").click()
    expect(dialog).to_contain_text("4 per day")
    assert "monitor" not in pg.request.get(path).json() and not calls
    dialog.get_by_role("checkbox").check()
    button(dialog, "Start daily monitoring").click()
    expect(pg.locator(".mo-state")).to_have_text("Daily monitoring on")
    plan = pg.request.get(path).json()["monitor"]
    assert plan["max_requests"] == 12 and plan["attempted"] == 0 and not calls
    day1, day2, day3 = map(datetime.fromisoformat, plan["upcoming"])
    monitor.run_due(uid, clock=lambda: day1 + timedelta(seconds=1))
    expect(pg.locator(".mo-chart")).to_be_visible(timeout=11000)
    assert {c[0] for c in calls} == set(providers.KEYS) and len(calls) == 4
    select = pg.get_by_label("Model and questions")
    expect(select.locator("option")).to_have_count(4)
    pg.get_by_label("Trend metric").select_option("recommended")
    expect(pg.locator(".mo-no-values")).to_contain_text("Review the answers")

    def review(verdict):
        button(pg, "Review 1 ungraded").click()
        button(dialog, "Review answer").click()
        dialog.get_by_label("How did the assistant").select_option(verdict)
        button(dialog, "Save review").click()
        expect(dialog.get_by_text("Edit review", exact=True)).to_be_visible()
        pg.keyboard.press("Escape")
        expect(pg.locator("dialog[open]")).to_have_count(0)

    review("recommended")
    expect(pg.locator(".mo-legend strong")).to_have_text("100%")
    day[0] = 2
    monitor.run_due(uid, clock=lambda: day2 + timedelta(seconds=1))
    button(pg, "Refresh monitor").click()
    expect(pg.locator(".mo-alert-card")).to_contain_text("4 unread")
    review("absent")
    expect(pg.locator(".mo-issue").first).to_contain_text("Recommendation down")
    button(pg, "Review alerts").click()
    button(pg, "Mark read").first.click()
    expect(pg.locator(".mo-alert-card")).to_contain_text("3 unread")
    button(pg, "Mark unread").click()
    button(pg, "Mark all read").click()
    expect(pg.locator(".mo-alert-card")).to_contain_text("caught up")
    button(pg, "Review reply").first.click()
    button(dialog, "Plan a page change").click()
    dialog.locator(".geo-excerpt").first.click()
    dialog.get_by_label("Proposed copy").fill("A commuter bag for cyclists. Holds 6 liters.")
    button(dialog, "Save change").click()
    expect(dialog.locator(".geo-change")).to_contain_text("6 liters")
    pg.keyboard.press("Escape")
    expect(pg.locator(".mo-panel")).to_contain_text("Edit planned")
    monitor_tab(pg, "Run history")
    expect(pg.locator(".mo-run")).to_have_count(2)
    expect(pg.locator(".mo-panel")).to_contain_text("8 of 12 approved calls attempted")
    button(pg, "Pause monitoring").click()
    expect(pg.locator(".mo-state")).to_have_text("Monitoring paused")
    monitor.run_due(uid, clock=lambda: day3 + timedelta(seconds=5))
    assert len(calls) == 8
    pg.reload()
    expect(pg.locator(".mo-alert-card")).to_contain_text("caught up")
    expect(pg.locator(".mo-state")).to_have_text("Monitoring paused")
    tab(pg, "GEO")
    expect(pg.locator(".geo-board")).to_contain_text("Monitor 2")
    button(pg, "Manual tests").click()
    expect(pg.locator(".geo-empty")).to_be_visible()
    add_geo_reply(pg, "Cypress fits. https://shop.example/bag")
    assert pg.request.get(path).json()["answers"][0]["round_id"] == "baseline"
    assert len(calls) == 8
    link(pg, "GEO projects").click()
    expect(pg.locator(".geo-project-row").first).to_contain_text("Monitor paused")
    pg.locator(".geo-project-row").first.click()
    expect(button(pg, "New schedule")).to_be_visible()


def test_daily_monitor_rank_drop_and_correction_preserve_recommendations(page):
    pg = page
    pg.set_viewport_size({"width": 390, "height": 840})
    path = start_geo(pg)
    prompt = add_geo_reply(pg, "I rank Cypress first. https://shop.example/bag")
    dialog = pg.locator("dialog[open]").last

    def grade(position):
        tab(pg, "Monitor")
        monitor_tab(pg, "Positions")
        cells = pg.locator(".mo-cells button")
        expect(cells.last).to_have_text("—")
        cells.last.click()
        button(dialog, "Review answer").click()
        expect(dialog.get_by_label("Shortlist position")).to_have_count(0)
        dialog.get_by_label("How did the assistant").select_option("recommended")
        dialog.get_by_label("Shortlist position").fill(str(position))
        button(dialog, "Save review").click()
        expect(dialog.locator(".answer-review")).to_contain_text("Position #" + str(position))
        pg.keyboard.press("Escape")
        expect(cells.last).to_have_text("#" + str(position))
        no_overflow(pg)

    grade(1)
    tab(pg, "GEO")
    button(pg, "New round").click()
    dialog.get_by_label("Round name").fill("Later")
    button(dialog, "Start round").click()
    expect(pg.locator(".geo-empty")).to_be_visible()
    assert add_geo_reply(pg, "I rank Cypress third. https://shop.example/bag", repeat=True) == prompt
    grade(3)
    expect(pg.locator(".mo-alert-card")).to_contain_text("Shortlist position down")
    with pg.expect_download() as download:
        button(pg, "Export positions").click()
    records = list(csv.reader(download.value.path().read_text(encoding="utf-8-sig").splitlines()))
    assert records[1][-2:] == ["1", "3"] and records[1][3] == prompt
    monitor_tab(pg, "Page fixes")
    expect(pg.locator(".mo-issue")).to_contain_text("#1 → #3")
    button(pg, "Review reply").click()
    button(dialog, "Edit review").click()
    dialog.get_by_label("Shortlist position").fill("")
    button(dialog, "Save review").click()
    expect(button(dialog, "Edit review")).to_be_visible()
    pg.keyboard.press("Escape")
    expect(pg.locator(".mo-issue")).to_have_count(0)
    group = pg.request.get(path).json()["trends"]["series"][0]
    assert not group["alerts"] and group["points"][-1]["rates"]["recommended"] == 100
