"""Cases from the published guidance that can be checked without provider credentials."""

from __future__ import annotations

import json

import pytest

from b2a.visibility import answers, buyer, checks, context, network
from b2a.visibility.audit import Brief, audit
from b2a.visibility.extract import extract

HOME = "https://carry.example.com"
URL = HOME + "/mini"
RULES = HOME + "/robots.txt"
REVIEW = "https://reviews.example.org"
OPEN = "User-agent: *\nAllow: /"


@pytest.mark.parametrize(
    "copy,stock,state",
    [
        ("In stock.", "InStock", "found"),
        ("Out of stock.", "OutOfStock", "conflict"),
        ("Sold out.", "", "conflict"),
        ("Not in stock.", "", "conflict"),
        ("Pre-orders start now.", "PreOrder", "conflict"),
        ("On backorder.", "BackOrder", "conflict"),
        ("If in stock, ships today.", "", "review"),
        ("Sold out.", "InStock", "review"),
        ("In stock for members.", "", "review"),
        ("Small sold out. Large in stock.", "", "review"),
        ("Check inventory.", "unknown", "missing"),
    ],
)
def test_current_stock_is_a_state_not_a_substring(copy, stock, state):
    result = buyer.buyer_needs("An in-stock bag under $100", copy, {"availability": stock})
    assert next(n for n in result if n["label"] == "in-stock")["state"] == state


@pytest.mark.parametrize(
    "review,state",
    [
        ("We tested Rival for 10 days. Fieldwork is in the directory.", "mention"),
        ("We tested Fieldwork for 10 days. Rival failed our test.", "firsthand"),
        ("We tested Fieldwork for 10 days. It failed our test.", "adverse"),
        ("We tested Fieldwork for 10 days. We would not recommend it.", "adverse"),
        ("We tested Fieldwork for 10 days. This post contains affiliate links.", "disclosed"),
        ("We tested Fieldwork for 10 days. Fieldwork failed our test.", "adverse"),
    ],
)
def test_review_stays_with_its_subject(review, state):
    assert context.coverage("Fieldwork", review).state == state


@pytest.mark.parametrize("value", ["price", "availability", "sku", "seller"])
def test_rendered_offer_can_change_even_when_both_versions_are_complete(value):
    def content(new):
        fields = {"price": "89.00", "availability": "InStock", "sku": "A", "seller": "Maker"}
        if new:
            fields[value] = {"price": "109", "availability": "OutOfStock", "sku": "B", "seller": "Retailer"}[
                value
            ]
        product = {"@type": "Product", "sku": fields.pop("sku"), "offers": fields}
        return extract(f'<script type="application/ld+json">{json.dumps(product)}</script><p>Bag</p>', URL)

    row = checks.rendering(content(False), content(True), network.Render())
    assert row["status"] == "partial"
    assert any("Offer changed" in note for note in row["evidence"])


def test_equal_values_with_different_presentation():
    def snap(price, stock):
        product = {"@type": "Product", "offers": {"price": price, "availability": stock}}
        return extract(f'<script type="application/ld+json">{json.dumps(product)}</script><p>Bag</p>', URL)

    row = checks.rendering(snap("89.00", "InStock"), snap("89", "in_stock"), network.Render())
    assert row["status"] == "pass"


@pytest.mark.parametrize(
    "canonical, expected",
    [
        ("https://outlet.example.com/mini?size=L", "partial"),
        (URL + "?size=M", "partial"),
        (URL + "?size=L", "pass"),
        (URL + "?utm_source=demo&size=L", "pass"),
    ],
)
def test_canonical_keeps_variant_and_host(canonical, expected):
    page = network.Page(URL + "?size=L", 200, b"")
    raw = extract(f'<link rel="canonical" href="{canonical}"><section data-nosnippet>Price</section>', URL)
    check = checks.indexing(page, raw, None)
    assert check["status"] == expected
    assert any("data-nosnippet" in s for s in check["evidence"])


