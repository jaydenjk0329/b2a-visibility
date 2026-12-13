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
