"""No AI revenue without direct order evidence, matching scope and explicit review."""

import json

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

import server
from b2a.visibility import revenue, storage
from b2a.visibility.audit import Brief, analyze
from b2a.visibility.network import Page

PAGE = "https://example.com/wallet?color=tan"
HEADER = "order_id,date,landing_page,session_source,gross,refunds,currency\n"
ROW = f"private-txn-56,2026-03-08,{PAGE}&utm_source=chatgpt,https://chatgpt.com/c/private-token,20.10,0.20,USD\n"
DATA = {"start": "2026-03-01", "end": "2026-03-31", "currency": "USD", "table": HEADER + ROW}


def raw():
    return {"id": "demo-id", "url": PAGE}


def report(table, **changes):
    return revenue.preview(raw(), revenue.File(**{**DATA, "table": table, **changes}))


@pytest.mark.parametrize(
    "host,brand",
    [
        ("https://chat.openai.com/share/id", "ChatGPT"),
        ("ChatGPT", "ChatGPT"),
        ("chatgpt.com", "ChatGPT"),
        ("https://www.perplexity.ai/search", "Perplexity"),
        ("https://gemini.google.com/app", "Gemini"),
        ("Claude.AI/", "Claude"),
        ("claude.ai.bad.site", None),
        ("chatgpt.com@evil.site", None),
        ("https://evil.site@chatgpt.com", None),
        ("openai.com", None),
        ("google.com", None),
        ("https://google.com/?source=gemini", None),
        ("claude.ai:3000", None),
        ("https://claude.ai\\@evil.com", None),
        ("community.chatgpt.com", None),
        ("Google Search", None),
        ("", None),
    ],
)
def test_only_explicit_session_sources(host, brand):
    assert revenue.source(host) == brand


def test_mixed_scope_preview_counts_refunds_and_preserves_skipped_evidence():
    combined = (
        HEADER
        + ROW
        + ROW
        + ROW.replace("private-txn-56", "second").replace("chatgpt.com", "claude.ai").replace("0.20", "20.10")
        + ROW.replace("tan", "blue")
        + ROW.replace("example.com", "sub.example.com")
        + ROW.replace("USD", "CAD")
        + ROW.replace("chatgpt.com", "google.com")
        + ROW.replace("03-08", "04-01")
    )
    result = report(combined)
    assert result["skipped"] == {"duplicate": 1, "page": 2, "currency": 1, "source": 1, "outside": 1}
    assert (
        result["row"]["gross"] == 4020 and result["row"]["refunds"] == 2030 and result["row"]["net"] == 1990
    )
    assert result["row"]["orders"] == 2 and len(result["row"]["daily"]) == 2
    assert "private" not in json.dumps(result)
    assert report("\ufeff" + combined.replace(",", "\t")) == result


@pytest.mark.parametrize(
    "table",
    [
        HEADER,
        HEADER.replace("refunds", "other") + ROW,
        HEADER.replace("gross", "refunds") + ROW,
        HEADER.strip() + ",email\n" + ROW,
        HEADER + ROW.replace("20.10", "4.111"),
        HEADER + ROW.replace("20.10", "-1"),
        HEADER + ROW.replace("20.10", "NaN"),
        HEADER + ROW.replace("0.20", "20.11"),
        HEADER + ROW.replace("0.20", ""),
        HEADER + ROW.replace("private-txn-56", "customer@example.com"),
        HEADER + ROW.replace("03-08", "02-30"),
        HEADER + ROW.replace("USD", "CAD"),
        HEADER + ROW.replace("chatgpt.com", "other.com"),
        HEADER + ROW.replace("https://example.com", ""),
        HEADER + ROW + ROW.replace("20.10", "20.00"),
        HEADER + ROW + ROW.replace("chatgpt.com", "claude.ai"),
        HEADER + ROW * 5001,
        HEADER + ROW + 'a,"broken',
    ],
)
def test_ambiguous_incomplete_or_unsupported_data_save_nothing(table):
    with pytest.raises(ValueError):
        report(table)


