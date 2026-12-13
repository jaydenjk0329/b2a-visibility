"""Search results are not citations. Search-off answers carry no citation evidence."""

from copy import deepcopy

import httpx
import pytest
from fastapi.testclient import TestClient

import server
from b2a.visibility import answers, providers, storage

BASE = "/api/visibility"
SITE = "https://example.com/coat"
QUESTION = {
    "brand": "River",
    "competitors": ["Sunrise"],
    "prompt": "Which jackets pack down for travel?",
    "segment": "Private research group",
}
CLAUDE = {
    "model": "claude-actual",
    "stop_reason": "end_turn",
    "content": [
        {"type": "text", "text": "I’ll check Sunrise."},
        {"type": "server_tool_use", "name": "web_search", "input": {"query": "travel jackets packability"}},
        {"type": "web_search_tool_result", "content": [{"type": "web_search_result", "url": SITE}]},
        {
            "type": "text",
            "text": "River fits in a pocket.",
            "citations": [
                {
                    "type": "web_search_result_location",
                    "url": "https://review.example/field",
                    "title": "Our test",
                    "encrypted_index": "not-part-of-an-answer",
                },
            ],
        },
        {
            "type": "text",
            "text": " It costs $65.",
            "citations": [
                {"type": "web_search_result_location", "url": SITE},
                {"type": "web_search_result_location", "url": "https://news.example/other"},
            ],
        },
    ],
}
GEMINI = {
    "modelVersion": "gemini-actual",
    "candidates": [
        {
            "finishReason": "STOP",
            "content": {
                "parts": [
                    {"thought": True, "text": "Sunrise sounds like an option."},
                    {"text": "Consider River."},
                    {"text": " " + SITE},
                ]
            },
        }
    ],
}


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DATABASE", tmp_path / "providers.sqlite")
    for key in providers.KEYS.values():
        monkeypatch.delenv(key, raising=False)
    with TestClient(server.app) as api:
        yield api


def setup(client):
    r = client.post(BASE + "/audits", json={"name": "Rain shell", "description": "Waterproof coat in blue."})
    assert r.status_code == 201
    return BASE + "/audits/" + r.json()["id"]


@pytest.mark.parametrize("name,payload", [("claude", CLAUDE), ("gemini", GEMINI)])
def test_only_the_question_is_sent_to_requested_provider(name, payload, client, monkeypatch):
    path = setup(client)
    body = {**QUESTION, "provider": name}
    assert client.post(path + "/search", json=body).status_code == 503
    key = providers.KEYS[name]
    monkeypatch.setenv(key, "fake-private-server-key")
    settings = client.get(BASE + "/settings")
    assert "fake-private" not in settings.text and settings.json()["providers"] == [name]
    calls = []

    def post(url, **kw):
        assert "fake-private" not in url
        assert "fake-private" in str(kw["headers"])
        assert kw["follow_redirects"] is False
        assert QUESTION["prompt"] in str(kw["json"])
        assert all(
            x not in str(kw["json"]) for x in ["River", "Sunrise", "Private research group", "example.com"]
        )
        if name == "claude":
            assert url == "https://api.anthropic.com/v1/messages"
            assert kw["json"]["tools"][0]["name"] == "web_search"
            assert kw["json"]["tools"][0]["max_uses"] == 3
        else:
            assert url.endswith(":generateContent") and "tools" not in kw["json"]
        calls.append(name)
        return httpx.Response(200, json=payload, request=httpx.Request("POST", url))

    monkeypatch.setattr(providers.httpx, "post", post)
    result = client.post(path + "/search", json=body)
    assert result.status_code == 200 and calls == [name]
    assert "not-part-of-an-answer" not in result.text and "fake-private" not in result.text
    a = result.json()["answers"][0]
    assert a["provider"] == name and a["engine"] == name + "-actual"
    assert a["mentioned"] and not a["competitors"]["Sunrise"]
    assert a["search_setting"] == ("on" if name == "claude" else "off")
    assert a["review"]["verdict"] == "unreviewed"
    monkeypatch.setattr(
        providers.httpx, "post", lambda *a, **kw: (_ for _ in ()).throw(httpx.ReadTimeout("fake-private"))
    )
    failure = client.post(path + "/search", json=body)
    assert failure.status_code == 503 and "fake-private" not in failure.text
    assert len(client.get(path).json()["answers"]) == 1


def test_claude_only_counts_cited_sources_and_preserves_positions():
    q = answers.SearchQuestion(provider="claude", **QUESTION)
    result = providers.parse_claude(CLAUDE, q, SITE)
    assert len(result["sources"]) == 3 and result["sources"][1]["url"] == SITE
    assert result["exposure"]["positions"] == [2]
    assert result["queries"] == ["travel jackets packability"]
    assert result["text"] == "River fits in a pocket. It costs $65."
    assert result["cited"] and [p["ref"] for p in result["parts"]] == [1, 2, 3, None]
    copy = deepcopy(CLAUDE)
    copy["content"].pop()
    result = providers.parse_claude(copy, q, SITE)
    assert not result["cited"] and len(result["sources"]) == 1
    copy["content"][-1]["citations"][0]["url"] = ""
    assert providers.parse_claude(copy, q, SITE)["cited"] is None


def test_gemini_raw_generated_urls_are_not_citations():
    q = answers.SearchQuestion(provider="gemini", **QUESTION)
    a = providers.parse_gemini(GEMINI, q, SITE)
    assert a["mentioned"] and SITE in a["text"]
    assert a["cited"] is None and a["exposure"] is None and not a["sources"]
    assert not a["queries"] and not a["competitors"]["Sunrise"]


@pytest.mark.parametrize(
    "name,payload",
    [
        ("gemini", {"candidates": []}),
        ("gemini", {"candidates": [{"finishReason": "MAX_TOKENS"}]}),
        (
            "gemini",
            {"candidates": [{**GEMINI["candidates"][0], "groundingMetadata": {"groundingChunks": []}}]},
        ),
        ("claude", {**CLAUDE, "stop_reason": "pause_turn"}),
        ("claude", {**CLAUDE, "content": [{"type": "text", "text": "No search"}]}),
        (
            "claude",
            {
                **CLAUDE,
                "content": [
                    {"type": "web_search_tool_result", "content": {"type": "web_search_tool_result_error"}}
                ],
            },
        ),
        ("claude", {**CLAUDE, "content": [None]}),
    ],
)
def test_partial_provider_responses_never_count(client, monkeypatch, name, payload):
    path = setup(client)
    monkeypatch.setenv(providers.KEYS[name], "test")
    monkeypatch.setattr(
        providers.httpx,
        "post",
        lambda url, **kw: httpx.Response(200, json=payload, request=httpx.Request("POST", url)),
    )
    assert client.post(path + "/search", json={**QUESTION, "provider": name}).status_code == 503
    assert client.get(path).json()["answers"] == []
