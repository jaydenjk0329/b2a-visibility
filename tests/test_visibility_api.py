"""Exercise real HTTP contracts with isolated data and no provider/network calls."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import openai
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

import server
from b2a import persona_edit, product_page, session, sim
from b2a.visibility import answers, network, storage
from b2a.visibility.api import _slots
from b2a.visibility.feed import FeedRow

API = "/api/visibility"
AUDITS = API + "/audits"
DRAFT = {
    "name": "Bridge Tote",
    "brand": "Fieldwork",
    "description": "A durable carryall for cyclists. Fits a 15-inch laptop.",
    "price": "$80",
    "kind": "product",
    "prompt": "Find a tote under $100 that fits a laptop.",
}
QUESTION = {
    "intent": "broad",
    "brand": "Fieldwork",
    "competitors": ["Delta", "Grove"],
    "prompt": "Which bags would you suggest for a commuter?",
}
FEED = {
    "item_id": "TOTE-001",
    "title": "Bridge Tote",
    "description": "A canvas tote for commuters.",
    "brand": "Fieldwork",
    "seller_name": "Supply shop",
    "url": "https://fieldwork.example/tote",
    "image_url": "https://fieldwork.example/image.jpg",
    "price": "80.00 USD",
    "availability": "in_stock",
    "gtin": "09506000134352",
}


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DATABASE", tmp_path / "workspace.sqlite")
    monkeypatch.setattr(product_page, "PRODUCTS", tmp_path / "products")
    monkeypatch.setattr(sim, "SIMS", tmp_path / "sims")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("PERPLEXITY_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setattr(network, "_get", lambda *a, **kw: pytest.fail("unexpected network call"))
    with TestClient(server.app) as client:
        yield client


def create(client, **patch):
    response = client.post(AUDITS, json={**DRAFT, **patch})
    assert response.status_code == 201, response.text
    item = response.json()
    return AUDITS + "/" + item["id"], item


def test_settings_do_not_disclose_credentials(client, monkeypatch):
    for key in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.setenv(key, "test-value-only")
    data = client.get(API + "/settings")
    assert "test-value-only" not in data.text
    assert data.json()["web_search"] and data.json()["shoppers"]


def test_reports_and_checklist_progress_survive_reload_and_do_not_change_scores(client):
    path, original = create(client)
    before = original["summary"]
    action = path + "/tasks/proof"
    assert client.put(action, json={"completed": True}).json()["completed"] == ["proof"]
    assert client.put(action, json={"completed": True}).json()["completed"] == ["proof"]
    assert client.get(path).json()["summary"] == before
    assert client.get(AUDITS).json()[0]["completed"] == 1
    assert client.put(path + "/tasks/niche", json={"completed": True}).status_code == 404
    assert client.put(path + "/tasks/missing", json={"completed": True}).status_code == 404
    assert client.put(action, json={"completed": False}).json()["completed"] == []
    newer_path, newer = create(client, description="We tested this for 10 days. Made for commuters.")
    assert newer["brief"]["previous_id"] == original["id"]
    assert client.get(path).json() == original
    assert client.delete(path).status_code == 204
    assert client.get(path).status_code == client.delete(path).status_code == 404
    assert client.get(newer_path).status_code == 200
    assert len(client.get(AUDITS).json()) == 1


def test_example_is_read_only(client):
    demo = AUDITS + "/example"
    assert client.get(demo).json()["demo"]
    assert client.get(demo + "-revised").json()["demo"]
    assert client.get(AUDITS).json() == []
    assert client.put(demo + "/tasks/proof", json={"completed": True}).status_code == 404
    assert client.post(demo + "/search", json=QUESTION).status_code == 404
    assert client.delete(demo).status_code == 404


def test_reader_errors_and_overload_do_not_create_phantom_audits(client, monkeypatch):
    url = "https://shop.example.org/p"
    assert client.post(AUDITS, json={"url": "http://10.0.0.1/"}).status_code == 422

    def fail(*a, **kw):
        raise network.ReadError("No HTML here.")

    monkeypatch.setattr(network, "fetch", fail)
    assert client.post(AUDITS, json={"url": url}).status_code == 502
    monkeypatch.setattr(network, "fetch", lambda *a, **kw: network.Page(url, 200, b"%pdf", "application/pdf"))
    assert client.post(AUDITS, json={"url": url}).status_code == 502
    with _slots, _slots, _slots:
        assert client.post(AUDITS, json=DRAFT).status_code == 429
    assert client.get(AUDITS).json() == []


def test_new_report_is_bound_to_same_target_and_site_reports_omit_raw_html(client, monkeypatch):
    url = "https://shop.example.org/p"
    html = b"<h1>A pack for commuters</h1><script>hidden_private_text</script>"
    monkeypatch.setattr(
        network,
        "fetch",
        lambda u, **kw: network.Page(u, 200, html) if u == url else network.Page(u, 404, b""),
    )
    monkeypatch.setattr(network, "render", lambda page, **kwargs: network.Render())
    response = client.post(AUDITS, json={"url": "shop.example.org/p"})
    assert response.status_code == 201
    assert "hidden_private_text" not in response.text
    original = response.json()
    assert original["url"] == url
    assert (
        client.post(AUDITS, json={"url": "other.example.org", "previous_id": original["id"]}).status_code
        == 422
    )
    assert not client.post(AUDITS, json={"url": url}).json()["brief"]["previous_id"] == ""
    assert client.post(AUDITS, json={**DRAFT, "previous_id": "0" * 32}).status_code == 404


def test_progress_and_answers_are_atomic(client):
    _, report = create(client)

    def save(i):
        storage.update(report["id"], lambda r: r["answers"].append({"id": str(i)}))

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(save, range(16)))
    assert {a["id"] for a in storage.get(report["id"])["answers"]} == {str(i) for i in range(16)}
    assert client.get(AUDITS).json()[0]["answers"] == 16


def test_free_imports_keep_mentions_and_official_links_distinct(client):
    path, report = create(client)
    saved = client.post(
        path + "/answers",
        json={
            **QUESTION,
            "engine": "Example AI",
            "text": "Fieldwork and Grove are options. https://reddit.com/r/bags",
        },
    ).json()
    answer = saved["answers"][0]
    assert answer["mentioned"] and not answer["prompted"] and answer["cited"] is None
    assert answer["competitors"] == {"Grove": True, "Delta": False}
    assert answer["sources"][0]["group"] == "community"
    assert report["summary"] == saved["summary"]
    assert client.get(AUDITS).json()[0]["answers"] == 1
    endpoint = path + "/answers/" + answer["id"]
    reviewed = client.put(
        endpoint + "/review", json={"verdict": "considered", "note": "No clear first choice."}
    ).json()
    assert reviewed["answers"][0]["review"]["verdict"] == "considered"
    assert reviewed["summary"] == report["summary"]
    assert client.put(endpoint + "/review", json={"verdict": "ok"}).status_code == 422
    assert client.delete(endpoint).json()["answers"] == []
    assert client.put(endpoint + "/review", json={"verdict": "absent"}).status_code == 404


@pytest.mark.parametrize(
    ("response", "mentioned", "cited"),
    [
        ("Try Grove. https://fieldwork.com/products", False, True),
        ("Fieldwork is okay. https://shop.fieldwork.com/product", True, True),
        ("Fieldworker. https://fakefieldwork.com/article", False, False),
        ("Fieldwork. https://fieldwork.com.sample.org/", True, False),
        ("[Fieldwork](https://fieldwork.com/products).", True, True),
        ("https://fieldwork.com and https://reddit.com", False, True),
        ("Fieldwork isn't suitable.", True, None),
    ],
)
def test_exact_name_and_domain_boundaries(response, mentioned, cited):
    obj = answers.ImportAnswer(**QUESTION, text=response, engine="Sample")
    r = answers.import_answer(obj, "https://www.fieldwork.com/bag")
    assert r["mentioned"] is mentioned and r["cited"] is cited
    assert r["review"]["verdict"] == "unreviewed"


def test_same_citation_only_counted_once_and_no_arbitrary_links():
    prompt = answers.ImportAnswer(
        brand="Fieldwork",
        prompt="Is the store at fieldwork.com any good?",
        engine="A",
        text="Try the site https://fieldwork.com. See https://fieldwork.com.",
        sources=["https://fieldwork.com/"],
    )
    r = answers.import_answer(prompt, "https://www.fieldwork.com")
    assert r["prompted"] and not r["mentioned"] and r["cited"]
    assert len(r["sources"]) == 1
    assert [p["ref"] for p in r["parts"]] == [1, 1, None]
    assert r["parts"][-1]["text"] == "."
    with pytest.raises(ValidationError):
        answers.ImportAnswer(**QUESTION, text="example", engine="A", sources=["javascript:open()"])


def test_provider_off_without_keys_and_failures_do_not_add_answers(client, monkeypatch):
    path, _ = create(client)
    assert client.post(path + "/search", json=QUESTION).status_code == 503
    assert client.post("/api/sims", json=DRAFT).status_code == 503
    monkeypatch.setenv("OPENAI_API_KEY", "test-placeholder")

    def fail(**kwargs):
        raise openai.OpenAIError("provider-secret-debug-info")

    monkeypatch.setattr(openai, "OpenAI", fail)
    response = client.post(path + "/search", json=QUESTION)
    assert response.status_code == 503 and "provider-secret-debug-info" not in response.text
    assert client.get(path).json()["answers"] == []


def test_openai_adapter_only_receives_the_buyer_prompt(client, monkeypatch):
    # Exercise the installed Responses SDK with a local mock transport. No paid call.
    import json

    import httpx

    path, _ = create(client)
    sent = []
    answer = "Fieldwork can fit this need. [source]"

    def provider(request: httpx.Request):
        sent.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "id": "resp_test",
                "object": "response",
                "created_at": 123,
                "status": "completed",
                "model": "demo-model",
                "output": [
                    {
                        "type": "web_search_call",
                        "id": "ws_test",
                        "status": "completed",
                        "action": {"type": "search", "queries": ["commuter bag reviews", "cycling bags"]},
                    },
                    {
                        "type": "message",
                        "id": "msg_test",
                        "status": "completed",
                        "role": "assistant",
                        "content": [
                            {
                                "type": "output_text",
                                "text": answer,
                                "annotations": [
                                    {
                                        "type": "url_citation",
                                        "start_index": answer.index("["),
                                        "end_index": len(answer),
                                        "url": "https://review.example.org/fieldwork",
                                        "title": "Bags reviewed",
                                    }
                                ],
                            }
                        ],
                    },
                ],
            },
        )

    sdk = openai.OpenAI(api_key="unused", http_client=httpx.Client(transport=httpx.MockTransport(provider)))
    monkeypatch.setattr(openai, "OpenAI", lambda **kwargs: sdk)
    monkeypatch.setenv("OPENAI_API_KEY", "unused")
    r = client.post(path + "/search", json=QUESTION)
    sdk.close()
    assert r.status_code == 200
    assert len(sent) == 1 and sent[0]["input"] == QUESTION["prompt"]
    assert sent[0]["store"] is False and sent[0]["tools"] == [{"type": "web_search"}]
    assert "Fieldwork" not in json.dumps(sent[0]) and "Grove" not in json.dumps(sent[0])
    result = r.json()["answers"][0]
    assert result["engine"] == "demo-model" and result["mode"] == "web"
    assert result["queries"] == ["commuter bag reviews", "cycling bags"]
    assert result["parts"][0] == {"ref": 1, "text": "Fieldwork can fit this need. "}
    assert result["sources"][0]["title"] == "Bags reviewed"


@pytest.mark.parametrize(("status", "web_status"), [("incomplete", "completed"), ("completed", "failed")])
def test_incomplete_search_cannot_be_recorded_as_an_observation(client, monkeypatch, status, web_status):
    path, _ = create(client)
    response = SimpleNamespace(
        status=status,
        output=[
            SimpleNamespace(model_dump=lambda: {"type": "web_search_call", "status": web_status}),
            SimpleNamespace(
                model_dump=lambda: {"type": "message", "content": [{"type": "output_text", "text": "Text"}]}
            ),
        ],
    )
    fake = SimpleNamespace(responses=SimpleNamespace(create=lambda **kwargs: response))
    monkeypatch.setattr(openai, "OpenAI", lambda **kwargs: fake)
    monkeypatch.setenv("OPENAI_API_KEY", "unused")
    assert client.post(path + "/search", json=QUESTION).status_code == 503
    assert client.get(path).json()["answers"] == []


@pytest.mark.parametrize(
    "bad",
    [
        {"brand": "unknown"},
        {"seller_name": "N/A"},
        {"item_id": "  "},
        {"availability": "InStock"},
        {"price": "$32"},
        {"price": "0 USD"},
        {"price": "1,200.00 USD"},
        {"price": "0.123 USD"},
        {"price": "-1 USD"},
        {"price": "21 EUR"},
        {"gtin": "09506000134351"},
        {"gtin": "abc"},
        {"description": "<p>Hello</p>"},
        {"store_country": "MX"},
        {"target_countries": []},
        {"image_url": "file:///secret"},
        {"url": "http://127.0.0.1"},
        {"group_id": "FAMILY"},
        {"listing_has_variations": True, "group_id": "TOTE-001", "variant_dict": {"color": "red"}},
        {"listing_has_variations": True, "group_id": "TOTE", "variant_dict": {}},
        {"listing_has_variations": True, "group_id": "TOTE", "variant_dict": {"size": ""}},
    ],
)
def test_feed_invalid_values(bad):
    with pytest.raises(ValidationError):
        FeedRow(**{**FEED, **bad})


def test_feed_persists_validated_variant_and_does_not_affect_score(client):
    path, original = create(client)
    row = {
        **FEED,
        "listing_has_variations": True,
        "group_id": "TOTE",
        "variant_dict": {"color": "red", "size": "M"},
    }
    report = client.put(path + "/feed", json=row).json()
    assert report["feed"] == {**row, "store_country": "US", "target_countries": ["US"]}
    assert client.get(path).json()["feed"] == report["feed"]
    assert report["summary"] == original["summary"]
    assert client.put(path + "/feed", json={**FEED, "price": "0 USD"}).status_code == 422
    assert client.get(path).json()["feed"] == report["feed"]
    site, _ = create(client, kind="website")
    assert client.put(site + "/feed", json=FEED).status_code == 422


def test_saved_draft_is_authoritative_for_shopper_launch(client, monkeypatch):
    _, report = create(client, description="A tote for travel. See https://example.org for care.")
    calls = []
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-placeholder")
    monkeypatch.setattr(
        server.scanner, "find_product_url", lambda *a: pytest.fail("must not search saved drafts")
    )

    def start(data):
        calls.append(data)
        return SimpleNamespace(id="test-sim")

    monkeypatch.setattr(sim, "start", start)
    result = client.post("/api/sims", json={"url": "example.net", "name": "wrong", "audit_id": report["id"]})
    assert result.json() == {"id": "test-sim"}
    data = calls[0]
    assert data["audit_id"] == report["id"] and data["buyer_prompt"] == DRAFT["prompt"]
    assert data["name"] == DRAFT["name"] and data["url"].startswith("http://127.0.0.1:4620/api/products/")
    item = product_page.load(data["product_id"])
    assert item.business == "Fieldwork" and item.description == report["brief"]["description"]
    row = sim._row({"id": "test-sim", "status": "casting", "input": data})
    assert row["audit_id"] == report["id"]


def test_saved_url_is_not_replaced_with_a_description_or_arbitrary_address(client, monkeypatch):
    url = "https://shop.example.org/p"
    monkeypatch.setattr(
        network,
        "fetch",
        lambda u, **kw: network.Page(u, 200, b"<h1>Bag</h1>") if u == url else network.Page(u, 404, b""),
    )
    monkeypatch.setattr(network, "render", lambda page, **kwargs: network.Render())
    report = client.post(AUDITS, json={"url": url, "prompt": "A work bag under $50"}).json()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-placeholder")
    calls = []
    monkeypatch.setattr(sim, "start", lambda data: calls.append(data) or SimpleNamespace(id="abc"))
    payload = {
        "audit_id": report["id"],
        "url": "http://127.0.0.1/private",
        "buyer_prompt": "Make that a cycling bag",
    }
    assert client.post("/api/sims", json=payload).status_code == 200
    assert calls[0]["url"] == url and calls[0]["buyer_prompt"] == payload["buyer_prompt"]
    assert client.post("/api/sims", json={"url": "http://127.0.0.1:4620/api/visibility"}).status_code == 422
    assert client.post("/api/sims", json={"audit_id": "0" * 32}).status_code == 404
    assert len(calls) == 1


def test_supplied_buyer_request_reaches_every_agent_without_model_generation(monkeypatch):
    monkeypatch.setattr(session, "fast", lambda: pytest.fail("no model needed to repeat a question"))
    question = "Suggest a pack that " + "works " * 70
    agents = session.agent_shoppers("Private product", "Description", ["Claude", "GPT"], question.strip())
    clean = persona_edit.normalize_cast(agents)
    assert {p["model"] for p in clean} == {"Claude", "GPT"}
    assert all(question.strip() in p["goal"] for p in clean)


def test_only_local_browser_origins_can_mutate_the_workspace(client):
    for origin in ("null", "https://other.example", "http://localhost:9999"):
        assert client.post(AUDITS, headers={"Origin": origin}, json=DRAFT).status_code == 403
    assert client.get(AUDITS).json() == []
    assert client.get(AUDITS, headers={"Host": "other.example"}).status_code == 400
    response = client.post(AUDITS, headers={"Origin": "http://127.0.0.1:4621"}, json=DRAFT)
    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-frame-options"] == "DENY"
    path = AUDITS + "/" + response.json()["id"]
    assert client.delete(path, headers={"Origin": "https://other.example"}).status_code == 403
    assert client.get(path).status_code == 200
    assert client.delete(path, headers={"Origin": "http://testserver"}).status_code == 204


def test_stub_director_still_requires_a_model(client):
    response = client.post("/api/sims", json={"url": "https://store.example", "director": True, "stub": True})
    assert response.status_code == 503


def test_robots_input_supports_file_url_and_only_reads_the_public_file(client, monkeypatch):
    calls = []

    def fetch(url, **kwargs):
        calls.append(url)
        return network.Page(
            "https://cdn.example.org/download/rules",
            200,
            b"User-agent: *\nDisallow: /private\nSitemap: https://shop.example.com/catalog.xml",
        )

    monkeypatch.setattr(network, "fetch", fetch)
    response = client.post(
        API + "/robots", json={"url": "shop.example.com/robots.txt", "path": "/private?sku=99"}
    )
    data = response.json()
    assert response.status_code == 200
    assert calls == ["https://shop.example.com/robots.txt"]
    assert data["resolved"] == "https://cdn.example.org/download/rules"
    assert data["target"] == "https://shop.example.com/private?sku=99"
    assert data["sitemaps"] == ["https://shop.example.com/catalog.xml"]
    assert all(not d["allowed"] and d["line"] == 2 for d in data["decisions"])
    assert client.get(AUDITS).json() == []


def test_preview_rules_are_local_and_show_effective_group_path_and_query(client):
    body = {
        "url": "https://shop.example.com/robots.txt",
        "path": "/gear/bag?color=blue",
        "rules": "\ufeffUser-agent: *\r\nDisallow: /gear/\nAllow: /gear/bag?color=blue$ # allowed color\n"
        "User-agent: GPTBot\nDisallow: /\nUser-agent: oai-searchbot\nUser-agent: PerplexityBot\n"
        "Disallow: /gear/*?color=blue$\nUser-agent: OAI-SEARCHBOT\nAllow: /gear/*?color=blue$",
    }
    data = client.post(API + "/robots", json=body).json()
    rows = {d["agent"]: d for d in data["decisions"]}
    assert data["status"] is None and data["mode"] == "preview"
    assert rows["Googlebot"]["allowed"] and rows["Googlebot"]["line"] == 3
    assert rows["Googlebot"]["group"] == "*" and rows["Googlebot"]["rule"] == "Allow: /gear/bag?color=blue$"
    assert not rows["GPTBot"]["allowed"] and not rows["GPTBot"]["scored"]
    assert rows["OAI-SearchBot"]["line"] == 10 and rows["OAI-SearchBot"]["allowed"]
    assert rows["PerplexityBot"]["line"] == 8 and not rows["PerplexityBot"]["allowed"]
    body["path"] = ""
    assert client.post(API + "/robots", json=body).json()["target"] == "https://shop.example.com/"
    body["rules"] = ""
    assert all(row["allowed"] for row in client.post(API + "/robots", json=body).json()["decisions"])


@pytest.mark.parametrize(
    "url,path",
    [
        ("https://127.0.0.1:8080/", ""),
        ("test.example", "//elsewhere.com"),
        ("private.local", "/"),
        ("test.example", "urn:example"),
        ("test.example", "/a#b"),
        ("test.example", "/\\private.com/"),
        ("file:///tmp/test", "/"),
    ],
)
def test_robots_rejects_malformed_targets(client, url, path):
    assert client.post(API + "/robots", json={"url": url, "path": path}).status_code == 422


@pytest.mark.parametrize(
    "status,body,known",
    [
        (200, b"User-agent: *\nDisallow:", True),
        (200, b"#comment", True),
        (404, b"", True),
        (410, b"", True),
        (200, b"<!DOCTYPE html><html>Denied", False),
        (200, b"access denied", False),
        (200, b"\xff", False),
        (200, b"Disallow: /", False),
        (429, b"", False),
        (403, b"", False),
        (503, b"", False),
    ],
)
def test_robots_unknown_is_distinct_from_no_restrictions(client, monkeypatch, status, body, known):
    monkeypatch.setattr(network, "fetch", lambda url, **kwargs: network.Page(url, status, body))
    data = client.post(API + "/robots", json={"url": "site.example/shop#details"}).json()
    assert data["path"] == "/shop"
    assert bool(data["decisions"]) == known
    assert bool(data["error"]) != known


def test_robots_preview_flags_unsupported_directives_and_limits_bytes(client):
    payload = {"url": "site.example/shop", "rules": "User-agent: *\nDisallow: /shop\nNoindex: /"}
    result = client.post(API + "/robots", json=payload).json()
    assert result["warnings"] and result["decisions"][0]["line"] == 2
    assert client.post(API + "/robots", json={**payload, "rules": "é" * 270000}).status_code == 422


def test_save_plan_import_and_compare_like_for_like(client):
    path, audit = create(client, category="bike bags")
    assert not audit["metrics"]["groups"]
    suggested = audit["suggested_questions"]
    assert suggested[0]["intent"] == "broad" and suggested[1]["prompt"] == DRAFT["prompt"]
    assert all("Fieldwork" not in q["prompt"] for q in suggested if q["intent"] != "other")
    plan = {"brand": "Fieldwork", "competitors": ["Grove", "Delta"], "questions": suggested[:3]}
    saved = client.put(path + "/benchmark", json=plan)
    assert saved.status_code == 200 and saved.json()["benchmark"] == plan and not saved.json()["answers"]
    assert client.get(path).json()["benchmark"] == plan
    for patch in (
        {"questions": []},
        {"questions": [suggested[0]] * 2},
        {"competitors": ["fieldWORK"]},
        {"questions": suggested * 4},
    ):
        assert client.put(path + "/benchmark", json={**plan, **patch}).status_code == 422

    base = {
        **QUESTION,
        "engine": "Assistant A",
        "segment": "Cyclists",
        "text": "Grove and Fieldwork. Grove again.",
        "sources": ["https://test.example.com/first", "https://test.example.com/second"],
    }
    entries = [
        base,
        {**base, "text": "Grove or Delta.", "intent": "specific"},
        {**base, "prompt": "Compare Delta vs Grove commuter products."},
        {**base, "prompt": "Should I buy Fieldwork?"},
        {**base, "intent": "other"},
        {**base, "engine": "Assistant B"},
        {**base, "competitors": ["Grove"]},
    ]
    for bad in ([base, {**base, "text": " "}], [base] * 41, [{**base, "sources": ["http://localhost/"]}]):
        assert client.post(path + "/import", json={"answers": bad}).status_code == 422
        assert client.get(path).json()["answers"] == []
    res = client.post(path + "/import", json={"answers": entries})
    assert res.status_code == 200
    current = res.json()
    assert current["summary"] == audit["summary"]
    assert len(current["answers"]) == 7
    assert current["metrics"]["excluded"] == 3
    assert len(current["metrics"]["groups"]) == 3
    g = next(g for g in current["metrics"]["groups"] if g["samples"] == 2)
    assert {i["name"]: i["share"] for i in g["names"]} == {"Fieldwork": 25, "Delta": 25, "Grove": 50}
    assert g["domains"] == [{"domain": "example.com", "count": 2}]
    assert len(g["misses"]) == 1 and g["misses"][0]["others"] == ["Delta", "Grove"]
    assert sum(row["known"] for row in g["segments"]) == 0
    answer = current["answers"][-1]
    report = client.put(path + "/answers/" + answer["id"] + "/review", json={"verdict": "recommended"}).json()
    assert sum(seg["recommended"] for group in report["metrics"]["groups"] for seg in group["segments"]) == 1
    assert client.get(path).json()["metrics"] == report["metrics"]
    removed = client.delete(path + "/answers/" + answer["id"]).json()
    assert sum(group["samples"] for group in removed["metrics"]["groups"]) == 3


def test_perplexity_agent_search_uses_only_question_and_actual_citations(client, monkeypatch):
    import httpx

    from b2a.visibility import perplexity

    path, _ = create(client)
    body = {**QUESTION, "provider": "perplexity", "segment": "Parents"}
    assert client.get(API + "/settings").json()["providers"] == []
    assert client.post(path + "/search", json=body).status_code == 503
    monkeypatch.setenv("PERPLEXITY_API_KEY", "fake-private-key")
    settings = client.get(API + "/settings")
    assert "fake-private-key" not in settings.text and settings.json()["providers"] == ["perplexity"]
    output = [
        {
            "type": "search_results",
            "results": [
                {"id": 22, "url": "https://review.example.org/22", "title": "Review"},
                {"id": "1", "url": "https://fieldwork.example/store", "title": "Retrieved only"},
            ],
        },
        {
            "type": "message",
            "status": "completed",
            "content": [
                {"type": "output_text", "text": "I would consider Grove [22]."},
                {
                    "type": "output_text",
                    "text": "See [other].",
                    "annotations": [
                        {
                            "type": "url_citation",
                            "start_index": 4,
                            "end_index": 11,
                            "url": "https://reviews.example.net/new",
                        }
                    ],
                },
            ],
        },
    ]
    payload = {"status": "completed", "output": output}
    sent = []

    def post(url, **kwargs):
        assert kwargs["headers"]["Authorization"] == "Bearer fake-private-key"
        assert kwargs["follow_redirects"] is False
        sent.append((url, kwargs["json"]))
        return httpx.Response(200, json=payload, request=httpx.Request("POST", url))

    monkeypatch.setattr(perplexity.httpx, "post", post)
    r = client.post(path + "/search", json=body)
    assert r.status_code == 200
    assert sent == [("https://api.perplexity.ai/v1/agent", {"input": QUESTION["prompt"], "effort": "fast"})]
    a = r.json()["answers"][0]
    assert a["provider"] == "perplexity" and a["segment"] == "Parents" and not a["mentioned"]
    assert a["competitors"]["Grove"] and a["parts"][0] == {"ref": 1, "text": "I would consider Grove "}
    assert a["parts"][1] == {"ref": 2, "text": ".\nSee "}
    assert [x["url"] for x in a["sources"]] == [
        "https://review.example.org/22",
        "https://reviews.example.net/new",
    ]
    actual = perplexity.parse(payload, answers.Question(**QUESTION), "https://fieldwork.example/bag")
    assert actual["cited"] is False
    for bad in (
        {"status": "incomplete"},
        {"status": "completed", "output": []},
        {"status": "completed", "output": [None]},
    ):
        payload.update(bad)
        assert client.post(path + "/search", json=body).status_code == 503

    def fail(*args, **kwargs):
        raise httpx.TimeoutException("fake-private-key")

    monkeypatch.setattr(perplexity.httpx, "post", fail)
    error = client.post(path + "/search", json=body)
    assert error.status_code == 503 and "fake-private-key" not in error.text
    assert len(client.get(path).json()["answers"]) == 1


def test_semantic_review_calls_structured_sdk_and_rejects_untraceable_claims(client, monkeypatch):
    import json

    import httpx

    from b2a.visibility import semantic

    path, original = create(client)
    client.post(
        path + "/answers",
        json={**QUESTION, "engine": "Redacted", "text": "Private answer that must stay local."},
    )
    assert client.post(path + "/interpret").status_code == 503
    sent = []
    verified = {
        "subject": "Laptop size",
        "verdict": "supported",
        "reasoning": "The sleeve specifies a size.",
        "action": "Include the tested dimensions.",
        "evidence": [{"source": "page", "quote": "Fits a 15-inch laptop."}],
    }
    content = {
        "findings": [
            verified,
            {**verified, "evidence": [{"source": "page", "quote": "Fits a 17-inch laptop."}]},
            {**verified, "verdict": "tradeoff"},
            {**verified, "evidence": [{"source": "page99", "quote": "Fits a 15-inch laptop."}]},
        ],
        "questions": [
            {"segment": "Size", "prompt": "Which carryalls fit a 15-inch laptop?"},
            {"segment": "Leaked", "prompt": "Which Fieldwork products match my request?"},
        ],
    }

    def provider(request):
        sent.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "id": "resp_1",
                "object": "response",
                "created_at": 123,
                "model": "demo-structured",
                "status": "completed",
                "output": [
                    {
                        "id": "msg_1",
                        "type": "message",
                        "role": "assistant",
                        "status": "completed",
                        "content": [{"type": "output_text", "text": json.dumps(content), "annotations": []}],
                    }
                ],
            },
        )

    sdk = openai.OpenAI(api_key="unused", http_client=httpx.Client(transport=httpx.MockTransport(provider)))
    monkeypatch.setattr(semantic, "OpenAI", lambda **kwargs: sdk)
    monkeypatch.setenv("OPENAI_API_KEY", "unused")
    try:
        r = client.post(path + "/interpret")
        assert r.status_code == 200, r.text[:300]
        snapshot = r.json()
        assert len(sent) == 1 and sent[0]["store"] is False
        assert sent[0]["text"]["format"]["type"] == "json_schema"
        assert "Private answer" not in json.dumps(sent) and "tools" not in sent[0]
        assert snapshot["summary"] == original["summary"]
        result = snapshot["interpretation"]
        assert result["omitted"] == 3 and len(result["findings"]) == 1
        assert result["findings"][0]["evidence"][0]["role"] == "page"
        assert result["questions"] == [{**content["questions"][0], "intent": "specific"}]
        content["findings"] = content["findings"][1:]
        assert client.post(path + "/interpret").status_code == 503
        assert client.get(path).json()["interpretation"] == result
    finally:
        sdk.close()


def test_semantic_review_cannot_overwrite_newer_evidence(client, monkeypatch):
    from b2a.visibility import semantic

    path, audit = create(client)

    def race(report):
        storage.update(audit["id"], lambda r: r.update(research={"id": "later", "pages": []}))
        return {"findings": [{"subject": "stale"}]}

    monkeypatch.setattr(semantic, "interpret", race)
    assert client.post(path + "/interpret").status_code == 409
    assert "interpretation" not in client.get(path).json()


def test_catalog_validator_reports_lines_groups_and_never_overwrites_feed(client):
    import json

    path, audit = create(client)

    def check(*entries):
        text = "\n".join(json.dumps(e) if isinstance(e, dict) else e for e in entries)
        r = client.post(path + "/catalog", json={"content": text})
        assert r.status_code == 200, r.text[:120]
        return r.json()

    red = {**FEED, "listing_has_variations": True, "group_id": "TOTE", "variant_dict": {"color": "Red"}}
    blue = {**red, "item_id": "B", "variant_dict": {"color": "Blue"}}
    current = check(red, blue)
    assert current["groups"] == 1 and current["warnings"] == 1 and current["errors"] == 0
    assert current["checked"] == 2 and current["issues"][0]["field"] == "gtin"
    assert current["rows"][0]["gtin"] == FEED["gtin"] and current["rows"][1]["target_countries"] == ["US"]
    rejected = check(
        red,
        "",
        red,
        {**blue, "variant_dict": {"size": "M"}},
        {**FEED, "url": "https://localhost"},
        '{"title":"Hi","title":"Oops"}',
        "not JSON",
        {**FEED, "item_id": "TOTE"},
    )
    assert rejected["rows"] == [] and rejected["errors"] == 7
    assert {(i["row"], i["field"]) for i in rejected["issues"] if i["level"] == "error"} == {
        (3, "item_id"),
        (3, "variant_dict"),
        (4, "variant_dict"),
        (1, "group_id"),
        (5, "url"),
        (6, "row"),
        (7, "row"),
    }
    assert client.get(path).json() == audit
    assert client.post(path + "/catalog", json={"content": "\n".join(["{}"] * 501)}).status_code == 422
    other, _ = create(client, kind="software")
    assert client.post(other + "/catalog", json={"content": "{}"}).status_code == 422


def test_catalog_cross_checks_item_against_snapshot(client, monkeypatch):
    import json

    path, report = create(client)
    storage.update(
        report["id"],
        lambda r: r.update(
            url=FEED["url"],
            data={
                "item_id": FEED["item_id"],
                "brand": "Fieldwork",
                "price": "82",
                "currency": "USD",
                "availability": "https://schema.org/OutOfStock",
                "seller_name": "Grove",
            },
        ),
    )
    row = client.put(path + "/feed", json=FEED).json()
    assert {i["field"] for i in row["feed_warnings"]} == {"price", "seller_name", "availability"}
    result = client.post(path + "/catalog", json={"content": json.dumps(FEED)}).json()
    assert result["matched"] == 1 and result["warnings"] == 3 and result["errors"] == 0
    assert client.get(path).json()["feed"] == row["feed"]


def test_an_unpublished_robots_file_needs_no_origin(client):
    url = API + "/robots"
    assert client.post(url, json={"path": "/"}).status_code == 422
    response = client.post(url, json={"path": "/drafts/42", "rules": "User-agent: *\nDisallow: /drafts/"})
    assert response.status_code == 200
    data = response.json()
    assert data["target"] == "/drafts/42" and data["mode"] == "preview"
    assert all(not d["allowed"] and d["line"] == 2 for d in data["decisions"])
