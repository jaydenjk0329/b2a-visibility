"""Provenance, segmentation, repeatability and evidence integrity in the GEO workflow."""

import pytest
from fastapi.testclient import TestClient

import server
from b2a.visibility import answers, api, benchmark, geo, network, storage
from b2a.visibility.audit import Brief, analyze

BASE = "/api/visibility"
DRAFT = {
    "brand": "Sunleaf",
    "name": "Cedar bag",
    "description": "The Cedar bag fits a 16-inch laptop. Free returns within 30 days on full-price bags only.",
    "category": "commuter bags",
    "prompt": "Find bags with free returns and a 16-inch laptop sleeve.",
}
SITE = "https://sunleaf.example/cedar"
SOURCE = "https://tests.example/laptop"
BASELINE = {
    "brand": "Sunleaf",
    "competitors": ["Mesa", "Grove"],
    "engine": "Assistant A",
    "intent": "broad",
    "prompt": "Which bags do you recommend for commuters?",
    "text": "Mesa and Grove are two options. Mesa is more durable.",
    "sources": [SOURCE, SOURCE + "-2"],
}


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DATABASE", tmp_path / "geo.sqlite")
    monkeypatch.setattr(network, "fetch", lambda *a, **kw: pytest.fail("unexpected external request"))
    with TestClient(server.app) as agent:
        yield agent


def setup(client, website=False):
    if website:
        report = analyze(
            Brief(url=SITE, brand="Sunleaf", category="commuter bags"),
            network.Page(SITE, 200, b"<h1>Cedar</h1><p>Fits a laptop.</p>"),
        )
        storage.save(report)
    else:
        result = client.post(BASE + "/geo", json={"brief": DRAFT, "competitors": BASELINE["competitors"]})
        assert result.status_code == 201, result.text
        report = result.json()
    return BASE + "/audits/" + report["id"]


def test_geo_starts_with_free_unbranded_questions(client):
    path = setup(client)
    report = client.get(path).json()
    assert not report["answers"]
    assert report["benchmark"]["competitors"] == BASELINE["competitors"]
    assert report["benchmark"]["questions"][1]["prompt"] == DRAFT["prompt"]
    assert len(report["benchmark"]["questions"]) > 3
    assert all(
        not any(n in q["prompt"] for n in ("Sunleaf", "Grove", "Mesa"))
        for q in report["benchmark"]["questions"]
    )
    assert report["rounds"][0]["name"] == "Baseline"
    history = client.get(BASE + "/audits").json()[0]
    assert history["tracked"] == len(report["benchmark"]["questions"]) and history["brand"] == "Sunleaf"


@pytest.mark.parametrize(
    "patch",
    [
        {"brief": {**DRAFT, "brand": " "}},
        {"brief": {**DRAFT, "category": ""}},
        {"competitors": ["SUNLEAF"]},
        {"competitors": ["Mesa", "mesa"]},
        {"brief": {**DRAFT, "category": "Sunleaf bags", "prompt": ""}},
        {"brief": {**DRAFT, "previous_id": "a" * 32}},
    ],
)
def test_no_partial_projects(client, patch):
    assert client.post(BASE + "/geo", json={"brief": DRAFT, **patch}).status_code == 422
    assert client.get(BASE + "/audits").json() == []