@pytest.mark.parametrize(
    "patch",
    [
        {"currency": "BTC"},
        {"start": "2026-05-01"},
        {"end": "2099-01-01"},
        {"start": -1},
        {"table": "é" * 1000001},
    ],
)
def test_range_and_size_limit(patch):
    with pytest.raises(ValidationError):
        revenue.File(**{**DATA, **patch})


def test_exact_page_with_no_orders_or_zero_refunds_never_becomes_a_fake_average():
    zero = report(HEADER + ROW.replace("0.20", "20.10"))
    assert zero["row"]["net"] == 0 and zero["row"]["orders"] == 1
    with pytest.raises(ValueError, match="No matching"):
        report(HEADER + ROW.replace("chatgpt.com", "example.com"))


def test_approval_dedupe_replace_and_delete_leave_no_source_data(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATABASE", tmp_path / "orders.sqlite")
    item = analyze(Brief(url=PAGE), Page(PAGE, 200, b"<h1>Wallet</h1><p>Genuine leather.</p>"))
    storage.save(item)
    base = "/api/visibility/audits/"
    path = base + item["id"]
    records = path + "/revenue"
    with TestClient(server.app) as client:
        assert client.post(base + "geo-example/revenue/preview", json=DATA).status_code == 404
        first = client.get(path).json()
        preview = client.post(records + "/preview", json=DATA).json()
        assert client.get(path).json() == first
        assert "private" not in json.dumps(preview)
        assert (
            client.post(
                records,
                json={
                    "entry": {**DATA, "table": HEADER + ROW.replace("56", "17")},
                    "preview": preview["preview"],
                },
            ).status_code
            == 409
        )
        submit = {"entry": DATA, "preview": preview["preview"]}
        result = client.post(records, json=submit)
        assert result.status_code == 201, result.text
        assert "private" not in result.text and "_order_keys" not in result.text
        saved = result.json()
        assert saved["summary"] == first["summary"] and saved["metrics"] == first["metrics"]
        assert client.post(records, json=submit).status_code == 409
        assert client.post(records + "/preview", json={**DATA, "start": "2026-03-02"}).status_code == 422
        other = {
            **DATA,
            "start": "2026-04-01",
            "end": "2026-04-30",
            "table": DATA["table"].replace("03-08", "04-01"),
        }
        assert client.post(records + "/preview", json=other).status_code == 422
        corrected = {**DATA, "table": DATA["table"].replace("0.20", "3.15")}
        proposal = client.post(records + "/preview", json=corrected).json()
        uid = saved["revenue"][0]["id"]
        assert proposal["previous"]["id"] == uid
        change = {"entry": corrected, "preview": proposal["preview"]}
        assert client.post(records, json=change).status_code == 409
        new = client.post(records, json={**change, "replace": uid}).json()
        assert len(new["revenue"]) == 1 and new["revenue"][0]["net"] == 1695
        raw_report = storage.get(item["id"])
        assert "private" not in json.dumps(raw_report) and len(raw_report["_order_keys"]) == 1
        assert not client.delete(records + "/" + new["revenue"][0]["id"]).json()["revenue"]
        assert storage.get(item["id"])["_order_keys"] == {}
        assert client.post(records + "/preview", json=other).status_code == 200


@pytest.mark.parametrize("wrapper", [False, True])
@pytest.mark.parametrize(
    "change", [{"start": "2027-01-01"}, {"currency": "JPY"}, {"extra": "private"}, {"table": "private\x00"}]
)
def test_invalid_order_file_never_echoes_table_in_http_errors(wrapper, change):
    client = TestClient(server.app)
    body = {**DATA, **change}
    path = "/api/visibility/audits/example/revenue"
    if wrapper:
        body = {"entry": body, "preview": "0" * 24}
    else:
        path += "/preview"
    result = client.post(path, json=body)
    assert result.status_code == 422 and "private" not in result.text
    assert "order_id" not in result.text and "input" not in result.text
    assert result.json()["detail"]
