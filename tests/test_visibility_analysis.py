"""Fixtures exercise each signal independently, including cases that should remain unknown."""

import json

import pytest
from pydantic import ValidationError

from b2a.visibility import buyer, checks
from b2a.visibility.audit import Brief, analyze
from b2a.visibility.example import example
from b2a.visibility.extract import extract
from b2a.visibility.network import Page, Render
from b2a.visibility.sources import SOURCES

URL = "https://store.example.org/pack"
ROBOTS = "https://store.example.org/robots.txt"


def rows(report):
    return {c["id"]: c for c in report["checks"]}


def product(**patch):
    obj = {
        "@type": ["Thing", "https://schema.org/Product"],
        "name": "City pack",
        "sku": "CITY-S",
        "brand": {"@id": "#company"},
        "image": [{"contentUrl": "/assets/pack.jpg"}],
        "offers": {"@id": "#offer"},
        **patch,
    }
    return json.dumps(
        {
            "@graph": [
                obj,
                {"@type": "Organization", "@id": "#company", "name": "Foxtail"},
                {
                    "@type": "Offer",
                    "@id": "#offer",
                    "seller": {"name": "Outdoor Store"},
                    "priceSpecification": {"price": 79, "priceCurrency": "USD"},
                    "availability": "https://schema.org/InStock",
                },
            ]
        }
    )


def markup(structured, copy="$79.00 In stock. Add to cart."):
    return f"""<html lang="en"><head><meta property="og:site_name" content="Fallback"/>
    <script type="application/ld+json">{structured}</script></head>
    <body><h1>City pack</h1>{copy}</body></html>"""


def test_examples_run_real_checks_and_cover_all_sources():
    before, after = example(), example(True)
    assert before["summary"] == dict(score=65, assessed=10, gap=1, partial=5, unknown=0, **{"pass": 4})
    assert after["summary"]["score"] == 95
    assert rows(after)["needs"]["status"] == "partial"
    assert [n["label"] for n in after["needs"] if n["state"] == "missing"] == ["waterproof"]
    assert before["demo"] and after["brief"]["previous_id"] == before["id"]
    assert {key for c in before["checks"] for key in c["sources"]} == set(SOURCES)
    assert len(set(s["url"] for s in SOURCES.values())) == 9
    assert len(rows(before)) == 10
    assert len(before["answers"]) == 2


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ("User-agent: GPTBot\nDisallow: /", "pass"),
        ("User-agent: ChatGPT-User\nDisallow: /", "pass"),
        ("User-agent: OAI-SearchBot\nDisallow: /pack", "gap"),
        ("User-agent: Googlebot\nDisallow: /", "gap"),
        ("User-agent: *\nDisallow: /\nAllow: /pack", "pass"),
        ("User-agent: *\nDisallow: /\n\nUser-agent: OAI-SearchBot\nAllow: /", "gap"),
        ("<html>oops</html>", "unknown"),
    ],
)
def test_search_agents_have_separate_policies(body, status):
    result = checks.access(URL, Page(ROBOTS, 200, body.encode()))
    assert result["status"] == status
    if status == "pass":
        assert "training only" in " ".join(result["evidence"])


def test_missing_robots_is_distinct_from_reader_failure():
    assert checks.access(URL, Page(ROBOTS, 404, b""))["status"] == "pass"
    for response in (None, Page(ROBOTS, 503, b"")):
        assert checks.access(URL, response)["status"] == "unknown"


@pytest.mark.parametrize(
    ("meta", "headers", "expected"),
    [
        ("noindex, follow", (), "gap"),
        ("max-snippet: 0", (), "gap"),
        ("index, max-image-preview: none", (), "pass"),
        ("none", (), "gap"),
        ("index", ("googlebot: noindex, follow",), "gap"),
        ("index", ("otherbot: noindex, nosnippet",), "pass"),
        ("max-snippet:-1", ("max-image-preview: none",), "pass"),
        ("", ("nosnippet",), "gap"),
        ("", ("otherbot: noindex, googlebot: nosnippet",), "gap"),
    ],
)
def test_original_directives_still_apply_after_render(meta, headers, expected):
    raw = extract(f'<meta name="Robots" content="{meta}"/>', URL)
    rendered = extract('<meta name="robots" content="index,follow">', URL)
    assert checks.indexing(Page(URL, 200, b"", robots_headers=headers), raw, rendered)["status"] == expected