def mock_sites(monkeypatch, resources):
    visited = []

    def get(url, deadline, limit):
        visited.append(url)
        assert url in resources, url
        entry = resources[url]
        if isinstance(entry, tuple):
            return network.Page(url, entry[0], b""), entry[1]
        return network.Page(
            url, 200, entry.encode(), "application/javascript" if url.endswith(".js") else "text/html"
        ), ""

    monkeypatch.setattr(network, "_get", get)
    return visited


@pytest.mark.parametrize(
    "rules", ["User-agent: ShortlistAudit\nDisallow: /mini", (503, ""), "<html>blocked</html>"]
)
def test_reader_preflights_before_requesting_the_target(monkeypatch, rules):
    visited = mock_sites(monkeypatch, {RULES: rules})
    report = audit(Brief(url=URL, source_url=REVIEW + "/test"))
    assert visited == [RULES]
    assert report["warning"] and report["summary"]["score"] is None
    assert report["facts"]["http"] is None
    assert report["checks"][1]["status"] == "unknown"


def test_redirect_target_is_checked_before_contact(monkeypatch):
    visited = mock_sites(
        monkeypatch,
        {
            RULES: OPEN,
            URL: (302, REVIEW + "/test"),
            REVIEW + "/robots.txt": "User-agent: ShortlistAudit\nDisallow: /test",
        },
    )
    report = audit(Brief(url=URL))
    assert visited == [RULES, URL, REVIEW + "/robots.txt"]
    assert "ShortlistAudit" in report["warning"] and report["url"] == REVIEW + "/test"


def test_real_replay_respects_review_and_asset_policies(monkeypatch):
    visited = mock_sites(
        monkeypatch,
        {
            RULES: "User-agent: Googlebot\nDisallow: /price.js\nUser-agent: ShortlistAudit\nDisallow: /hidden.js",
            URL: """<p>Mini. $89. In stock.</p><div id="nav"></div><script src="/price.js"></script><script src="/hidden.js"></script>""",
            HOME + "/price.js": """document.querySelector("p").textContent = "Mini. $149. Sold out.";
            document.getElementById("nav").attachShadow({mode:"open"}).innerHTML='<a href="/buy">Buy</a>';""",
            REVIEW + "/robots.txt": "User-agent: *\nDisallow: /test",
        },
    )
    report = audit(
        Brief(
            url=URL,
            brand="Fieldwork",
            source_url=REVIEW + "/test",
            prompt="In stock under $100",
            kind="product",
        )
    )
    assert set(visited) == {RULES, URL, HOME + "/price.js", REVIEW + "/robots.txt"}
    assert visited.count(RULES) == 1
    results = {c["id"]: c for c in report["checks"]}
    details = " ".join(results["render"]["evidence"])
    assert all(
        s in details for s in ("Googlebot", "ShortlistAudit", "/price.js", "/hidden.js", "shadow DOM", "$149")
    )
    assert results["external"]["status"] == "unknown"
    assert results["needs"]["status"] == "gap" and report["summary"]["score"] is None


QUESTION = answers.Question(prompt="Which bag is waterproof?", brand="Fieldwork")


def pasted(text, sources=()):
    return answers.observe(QUESTION, URL, text, "Sample", sources=sources)


def test_inline_credit_is_distinct_from_a_link_or_mention():
    a = pasted(f"A good bag. {URL} Rival is cheaper.")
    b = pasted(f"Rival is cheaper. A good bag. {URL}")
    c = pasted(f"A good bag. {URL} {REVIEW}/post {URL} Rival is cheaper.")
    assert a["cited"] and not a["mentioned"]
    assert a["exposure"]["positions"] == [1] and b["exposure"]["positions"] == [2]
    assert a["exposure"]["word_share"] == b["exposure"]["word_share"] == 50
    assert a["exposure"]["weighted_share"] > b["exposure"]["weighted_share"]
    assert c["exposure"]["word_share"] == 25
    assert pasted("A good bag.", [URL])["exposure"] is None
    assert pasted(f"A good bag.\n{URL}")["exposure"] is None
    assert pasted(f"An independent review. {REVIEW}/post")["exposure"] is None


