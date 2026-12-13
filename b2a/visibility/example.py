"""Fictional snapshots for an instant walkthrough, run through the real audit code."""

from __future__ import annotations

import json

from .answers import ImportAnswer, import_answer
from .audit import Brief, analyze
from .extract import extract
from .network import Page, Render

DEMO = Brief(
    url="https://fieldwork.example/products/drift-22",
    category="commuter backpacks",
    prompt="Find a waterproof commuter backpack under $120 that fits a 16-inch laptop with free returns.",
    source_url="https://carryguide.example/fieldwork-drift-review",
)


def example(revised=False):
    product = {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": "Drift 22L Backpack",
        "brand": {"@type": "Brand", "name": "Fieldwork"},
        "description": "A water-resistant commuter backpack with a padded laptop sleeve.",
        "image": "https://fieldwork.example/drift.jpg",
        "offers": {
            "@type": "Offer",
            "price": "98.00",
            "priceCurrency": "USD",
            "availability": "https://schema.org/InStock",
        },
    }
    overview = """<h1>Drift 22L Backpack</h1><p>By Fieldwork. A water-resistant commuter backpack designed for cyclists.
    The padded sleeve fits a 16-inch laptop.</p>"""
    buying = "<p>$98.00 · In stock · Ships in 2 business days.</p><button>Add to cart</button>"
    if revised:
        product["sku"] = "DRIFT-22-SAGE"
        product["offers"]["seller"] = {"@type": "Organization", "name": "Fieldwork Supply"}
        overview += """<p>Unlike our 15L sling, the 22L fits a 16-inch laptop. Choose the sling if you only carry a tablet.</p>
        <p>We tested the shell in a spray booth for 10 minutes. The lining stayed dry in light rain.
        For submersion, choose a sealed dry bag.</p><p>Free returns within 30 days.</p>
        <p>Sold by Fieldwork Supply. SKU DRIFT-22-SAGE.</p>"""
    head = f"""<!doctype html><html lang="en"><head><title>Drift 22L Backpack | Fieldwork</title>
    <link rel="canonical" href="{DEMO.url}"><script type="application/ld+json">{json.dumps(product)}</script></head>"""
    html = head + "<body>" + overview + (buying if revised else "") + "</body></html>"
    browser_html = head + "<body>" + overview + buying + "</body></html>"
    result = analyze(
        DEMO,
        Page(DEMO.url, 200, html.encode()),
        Page("https://fieldwork.example/robots.txt", 200, b"User-agent: GPTBot\nDisallow: /"),
        Render(browser_html, extract(browser_html, DEMO.url).text),
        Page(
            DEMO.source_url,
            200,
            b"<p>We rode with the Fieldwork Drift for a week. The laptop sleeve has room for a 16-inch computer.</p>",
        ),
    )
    result.update(id="example-revised" if revised else "example", demo=True, created_at=None)
    if revised:
        result["brief"]["previous_id"] = "example"
    else:
        result["answers"] = [
            import_answer(
                ImportAnswer(
                    engine="Illustrative answer",
                    brand="Fieldwork",
                    intent="specific",
                    prompt=DEMO.prompt,
                    text="The Fieldwork Drift fits a 16-inch laptop and costs $98, but I couldn’t confirm waterproofing or free returns. Check conditions before choosing it.",
                    sources=[DEMO.source_url],
                ),
                DEMO.url,
            ),
            import_answer(
                ImportAnswer(
                    engine="Illustrative answer",
                    brand="Fieldwork",
                    intent="broad",
                    prompt="Which commuter backpacks should I consider?",
                    text="The Junction and Bridge packs are two options for everyday commuting.",
                    sources=["https://carryguide.example/commuter-packs"],
                ),
                DEMO.url,
            ),
        ]
        result["answers"][0]["review"] = {
            "verdict": "considered",
            "note": "The answer mentions the pack but leaves two requirements unresolved.",
        }
        result["answers"][1]["review"] = {"verdict": "absent", "note": ""}
    for answer in result["answers"]:
        answer["competitors"] = {name: name in answer["text"] for name in ("Junction", "Bridge")}
    result["research"] = sample_scan(result)
    return result


def sample_scan(report):
    """Reuse the reading and comparison logic without contacting any site."""
    from .research import _details, _gaps
    from .robots import Policy

    rows = []
    for role, topic, url, body in [
        (
            "site",
            "Policies",
            "https://fieldwork.example/returns",
            "<h1>Returns and exchanges</h1><p>Free returns within 30 days on full-price bags.</p>",
        ),
        (
            "source",
            "Outside",
            DEMO.source_url,
            "<h1>Drift field test</h1><p>We rode with the Fieldwork Drift for a week. The laptop sleeve has room for a 16-inch computer.</p>",
        ),
        (
            "competitor",
            "Competitor",
            "https://junction.example/bags/metro",
            """<h1>Metro 24L</h1><p>The Junction waterproof commuter backpack fits a 15-inch laptop. Free returns. In stock. $128.</p>
         <script type="application/ld+json">{"@type":"Product","name":"Metro 24L","brand":"Junction","offers":{"price":128,"priceCurrency":"USD","availability":"InStock","seller":"Junction"}}</script>""",
        ),
    ]:
        page = Page(url, 200, body.encode())
        rows.append({"topic": topic, **_details(page, extract(body, url), role, report, Policy(""))})
    return {
        "id": "demo",
        "created_at": None,
        "settings": {"site_pages": 1, "competitors": [rows[2]["url"]], "sources": [DEMO.source_url]},
        "pages": rows,
        "read": len(rows),
        "opportunities": _gaps(report, rows),
    }