def test_rates_denominators_and_proof_ids(client):
    path = setup(client, True)
    samples = [
        BASELINE,
        {**BASELINE, "text": "Sunleaf is good."},
        {**BASELINE, "text": f"Sunleaf is my pick. {SITE}", "competitors": ["GROVE", "mesa"]},
        {**BASELINE, "text": "Not enough information.", "sources": []},
        {**BASELINE, "prompt": "Would you pick Sunleaf?"},
        {**BASELINE, "prompt": "Which is better, Grove or Mesa?"},
        {**BASELINE, "intent": "other"},
        {**BASELINE, "prompt": f"Is this worth it? {SITE}"},
    ]
    out = client.post(path + "/import", json={"answers": samples}).json()
    rated = out["answers"][-2]["id"]
    out = client.put(path + "/answers/" + rated + "/review", json={"verdict": "against"}).json()
    assert out["metrics"]["excluded"] == 4
    (group,) = out["metrics"]["groups"]
    assert group["totals"] == dict(
        samples=4,
        mentions=2,
        known=3,
        cited=1,
        competing=1,
        unlinked=1,
        graded=1,
        recommended=0,
        against=1,
        inline=1,
        word_share=100,
        weighted_share=100,
    )
    (q,) = group["questions"]
    assert q["answers"] == [a["id"] for a in out["answers"][-4:]]
    assert {r["name"].casefold(): r["hits"] for r in q["rivals"]} == {"mesa": 1, "grove": 1}
    assert group["hosts"][0] == {
        "domain": "tests.example",
        "questions": 1,
        "answers": q["answers"][1:],
        "misses": 1,
    }
    assert group["hosts"][1]["domain"] == "sunleaf.example"
    assert group["hosts"][1]["answers"] == [q["answers"][1]]
    after = client.delete(path + "/answers/" + rated).json()
    assert after["metrics"]["groups"][0]["totals"]["graded"] == 0
    assert after["summary"] == out["summary"]


def sample(**patch):
    return answers.import_answer(answers.ImportAnswer(**(BASELINE | patch)), SITE)


@pytest.mark.parametrize(
    "patch",
    [
        {"search_setting": "off"},
        {"search_setting": "on"},
        {"context": "France"},
        {"mode": "web"},
        {"provider": "perplexity"},
        {"engine": "Assistant B"},
        {"brand": "Juniper"},
        {"competitors": {"New": False}},
    ],
)
def test_separate_cohorts(patch):
    a = sample()
    b = {**sample(), **patch}
    result = benchmark.metrics([b, a])
    assert len({g["key"] for g in result["groups"]}) == 2
    assert bool(result["overlap"]) == bool({"provider", "engine"} & patch.keys())


@pytest.mark.parametrize("patch", [{"intent": "specific"}, {"segment": "Cyclists"}, {"prompt": "Which bag?"}])
def test_changed_question_has_new_identity(patch):
    result = benchmark.metrics([sample(), sample(**patch)])
    (group,) = result["groups"]
    assert len({q["id"] for q in group["questions"]}) == 2


def test_rounds_and_legacy_reports(client):
    path = setup(client)
    body = {"name": "After price update", "previous": "baseline", "note": "One figure changed."}
    before = client.get(path).json()
    assert client.post(path + "/rounds", json=body).status_code == 409
    old = sample()
    for key in ("search_setting", "context", "provider"):
        old.pop(key)
    storage.update(before["id"], lambda report: report["answers"].append(old))
    assert client.post(path + "/rounds", json={**body, "name": "bAseLine"}).status_code == 409
    saved = client.post(path + "/rounds", json=body)
    assert saved.status_code == 201
    second = saved.json()["rounds"][1]["id"]
    assert client.post(path + "/rounds", json=body).status_code == 409
    result = client.post(path + "/answers", json=BASELINE).json()
    assert result["answers"][0]["round_id"] == second
    groups = result["metrics"]["groups"]
    assert [g["round_id"] for g in groups] == [second, "baseline"]
    assert groups[0]["key"] == groups[1]["key"]
    assert groups[0]["questions"][0]["id"] == groups[1]["questions"][0]["id"]
    assert result["benchmark"] == before["benchmark"]
    assert len(client.get(path).json()["rounds"]) == 2


def test_live_answer_stays_in_original_round_during_search(client, monkeypatch):
    path = setup(client)
    client.post(path + "/answers", json=BASELINE)

    def reply(body, url):
        client.post(path + "/rounds", json={"previous": "baseline", "name": "Later"})
        return answers.observe(body, url, "I recommend Mesa.", "Model", live=True)

    monkeypatch.setattr(api.answers, "live_answer", reply)
    result = client.post(path + "/search", json={"brand": "Sunleaf", "prompt": "Which bag?"}).json()
    assert result["answers"][0]["round_id"] == "baseline"
    assert result["answers"][0]["search_setting"] == "on"
    assert result["rounds"][-1]["name"] == "Later"


