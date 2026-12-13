"""Regression cases where a keyword alone gave the wrong decision."""

import json
from html import escape

import pytest

from b2a.visibility import buyer, checks, context, network
from b2a.visibility.audit import Brief, analyze
from b2a.visibility.extract import extract

URL = "https://carry.example.com/mini"
SOURCE = "https://review.example.org/test"
PROMPT = "Find a backpack under $120 that fits a 16-inch laptop with free returns."
COPY = "Fits a 16-inch laptop. Free returns. Unlike the Mini Lite, this has a padded sleeve. We tested the sleeve in a 10-minute rain trial and it stayed dry."
OTHER = "Fits laptops up to 13 inches only. For a 16-inch laptop, choose the larger Pro backpack instead of the Mini. Free returns on the Pro only. We tested the sleeve in a 10-minute rain trial."
GOOD = "We tested the Fieldwork Mini and recommend it."
BAD = "We tested the Fieldwork Mini and advise against buying it. It leaked in our rain test."


def listing(copy=COPY, *, links="", meta="", url=URL, title="Mini Backpack", brand="Fieldwork", price="89"):
    data = {
        "@type": "Product",
        "name": title,
        "sku": "MINI-1",
        "brand": {"name": brand},
        "image": url + ".png",
        "offers": {
            "@type": "Offer",
            "price": price,
            "priceCurrency": "USD",
            "availability": "https://schema.org/InStock",
            "seller": {"name": brand},
        },
    }
    body = f'<html lang="en"><head><title>{title}</title>{meta}<script type="application/ld+json">{json.dumps(data)}</script></head><body><h1>{title}</h1><p>Designed for commuters. ${price}. In stock. Ships in 2 days. Add to cart. {escape(copy)}</p>{links}</body></html>'
    return network.Page(url, 200, body.encode())


def make_report(copy=COPY, review=GOOD, robots=b"User-agent: *\nAllow: /", meta=""):
    page = listing(copy, meta=meta)
    source = network.Page(SOURCE, 200, f"<p>{review}</p>".encode())
    return analyze(
        Brief(url=URL, brand="Fieldwork", category="commuter backpacks", prompt=PROMPT, source_url=SOURCE),
        page,
        network.Page("https://carry.example.com/robots.txt", 200, robots),
        network.Render(page.text, extract(page.text, URL).text),
        source,
    )


def test_control_and_wrong_variant():
    assert make_report()["summary"]["score"] == 100
    r = make_report(OTHER)
    states = {n["label"]: n["state"] for n in r["needs"]}
    assert states["16-inch"] == "conflict"
    assert states["free returns"] == "review"
    assert r["summary"]["score"] is None
    assert {c["id"] for c in r["checks"] if c.get("hold")} == {"needs"}


@pytest.mark.parametrize(
    ("kwargs", "reason"),
    [
        ({"review": BAD}, "external"),
        ({"robots": b"User-agent: *\nDisallow: /"}, "crawl"),
        ({"robots": b"User-agent: Googlebot\nDisallow: /mini"}, "crawl"),
        ({"meta": '<meta name="robots" content="noindex">'}, "index"),
    ],
)
def test_score_gates(kwargs, reason):
    r = make_report(**kwargs)
    assert r["summary"]["score"] is None
    assert any(c.get("hold") and c["id"] == reason for c in r["checks"])


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Company directory listing for Fieldwork.", "mention"),
        ("We recommend the Fieldwork Mini.", "mention"),
        ("We tested Fieldwork for 24 hours.", "firsthand"),
        ("We never tested Fieldwork for 24 hours.", "unverified"),
        ("We tested Fieldwork for 24 hours. This post contains affiliate links.", "disclosed"),
        ("We tried Fieldwork and would not recommend it.", "adverse"),
        ("Fieldwork failed our durability test.", "adverse"),
        ("We recommend avoiding Fieldwork.", "adverse"),
        ("We tried Otherfieldwork for 24 hours.", "absent"),
    ],
)
def test_coverage_has_context(text, expected):
    assert context.coverage("Fieldwork", text).state == expected


@pytest.mark.parametrize(
    "copy",
    [
        "Free returns with membership.",
        "Free returns for members only.",
        "Free returns on orders over $100.",
        "Free returns? Read our rules.",
        "Upgrade to our premium plan for free returns.",
        "The Pro plan includes free returns.",
    ],
)
def test_conditional_requirement(copy):
    assert buyer.buyer_needs("free returns", copy, {"title": "Basic plan"})[0]["state"] == "review"


