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
    monkeypatch.setattr(network, "render", lambda page: network.Render())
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
    monkeypatch.setattr(network, "render", lambda page: network.Render())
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