def test_javascript_and_canonical_evidence():
    html = '<link rel="canonical" href="/pack"><p>The bag</p><a href="#/cart">Cart</a>'
    browser = '<link rel="canonical" href="/other"><h1>The bag</h1><a href="/cart">Add to cart</a><p>$79</p>'
    raw, shown = extract(html, URL), extract(browser, URL)
    assert checks.indexing(Page(URL, 200, b""), raw, shown)["status"] == "partial"
    row = checks.rendering(raw, shown, Render())
    assert row["status"] == "partial"
    assert "visible price" in " ".join(row["evidence"])
    assert "navigation links" in " ".join(row["evidence"])
    assert checks.rendering(raw, None, Render(note="browser unavailable"))["status"] == "unknown"
    assert checks.rendering(extract("", URL), shown, Render())["status"] == "gap"


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (200, "<html><title>Just a moment…</title><body>Verify you are human</body></html>"),
        (200, "<body>We’re working on it. System maintenance is in progress.</body>"),
        (200, "<title>Page not found | Our store</title><body>Try another product.</body>"),
        (403, "Access denied"),
        (503, "Temporarily unavailable"),
        (200, ""),
        (404, "Not found"),
    ],
)
def test_blocked_or_missing_pages_do_not_get_a_recommendation_score(status, body):
    report = analyze(Brief(url=URL), Page(URL, status, body.encode()), Page(ROBOTS, 404, b""))
    assert report["warning"] and report["summary"]["score"] is None
    assert rows(report)["index"]["status"] == ("gap" if status == 404 else "unknown")
    assert rows(report)["proof"]["status"] == "unknown"
    assert report["data"] == {}


def test_declared_non_english_copy_skips_text_scoring():
    page = Page(URL, 200, '<html lang="it"><h1>Zaino</h1></html>'.encode())
    report = analyze(Brief(url=URL), page)
    assert "non-English" in report["warning"]
    assert all(
        rows(report)[key]["status"] == "unknown"
        for key in ("niche", "proof", "needs", "questions", "compare")
    )
    assert not report["needs"]


def test_linked_graph_resolves_seller_offer_and_brand_without_leaking_hidden_copy():
    page = extract(
        markup(
            product(), "<p>$79</p><p hidden>secret</p><script>garbage()</script><template>draft</template>"
        ),
        URL,
    )
    assert page.data["seller_name"] == "Outdoor Store"
    assert page.data["brand"] == "Foxtail"
    assert page.data["price"] == "79"
    assert page.data["availability"] == "InStock"
    assert page.data["image_url"] == "https://store.example.org/assets/pack.jpg"
    assert page.text == "City pack $79"
    assert checks.identity("product", page, False)["status"] == "pass"


def test_ambiguous_metadata_does_not_make_an_authoritative_offer():
    page = extract(markup(product(offers=[{"price": 1}, {"price": 200}])), URL)
    assert page.offer_count == 2 and "price" not in page.data
    assert checks.identity("product", page, False)["status"] == "partial"
    collection = extract(
        markup(
            json.dumps(
                [{"@type": "Product", "name": "A", "sku": "A"}, {"@type": "Product", "name": "B", "sku": "B"}]
            )
        ),
        URL,
    )
    assert collection.product_count == 2 and "item_id" not in collection.data
    assert extract(markup("{"), URL).bad_schema == 1
    assert extract(markup(product(image="javascript:ignored")), URL).data.get("image_url") is None


def test_price_conflict_marks_both_offer_and_buyer_evidence():
    page = extract(markup(product(), "$149 In Stock"), URL)
    check = checks.identity("product", page, False)
    assert check["status"] == "partial" and "Visible price" in check["evidence"][0]
    assert buyer.buyer_needs("Find one under $80", page.text, page.data)[0]["state"] == "review"