def test_claim_requires_associated_measurement():
    for phrase in [
        "According to our catalog, capacity is 12 L.",
        "We tested the bag. Free returns within 30 days.",
        "We tested it.",
    ]:
        assert checks.proof(phrase, phrase, [])["status"] == "partial"
    assert checks.proof("We tested the bag for 30 days.", "We tested", [])["status"] == "partial"
    assert checks.proof("We tested the bag for 30 days. It leaked.", "We tested", [])["status"] == "pass"


def test_site_crawl_keeps_policy_and_competitor_evidence_separate(monkeypatch):
    from b2a.visibility import research

    links = """<a href="/shipping">Shipping</a><a href="/help">FAQ</a>
    <a href="/checkout">Checkout help</a><a href="/shipping?add=1">Help</a>
    <a href="https://other.example.net/help">Help</a><a href="/shipping#same">FAQ</a>
    <a href="/blocked/reviews">Reviews</a><a href="/account/faq">FAQ</a>
    <a href="https://press.example.net/test">Independent test</a>"""
    page = listing(OTHER, links=links)
    report = analyze(Brief(url=URL, kind="product", prompt=PROMPT, brand="Fieldwork"), page)
    start = "https://carry.example.com"
    peer = "https://other.example.net/bag"
    fixtures = {
        start
        + "/shipping": b'<h1>Shipping</h1><p>Free returns within 30 days.</p><a href="/policies/warranty">Warranty</a>',
        start + "/help": b'<meta name="robots" content="noindex"><p>Frequently asked questions</p>',
        start + "/policies/warranty": b"<p>Our repair warranty lasts for 2 years.</p>",
        start + "/": b"<p>We make bags.</p>",
        SOURCE: f"<p>{BAD}</p>".encode(),
        peer: listing(url=peer, title="Peak", brand="Summit").body,
    }
    requests = []

    def fetch(url, **kw):
        requests.append(url)
        if url.endswith("/robots.txt"):
            return network.Page(url, 200, b"User-agent: ShortlistAudit\nDisallow: /blocked")
        assert kw["origin"] == url
        assert kw["allowed"](url) and not kw["allowed"]("https://other-site.example.com/safe")
        return network.Page(url, 200, fixtures[url])

    monkeypatch.setattr(network, "fetch", fetch)
    snapshot = research.investigate(
        report, research.ResearchInput(site_pages=8, competitors=[peer], sources=[SOURCE])
    )
    assert report["summary"]["score"] is None and not report.get("research")
    assert set(requests) == set(fixtures) | {
        start + "/robots.txt",
        "https://other.example.net/robots.txt",
        "https://review.example.org/robots.txt",
    }
    assert requests.count(start + "/robots.txt") == 1
    assert snapshot["read"] == len(fixtures)
    rows = {p["url"]: p for p in snapshot["pages"]}
    assert rows[peer]["facts"]["brand"] == "Summit"
    assert rows[SOURCE]["coverage"]["state"] == "adverse"
    assert rows[start + "/help"]["index_status"] == "gap"
    assert rows[start + "/blocked/reviews"]["error"]
    assert {i["role"] for i in snapshot["opportunities"]} == {"competitor", "site", "source"}
    assert any(x["topic"] == "Outside" for x in report["suggestions"])
    assert "<a href" not in json.dumps(snapshot)


@pytest.mark.parametrize(
    "link",
    [
        "file:///secret",
        "http://localhost",
        "https://shop.example/cart/add",
        "https://shop.example/checkout/complete",
        "https://shop.example/account/pay",
        "https://shop.example/collection?add-to-cart=3",
    ],
)
def test_unsafe_research_target_rejected(link):
    from b2a.visibility.research import ResearchInput

    with pytest.raises(ValueError):
        ResearchInput(competitors=[link])


def test_failed_robots_does_not_open_other_pages(monkeypatch):
    from b2a.visibility import research

    def unavailable(url, **kw):
        assert url.endswith("/robots.txt")
        return network.Page(url, 503, b"Sorry")

    monkeypatch.setattr(network, "fetch", unavailable)
    snapshot = research.investigate(make_report(), research.ResearchInput(site_pages=1))
    assert not snapshot["read"] and "robots.txt" in snapshot["pages"][0]["error"]
    with pytest.raises(ValueError, match="different domain"):
        research.investigate(make_report(), research.ResearchInput(sources=[URL]))


def test_secondary_pages_never_satisfy_requirements_on_the_primary_offer(monkeypatch):
    from b2a.visibility import research

    report = make_report(OTHER)

    def fetch(url, **kw):
        if url.endswith("/robots.txt"):
            return network.Page(url, 404, b"")
        return network.Page(
            url, 200, b"<h1>Different product</h1><p>Free returns and 16-inch laptop support</p>"
        )

    monkeypatch.setattr(network, "fetch", fetch)
    snapshot = research.investigate(report, research.ResearchInput(site_pages=1))
    assert len(snapshot["pages"]) == 1
    assert next(n for n in report["needs"] if n["label"] == "16-inch")["state"] == "conflict"