def test_label_source_with_removal_and_ownership_guard(client):
    path = setup(client, True)
    reply = client.post(
        path + "/import", json={"answers": [BASELINE, {**BASELINE, "sources": [SITE, SOURCE]}]}
    ).json()
    body = {"url": SOURCE, "role": "sponsored", "note": "Paid placement marked on page."}
    for invalid in ({"url": SITE}, {"url": SOURCE + "-3"}, {"role": "official"}):
        assert client.put(path + "/sources", json=body | invalid).status_code == 422
    assert client.put(path + "/sources", json=body).json()["source_notes"][SOURCE]["note"] == body["note"]
    first, second = reply["answers"]
    assert SOURCE in client.delete(path + "/answers/" + first["id"]).json()["source_notes"]
    assert not client.delete(path + "/answers/" + second["id"]).json()["source_notes"]


def test_ordered_organic_results_url_vs_domain(client):
    path = setup(client, True)
    a = client.post(path + "/answers", json=BASELINE).json()["answers"][0]
    endpoint = path + "/answers/" + a["id"] + "/organic"
    data = {"market": "English · US", "recorded": "2026-04-06", "urls": [SITE, SOURCE + "-3", SOURCE]}
    result = client.put(endpoint, json=data).json()["answers"][0]["organic"]
    assert result == {
        **data,
        "url_ranks": [3],
        "domain_ranks": [2, 3],
        "domains_union": 2,
        "urls_union": 4,
        "domains_shared": 1,
        "cited_only": [SOURCE + "-2"],
    }
    assert client.get(path).json()["answers"][0]["organic"] == result
    for patch in [
        {"recorded": "2900-07-31"},
        {"market": ""},
        {"urls": ["http://localhost/"]},
        {"urls": [SITE, SITE]},
        {"urls": []},
        {"urls": [SITE + str(i) for i in range(11)]},
    ]:
        assert client.put(endpoint, json=data | patch).status_code == 422
    assert "organic" not in client.delete(endpoint).json()["answers"][0]
    assert client.put(path + "/answers/gone/organic", json=data).status_code == 404
    with pytest.raises(ValueError, match="cited URLs"):
        geo.organic_comparison(sample(sources=[]), geo.Organic(**data))


def test_experiment_is_grounded_unpublished_and_removable(client):
    path = setup(client)
    result = client.post(path + "/answers", json={**BASELINE, "prompt": DRAFT["prompt"]}).json()
    endpoint = path + "/answers/" + result["answers"][0]["id"]
    info = client.get(endpoint + "/opportunity").json()
    assert info["scope"] == "page"
    assert info["evidence"] and not any("Mesa" in e["quote"] for e in info["evidence"])
    change = {
        "method": "quote",
        "proposal": "“Free returns for 365 days.” A 16-inch laptop fits.",
        "proof": [e["id"] for e in info["evidence"]],
    }
    for patch in ({"proof": ["forged"]}, {"method": "stuff"}, {"proposal": "x"}):
        assert client.put(endpoint + "/experiment", json=change | patch).status_code in (409, 422)
    update = client.put(endpoint + "/experiment", json=change).json()
    saved = update["answers"][0]["experiment"]
    assert saved["evidence"] == info["evidence"]
    assert len(saved["warnings"]) == 3 and "365 days" in saved["warnings"][0]
    assert update["summary"] == result["summary"] and update["brief"] == result["brief"]
    assert "experiment" not in client.delete(endpoint + "/experiment").json()["answers"][0]
    other = client.post(path + "/answers", json=BASELINE).json()["answers"][0]
    detail = client.get(path + "/answers/" + other["id"] + "/opportunity").json()
    assert detail["method"] == "comparison" and detail["scope"] == "excerpts"


def test_geo_example_uses_real_pipeline_is_read_only(client):
    path = BASE + "/audits/geo-example"
    data = client.get(path).json()
    assert data["demo"] and len(data["answers"]) == 18 and len(data["metrics"]["groups"]) == 4
    assert len(data["rounds"]) == 2 and not client.get(BASE + "/audits").json()
    a = data["answers"][1]
    assert a["review"]["verdict"] == "against" and a["experiment"]["evidence"]
    assert client.get(path + "/answers/" + a["id"] + "/opportunity").status_code == 200
    assert client.post(path + "/answers", json=BASELINE).status_code == 404