@pytest.mark.parametrize("heading", ["Sources", "**References:**", "## Bibliography", "Works cited:"])
def test_endnotes_are_not_prose(heading):
    answer = pasted(f"A good bag.\n{heading}\n[Fieldwork]({URL})")
    assert answer["cited"] and not answer["mentioned"] and answer["exposure"] is None
    assert pasted(f"I like [Fieldwork]({URL}) bags.")["mentioned"]


def test_linked_prose_survives_provider_annotation():
    out = answers.observe(
        QUESTION,
        URL,
        "See Fieldwork.",
        "Sample",
        annotations=[{"start_index": 4, "end_index": 13, "url": URL}],
        live=True,
    )
    assert out["mentioned"] and out["cited"] and out["exposure"]["positions"] == [1]
    assert out["parts"][0]["text"] == "See Fieldwork"


def test_source_overlap_uses_matching_questions_and_latest_complete_models():
    from b2a.visibility.benchmark import metrics

    left = pasted("A shopper bag.", [URL, REVIEW + "/a", REVIEW + "/b"])
    right = {**pasted("Another bag.", [URL, REVIEW + "/c"]), "engine": "Second"}
    pair = metrics([left, right])["overlap"]
    assert pair == [
        {
            "left": left["id"],
            "right": right["id"],
            "urls": {"shared": 1, "unique": 4},
            "domains": {"shared": 2, "unique": 2},
        }
    ]
    for changed in (
        {"intent": "other"},
        {"intent": "broad"},
        {"segment": "Local"},
        {"prompt": "Another unbranded question?"},
        {"prompted": True},
        {"mode": "web"},
        {"competitors": {"Rival": False}},
        {"brand": "Other"},
    ):
        assert not metrics([left, {**right, **changed}])["overlap"]
    # The more recent reply from the second model lacks reliable citations.
    assert not metrics([left, {**right, "sources": [], "cited": None}, right])["overlap"]


def test_cross_origin_asset_redirect_does_not_request_another_policy(monkeypatch):
    initial = HOME + "/asset.js"
    visited = mock_sites(monkeypatch, {initial: (302, REVIEW + "/external")})
    consulted = []

    def check(url):
        consulted.append(url)
        return True

    with pytest.raises(network.InvalidURL):
        network.fetch(initial, origin=URL, allowed=check)
    assert visited == consulted == [initial]


def test_measurement_period_without_outcome_is_incomplete():
    assert checks.proof("We measured the bag over 10 days.", "We measured", [])["status"] == "partial"


@pytest.mark.parametrize(
    "prompt,charge,expected",
    [
        ("under $100 including shipping", "Shipping is $25.", "conflict"),
        ("under $100 including shipping", "Shipping is $11.", "conflict"),
        ("up to $100 including shipping", "Shipping is $11.", "found"),
        ("up to $100 including shipping", "Shipping costs $11 on orders over $50.", "review"),
        ("under $100 including shipping", "Free shipping.", "found"),
        ("under $100 including shipping", "Shipping is €15.", "review"),
        ("under $100 including shipping", "Shipping is $25. Free shipping.", "review"),
        ("under $100 including shipping", "Ask our team.", "review"),
        ("under $100 delivered", "Shipping is $4.", "review"),
        ("under $100 all-in", "Shipping is $18.", "conflict"),
        ("under $100", "Shipping is $25.", "found"),
    ],
)
def test_explicit_delivered_budget(prompt, charge, expected):
    result = buyer.buyer_needs(prompt, "An $89 bag. " + charge, {"price": "89", "currency": "USD"})[0]
    assert result["state"] == expected
    if expected == "conflict":
        assert "before taxes" in result["evidence"]


@pytest.mark.parametrize(
    "copy,state",
    [
        ("Genuine leather.", "conflict"),
        ("Made of genuine leather.", "conflict"),
        ("Without leather.", "found"),
        ("This is not genuine leather.", "review"),
        ("Faux leather.", "missing"),
        ("Made of nylon.", "missing"),
        ("The Pro model contains leather.", "review"),
    ],
)
def test_explicit_material_exclusion(copy, state):
    assert buyer.buyer_needs("without leather", copy, {"title": "Mini"})[0]["state"] == state