@pytest.mark.parametrize(
    "copy,review,robots,hold",
    [
        (COPY, GOOD, "User-agent: GPTBot\nDisallow: /", set()),
        (OTHER, GOOD, "User-agent: *\nAllow: /", {"needs"}),
        (COPY, BAD, "User-agent: *\nAllow: /", {"external"}),
        (OTHER, BAD, "User-agent: *\nAllow: /", {"external", "needs"}),
        (COPY, GOOD, "User-agent: *\nDisallow: /", {"crawl"}),
    ],
)
def test_http_regression_including_real_render(monkeypatch, tmp_path, copy, review, robots, hold):
    """Only the public HTTP fetch is faked. The actual app drives its own Chromium reader."""
    from fastapi.testclient import TestClient

    import server
    from b2a.visibility import storage

    monkeypatch.setattr(storage, "DATABASE", tmp_path / "isolated.db")
    responses = {
        URL: listing(copy),
        SOURCE: network.Page(SOURCE, 200, f"<p>{review}</p>".encode()),
        "https://carry.example.com/robots.txt": network.Page(
            "https://carry.example.com/robots.txt", 200, robots.encode()
        ),
    }

    def get(url, deadline, limit):
        if url in responses:
            return responses[url], ""
        return network.Page(url, 404, b""), ""

    monkeypatch.setattr(network, "_get", get)
    with TestClient(server.app) as client:
        r = client.post(
            "/api/visibility/audits",
            json={
                "url": URL,
                "brand": "Fieldwork",
                "category": "commuter backpacks",
                "prompt": PROMPT,
                "source_url": SOURCE,
            },
        )
        assert r.status_code == 201, r.text[:300]
        report = r.json()
        if "User-agent: *\nDisallow: /" in robots:
            assert report["facts"]["rendered"] is None and report["facts"]["http"] is None
            assert "ShortlistAudit" in report["warning"]
        else:
            assert report["facts"]["rendered"], report["facts"]["render_note"]
        assert {c["id"] for c in report["checks"] if c.get("hold")} == hold
        assert report["summary"]["score"] == (None if hold else 100)
        assert client.get("/api/visibility/audits/" + report["id"]).json()["summary"] == report["summary"]


def test_semantic_evidence_checks_numbers_and_context_even_for_a_literal_quote():
    from b2a.visibility import semantic

    report = make_report()
    report["passages"] = [
        "The Mini does not offer free returns after 30 days.",
        "The Mini fits a 16-inch laptop.",
    ]
    data = semantic.packet(report)
    finding = {
        "subject": "Sleeve",
        "verdict": "supported",
        "action": "Put the size beside the product name.",
        "reasoning": "Fits a 16-inch laptop.",
        "evidence": [{"source": "page", "quote": "fits a 16-inch laptop."}],
    }
    review = semantic.Review.model_validate(
        {
            "findings": [
                finding,
                {**finding, "reasoning": "The product costs $300."},
                {
                    **finding,
                    "reasoning": "Returns are free.",
                    "evidence": [{"source": "page", "quote": "offer free returns"}],
                },
            ],
            "questions": [],
        }
    )
    result = semantic.verify(report, data, review)
    assert result["omitted"] == 2
    assert result["findings"][0]["evidence"][0]["excerpt"] == "The Mini fits a 16-inch laptop."


def test_unresolved_citation_markers_do_not_count_as_known_negative_site_links():
    from b2a.visibility import answers, perplexity

    q = answers.Question(prompt="Which bags meet those needs?", brand="Fieldwork")
    response = {
        "status": "completed",
        "output": [
            {"type": "search_results", "results": [{"id": 2, "url": SOURCE}]},
            {
                "type": "message",
                "content": [{"type": "output_text", "text": "Consider a smaller bag [2][4]."}],
            },
        ],
    }
    result = perplexity.parse(response, q, URL)
    assert result["cited"] is None and len(result["sources"]) == 1
    broken = answers.observe(
        q,
        URL,
        "A bag [1].",
        "Demo",
        annotations=[{"url": URL, "start_index": 10, "end_index": 77}],
        live=True,
    )
    assert not broken["sources"] and broken["cited"] is None


def test_links_in_the_prompt_can_prime_answers():
    from b2a.visibility import answers, benchmark

    q = answers.Question(
        prompt="Compare these with https://grove.example/bag", brand="Fieldwork", competitors=["Grove"]
    )
    answer = answers.observe(q, URL, "Fieldwork is a match.", "Demo")
    assert answer["primed_competitors"] == ["Grove"] and benchmark.metrics([answer])["excluded"] == 1