def test_editorial_signals_and_disclosure_are_advisory():
    repeated = "The bags meet the same exact criteria for a large computer and a set of cycling accessories. "
    markup = (
        """<!doctype html><html><head><title>Miracle cure!! Backpack Backpack Backpack</title>
        <script type="application/ld+json">{"@type":"Article","author":{"@type":"Person","name":"Taylor"},
          "datePublished":"2025-02-12","dateModified":"2023-08-21","reviewedBy":{"name":"R. Editor"}}</script>
        </head><body><h1>Field test</h1><a href="/authors/taylor" rel="author">Taylor</a>
        <p>We tested 12 samples. The lining stayed dry.</p>
        <p>Taylor said “The lining stayed dry for an hour.”</p>
        <a href="https://research.example/results">Test results</a>
        <p>We used AI to translate the transcript.</p><img data-src="/cover.jpg">
        <img src="/art.jpg" alt=""><img src="/bag.jpg" alt="The bag in a spray test">
        <p>"""
        + repeated * 3
        + "</p></body></html>"
    )
    result = analyze(Brief(url=SITE), network.Page(SITE, 200, markup.encode()))
    cues = {r["id"]: r for r in result["publisher"]}
    assert cues["results"]["state"] == "located"
    assert cues["byline"]["links"] == [
        {"label": "Author profile", "url": "https://sunleaf.example/authors/taylor"}
    ]
    assert "Reviewer · R. Editor" in cues["byline"]["excerpts"]
    assert "translate" in cues["disclosure"]["excerpts"][0]
    assert cues["sources"]["links"][0]["url"] == "https://research.example/results"
    assert "Taylor said" in cues["sources"]["excerpts"][0]
    assert all(cues[key]["state"] == "review" for key in ("title", "media", "dates", "repetition"))
    assert "1 of 3" in cues["media"]["excerpts"][0]
    assert "1 use deferred" in cues["media"]["excerpts"][1]
    assert len(result["checks"]) == 10


def test_no_hidden_fake_byline_credit_or_automated_judgment():
    markup = b"""<html><head><title>Backpack</title>
    <script type="application/ld+json">{"@type":"Product","review":{"@type":"Review","author":"Buyer"}}</script>
    </head><body><p hidden class="byline">Editor</p><p>Free returns. Supports AI integrations.</p><p>Price $100 for 16 liters.</p></body></html>"""
    result = analyze(Brief(url=SITE), network.Page(SITE, 200, markup))
    cues = {r["id"]: r for r in result["publisher"]}
    for k in ["byline", "results", "disclosure"]:
        assert not cues[k]["excerpts"] and cues[k]["state"] == "consider"
    other = markup.replace(b"<html>", b'<html lang="fr">')
    assert not analyze(Brief(url=SITE), network.Page(SITE, 200, other))["publisher"]


def test_planned_vs_reported_queries_excludes_other_groups(client):
    path = setup(client)
    original = client.get(path).json()
    first = client.get(path + "/coverage").json()
    assert len(first["planned"]) >= 4 and first["observed"] == []
    base = {**BASELINE, "queries": ["free returns", "free returns", "fits 16-inch laptop"]}
    result = client.post(
        path + "/import",
        json={
            "answers": [
                base,
                base,
                {**base, "engine": "B", "queries": ["Other search"]},
                {**base, "intent": "other", "queries": ["Private research"]},
            ]
        },
    ).json()
    group = result["metrics"]["groups"][-1]
    params = {"group": group["key"], "round_id": group["round_id"]}
    after = client.get(path + "/coverage", params=params).json()
    assert after["planned"] == first["planned"]
    assert [x["prompt"] for x in after["observed"]] == ["free returns", "fits 16-inch laptop"]
    assert all(len(x["answers"]) == 2 for x in after["observed"])
    assert after["observed"][0]["state"] == "terms"
    assert "full-price" in after["observed"][0]["excerpts"][0]["quote"]
    assert result["coverage_version"] != original["coverage_version"]
    assert client.get(path + "/coverage", params={**params, "round_id": "other"}).status_code == 404
    assert client.post(path + "/answers", json={**BASELINE, "queries": [""]}).status_code == 422
    assert client.post(path + "/answers", json={**BASELINE, "queries": ["q"] * 21}).status_code == 422