@pytest.mark.parametrize(
    ("prompt", "copy", "state"),
    [
        ("under $100", "$100", "conflict"),
        ("under $100, with a hood", "$79, free shipping", "found"),
        ("up to $1,200, delivery included", "$1,201, taxes extra", "conflict"),
        ("under €100", "€99,99", "review"),
        ("at most $100", "$100", "found"),
        ("up to $1,200", "$950", "found"),
        ("under $100", "€79", "review"),
        ("less than $50", "$10 or $60", "review"),
        ("max 50 EUR", "EUR 49.50", "found"),
        ("under $120", "No price", "missing"),
        ("under $90", "$79 plus shipping $25", "found"),
        ("under $100", "$100.00", "conflict"),
        ("under $100", "USD 89.99", "found"),
        ("with free returns", "Free returns are unavailable", "review"),
        ("waterproof", "Water resistant, not waterproof", "review"),
        ("waterproof", "water-resistant", "missing"),
        ('"unlimited support"', "Unlimited email support", "missing"),
        ("16-inch screen", "Fits a 16″ screen", "found"),
        ("16-inch", "116 inches", "missing"),
    ],
)
def test_constraints_are_inspectable_and_conservative(prompt, copy, state):
    assert buyer.buyer_needs(prompt, copy, {})[0]["state"] == state


def test_kind_specific_questions_and_actions():
    service = analyze(Brief(name="Studio", description="Book now for a haircut. Open daily. No refunds."))
    assert service["kind"] == "service"
    assert {"Terms", "Coverage"} <= {q["topic"] for q in service["questions"] if q["evidence"]}
    software = analyze(
        Brief(
            name="Planner",
            description="Free trial for small businesses. Integrates with macOS. Cancel anytime.",
        )
    )
    assert software["kind"] == "software"
    assert {"Billing", "Compatibility"} <= {q["topic"] for q in software["questions"] if q["evidence"]}
    assert rows(software)["niche"]["status"] == "pass"
    assert rows(service)["compare"]["status"] == "gap"
    assert rows(software)["external"]["status"] == "unknown"
    assert rows(software)["needs"]["status"] == "unknown"
    assert all(rows(software)[key]["status"] == "unknown" for key in ("crawl", "index", "render"))


def test_independent_domain_check_is_distinct_from_proof():
    source = extract("<article>Foxtail trial report</article>", URL)
    assert checks.external(URL, "Foxtail", source, "https://blogs.example.org/article")["status"] == "unknown"
    assert (
        checks.external(URL, "Foxtail", source, "https://magazine.example.net/article")["status"] == "partial"
    )
    assert checks.external(URL, "Tail", source, "https://magazine.example.net/article")["status"] == "partial"
    assert checks.proof("We tested it.", "We tested it.", [])["status"] == "partial"


@pytest.mark.parametrize(
    "args",
    [
        {},
        {"description": "thin", "name": "Pack"},
        {"description": "A useful product description."},
        {"url": URL, "description": "Copy"},
        {"url": URL, "unknown_field": True},
        {"description": "A draft with no URL.", "name": "Pack", "source_url": URL},
        {"url": URL, "previous_id": "../x"},
        {"url": URL, "kind": "not-a-kind"},
    ],
)
def test_brief_validation(args):
    with pytest.raises(ValidationError):
        Brief(**args)


@pytest.mark.parametrize(
    "request_text, excerpt, label",
    [
        (
            "No more than 4.1 inches in diameter",
            "Dimensions • 9.0 (H) x 4.0 (D)",
            "no more than 4.1 inches in diameter",
        ),
        ("No less than 6 hours", "A typical charge runs for 7 hours.", "no less than 6 hours"),
        ("At most 13 cm wide", "Width 12 cm, with the case removed.", "at most 13 cm wide"),
        ("Under 11 inches", "The outer width is 11 inches.", "under 11 inches"),
        ("No wider than 70 mm", "The opening measures 68 mm across.", "no wider than 70 mm"),
        ("At least 95%", "Rated at 96% in one test.", "at least 95%"),
        ("At most 6 in. in diameter", "Dimensions 5.5 (D) by 8 (H)", "at most 6 in. in diameter"),
    ],
)
def test_buyer_limits_keep_the_comparison_and_require_review(request_text, excerpt, label):
    (need,) = buyer.buyer_needs(request_text, excerpt, {})
    assert need["label"] == label
    assert need["state"] == "review"
    assert need["quote"] and need["quote"] in excerpt


def test_size_bound_without_a_related_measurement_remains_missing():
    (need,) = buyer.buyer_needs("No more than 4 inches in diameter", "A 12 oz cup. 60 day returns.", {})
    assert need["label"] == "no more than 4 inches in diameter"
    assert need["state"] == "missing"
    assert not need["quote"]
    assert buyer.buyer_needs("no more than $25", "$25", {})[0]["state"] == "found"
    assert buyer.buyer_needs("without leather", "Genuine leather", {})[0]["state"] == "conflict"
