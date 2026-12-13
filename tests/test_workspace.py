"""Browser regressions for the production bundle. Build web/ before running this file."""

from __future__ import annotations

import json
import re
import socket
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from playwright.sync_api import expect, sync_playwright

import server
from b2a import sim
from b2a.visibility import network, storage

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
<p>Designed for cyclists. Holds 6 liters. Ships in 2 days.</p>
<script>document.body.insertAdjacentHTML("beforeend","<p>$79 in stock. Free returns.</p><button>Add to cart</button>")</script>
</body></html>"""


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def page(browser, tmp_path, monkeypatch):
    for key in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(storage, "DATABASE", tmp_path / "test.sqlite")
    monkeypatch.setattr(sim, "SIMS", tmp_path / "sims")

    def fetch(url, **kwargs):
        if url.endswith("/robots.txt"):
            return network.Page(url, 200, b"User-agent: GPTBot\nDisallow: /")
        if url.startswith("https://news.example/"):
            return network.Page(url, 200, b"<p>We tried the Cypress bag.</p>")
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