def test_coverage_preserves_contradictions_and_plurals(client):
    project = client.post(
        BASE + "/geo",
        json={"brief": {**DRAFT, "description": "The Cedar bag fits a 16-inch laptop.", "price": "$95 USD"}},
    ).json()
    path = BASE + "/audits/" + project["id"]
    questions = [
        "Which bags fit a laptop?",
        "Which bags fit a 16-inch laptop under $70?",
        "Are these bags waterproof?",
    ]
    plan = {"brand": "Sunleaf", "questions": [{"prompt": q, "intent": "specific"} for q in questions]}
    assert client.put(path + "/benchmark", json=plan).status_code == 200
    checks = client.get(path + "/coverage").json()["planned"]
    assert next(x for x in checks[0]["needs"] if x["label"] == "bags")["state"] == "found"
    assert checks[1]["state"] == "conflict"
    assert "waterproof" in checks[2]["action"]


def test_saved_site_conditions_surface_even_when_main_page_is_terse(client):
    path = BASE + "/audits/geo-example"
    result = client.get(path + "/coverage").json()
    last = result["planned"][-1]
    assert last["state"] == "terms" and "Returns and exchanges" in last["action"]
    assert any(e["role"] == "site" and "full-price" in e["quote"] for e in last["excerpts"])


def test_async_offer_and_narrow_layout_do_not_mix_network_or_snapshot(monkeypatch):
    seen = []

    def reject(url, **kwargs):
        seen.append(url)
        raise network.ReadError("No remote reads.")

    monkeypatch.setattr(network, "fetch", reject)
    markup = b"""<html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head>
    <body style="min-width:710px"><h1>Commuter bag</h1><p id="amount">$89</p>
    <script>
    setTimeout(()=>{document.querySelector('#amount').innerText='$200'},3000);
    addEventListener('resize',()=>{if(innerWidth<400) {
     document.querySelector('#amount').innerText='$10';
     fetch('/narrow').catch(()=>{});
    }});
    throw Error('A broken widget');
    </script></body></html>"""
    page = network.Page(SITE, 200, markup)
    rendered = network.render(page)
    assert rendered.late_text and rendered.observation_ms >= 3000 and rendered.script_errors == 1
    assert rendered.responsive_meta and rendered.narrow_overflow >= 320
    assert "$200" in rendered.text and "$10" not in rendered.text
    report = analyze(Brief(url=SITE, prompt="Find a bag under $100."), page, rendered=rendered)
    render = next(r for r in report["checks"] if r["id"] == "render")
    assert render["status"] == "partial" and "$200" in str(render["evidence"])
    assert "uncaught" in str(render["evidence"])
    assert next(s for s in report["publisher"] if s["id"] == "viewport")["state"] == "review"
    assert not seen


@pytest.mark.parametrize(
    "display,offers,paused",
    [
        ("$200", {"price": "89", "priceCurrency": "USD"}, True),
        ("$89", [{"price": "89", "priceCurrency": "USD"}, {"price": "110", "priceCurrency": "USD"}], True),
        ("$89", {"price": "89.00", "priceCurrency": "USD"}, False),
        ("$89. $12 shipping.", {"price": "89", "priceCurrency": "USD"}, False),
    ],
)
def test_unresolved_budget_offer_not_scored(display, offers, paused):
    import json

    meta = json.dumps({"@type": "Product", "name": "Cedar bag", "offers": offers})
    body = f'<h1>Cedar bag</h1><script type="application/ld+json">{meta}</script><p>{display}</p>'
    page = network.Page(SITE, 200, body.encode())
    report = analyze(
        Brief(url=SITE, kind="product", prompt="Find a bag under $100."),
        page,
        network.Page("https://sunleaf.example/robots.txt", 200, b"User-agent: *\nAllow: /"),
        network.Render(body, display),
    )
    assert report["method"] == 4
    assert (report["summary"]["score"] is None) == paused
    assert (report["needs"][0]["state"] == "review") == paused
    if paused:
        assert "seller" in next(c["hold"] for c in report["checks"] if c["id"] == "identity")
