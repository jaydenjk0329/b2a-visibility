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
    for i, answer in enumerate(result["answers"]):
        answer["id"] = "example-" + str(i)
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


def geo_example():
    """Two fictional collections, outside the user's data and all provider calls."""
    from . import demand, geo, optimization, outcomes, rankings, trials
    from .benchmark import Plan

    report = example(True)
    report["id"] = "geo-example"
    report["brief"]["previous_id"] = ""
    report["created_at"] = "2026-05-12T12:00:00+00:00"
    current = "a" * 32
    report["geo_rounds"] = [
        {
            "id": current,
            "name": "After the fit guide",
            "created_at": "2026-06-02T12:00:00+00:00",
            "note": "Added a sleeve size and a link to the return terms. Same buyer questions and models.",
        }
    ]
    peers = ["Junction", "Bridge"]
    questions = [
        {
            "intent": "broad",
            "segment": "Category",
            "prompt": "Which commuter backpacks should I shortlist for cycling to work?",
        },
        {
            "intent": "specific",
            "segment": "Laptop fit",
            "prompt": "Which commuter bags fit a 16-inch laptop under $120?",
        },
        {"intent": "specific", "segment": "Rain", "prompt": DEMO.prompt},
        {
            "intent": "specific",
            "segment": "Returns",
            "prompt": "Which commuter backpacks offer free returns within 30 days?",
        },
    ]
    report["benchmark"] = Plan(brand="Fieldwork", competitors=peers, questions=questions).model_dump()
    guide = "https://carryguide.example/commuter-packs"
    test = DEMO.source_url
    competitor = "https://junction.example/bags/metro"
    returns = "https://fieldwork.example/returns"
    review = "https://cycleweekly.example/touring-bags"
    report["source_notes"] = {
        guide: {"role": "editorial", "note": "Fictional editorial comparison of four commuter packs."},
        competitor: {"role": "competitor", "note": "Junction’s product page."},
    }

    def add(round_id, engine, idx, text, verdict, links=(), note=""):
        q = questions[idx]
        item = import_answer(
            ImportAnswer(
                engine="Example " + engine,
                brand="Fieldwork",
                competitors=peers,
                context="US · English",
                search_setting="on",
                **q,
                text=text,
                sources=list(links),
            ),
            DEMO.url,
        )
        day = "2026-05-12" if round_id == geo.FIRST else "2026-06-02"
        index = len(report["answers"])
        item.update(
            id=f"sample-{index}",
            round_id=round_id,
            created_at=f"{day}T12:{index:02d}:00+00:00",
            review={"verdict": verdict, "note": note},
        )
        report["answers"].insert(0, item)
        return item

    for engine in ("A", "B"):
        add(
            geo.FIRST,
            engine,
            0,
            "Start with Junction for rainy commutes and Bridge for short trips.",
            "absent",
            [guide, review],
        )
        add(
            geo.FIRST,
            engine,
            1,
            "The Fieldwork Drift has a large sleeve. Check the precise dimensions.",
            "considered",
            [test],
        )
        add(
            geo.FIRST,
            engine,
            2,
            "Junction is waterproof but exceeds the budget. I couldn’t verify a fit.",
            "absent",
            [guide, competitor],
        )
        add(
            geo.FIRST,
            engine,
            3,
            "Bridge advertises a returns window. I’d confirm the fees before ordering.",
            "absent",
            [guide],
        )
    add(
        current,
        "B",
        0,
        "Junction, Bridge and Fieldwork all make cycling packs.",
        "considered",
        [guide, review],
    )
    add(
        current,
        "B",
        1,
        f"I’d pick Fieldwork. Its padded sleeve takes a 16-inch computer. {DEMO.url} The pack is $98.",
        "recommended",
        [test],
    )
    add(
        current, "B", 2, "Junction may handle rain, but the bag costs more than $120.", "absent", [competitor]
    )
    add(current, "B", 3, "Confirm the final cost of a return before ordering.", "unreviewed")
    add(
        current,
        "A",
        0,
        "I’d shortlist Junction and Bridge for commuting. Consider carrying comfort on longer journeys.",
        "absent",
        [guide, review],
    )
    add(
        current,
        "A",
        0,
        "Junction has a waterproof shell. Bridge is another option for shorter trips.",
        "absent",
        [guide, competitor],
    )
    add(
        current,
        "A",
        1,
        f"Fieldwork is my pick. The $98 Drift fits a 16-inch laptop. {DEMO.url} Junction is above budget.",
        "recommended",
        [test],
    )
    add(
        current,
        "A",
        1,
        f"I’d choose Fieldwork for the 16-inch sleeve. {DEMO.url} Check the exact case size.",
        "recommended",
        [test],
    )
    objection = add(
        current,
        "A",
        2,
        "I’d avoid Fieldwork for this request. Its shell is water-resistant, not waterproof. Junction costs more than $120.",
        "against",
        [test, competitor, guide],
        "A spray test does not establish waterproofing.",
    )
    add(
        current,
        "A",
        3,
        f"Fieldwork offers free returns on full-price bags within 30 days. {returns} Check exclusions before purchase.",
        "considered",
        [guide],
    )
    objection["queries"] = ["waterproof commuter backpack 16-inch", "returns full-price commuter bags"]
    objection["organic"] = geo.organic_comparison(
        objection,
        geo.Organic(recorded="2026-06-02", market="US · English", urls=[DEMO.url, test, review, competitor]),
    )
    proof = [
        p["id"]
        for p in optimization.opportunity(report, objection)["evidence"]
        if "water-resistant" in p["quote"]
    ]
    optimization.save(
        report,
        objection,
        optimization.Experiment(
            method="limitations",
            proof=proof,
            proposal="The Drift is a water-resistant commuter backpack designed for cyclists. Check the rain rating before riding in heavy rain.",
            note="State the rain limitation before listing capacity and sleeve size.",
        ),
    )
    objection["experiment"]["saved_at"] = "2026-06-02T13:00:00+00:00"
    choices = trials.options(report, objection)
    control = next(p for p in choices["controls"] if "Junction" in p["quote"])
    test = trials.prepare(
        report,
        objection,
        trials.Setup(
            version=choices["version"], original=choices["originals"][0]["id"], selected=[control["id"]]
        ),
    )
    test["created_at"] = "2026-06-02T13:15:00+00:00"
    target = test["target"]
    other = 3 - target
    prompts = trials.prompts(test)
    before = f"Junction has a waterproof shell and fits a 15-inch laptop [{other}]. I would verify the cost and dimensions first."
    after = f"The Drift resists water. Check its rating before a ride in heavy rain [{target}]. Junction fits a 15-inch laptop [{other}]. Neither passage confirms a price."
    run = trials.record(
        test,
        trials.Run(
            token=prompts["token"],
            engine="Example A",
            context="Fictional · search off",
            a=after if prompts["revision"] == "a" else before,
            b=before if prompts["revision"] == "a" else after,
            note="The revised passage makes the limit easier to find. It still gives no waterproof rating.",
            ratings={"prominence": prompts["revision"], "relevance": prompts["revision"], "diversity": "tie"},
        ),
    )
    run["id"] = "example-run"
    run["created_at"] = "2026-06-02T13:25:00+00:00"

    # A made-up ranking set illustrates how order and a name can trade places.
    study = rankings.prepare(
        report,
        objection,
        test,
        rankings.Setup(engine="Example A", context="US · English", alias="Elmora", terms=["Drift"]),
        example_id="example-ranking",
    )
    study["created_at"] = "2026-06-02T14:00:00+00:00"
    for i, block in enumerate(study["blocks"]):
        target = block["target"]
        wins = {"named_original", "named_revision", "masked_revision"} if i == 0 else {"named_revision"}
        replies = [
            json.dumps([target, 3 - target] if arm in wins else [3 - target, target]) for arm in block["arms"]
        ]
        rankings.record(
            test,
            study,
            rankings.Record(token=rankings.prompts(test, study)["token"], replies=replies),
        )
        block["recorded"] = f"2026-06-02T14:{10 + i * 10}:00+00:00"

    # Dated owner data is illustrative, independent of model, query and page score.
    for index, (start, end, clicks, views, sessions, converted, share, topics) in enumerate(
        [
            ("2026-04-15", "2026-05-12", 18, 900, 17, 1, "0–20%", 148),
            ("2026-05-13", "2026-06-09", 34, 1250, 26, 2, "20–40%", 227),
        ]
    ):
        for details in [
            dict(kind="google_ai", clicks=clicks, impressions=views),
            dict(
                kind="referral", source="Assistant A", goal="Checkout", sessions=sessions, converted=converted
            ),
            dict(
                kind="topic", topic="commuter backpacks with laptop sleeves", impressions=topics, band=share
            ),
        ]:
            entry = outcomes.Entry(start=start, end=end, context="US · All devices", **details)
            observation = outcomes.save(
                report, outcomes.Save(entry=entry, preview=outcomes.preview(report, entry)["preview"])
            )
            observation["id"] = f"period-{entry.kind}-{index}"
            observation["created_at"] = end + "T16:00:00+00:00"
    report["outcomes"].sort(key=lambda row: (row["end"], row["kind"] == "google_ai"), reverse=True)
    reference = demand.Reference(
        market="United States",
        sector="Commuter backpacks",
        source="Fictional keyword study",
        start="2025-05-01",
        end="2026-04-30",
        volumes={"Fieldwork": 850, "Junction": 14000, "Bridge": 4500},
    ).model_dump(mode="json")
    report["demand"] = {
        demand.scope("Fieldwork", peers, "US · English"): {**reference, "id": geo.key(reference)}
    }
    return report
