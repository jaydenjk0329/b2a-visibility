"""Private performance records stay distinct from page assessment and assistant answers."""

import json

import pytest
from fastapi.testclient import TestClient

import server
from b2a.visibility import network, outcomes, storage
from b2a.visibility.audit import Brief, analyze

BASE = "/api/visibility/audits"
URL = "https://shop.example.com/pack?size=22"
SITE = {"id": "local", "url": URL, "domain": "example.com"}
PERIOD = {"kind": "google_ai", "start": "2026-03-01", "end": "2026-03-28", "context": "Mobile · US"}
FILE = (
    "\ufeffTop pages,Clicks,Impressions,CTR,Position\r\n"
    "https://shop.example.com/pack?size=20,15,150,10%,12.0\r\n"
    "https://shop.example.org/pack?size=22,12,950,1%,5.0\r\n"
    'https://shop.example.com/pack?size=22,24,"1,200",19.25%,8.0\r\n'
    "https://shop.example.com/private?token=UnrelatedSecret,18,75,24%,4.0\r\n"
)


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATABASE", tmp_path / "data.sqlite")
    monkeypatch.setattr(
        network, "fetch", lambda *args, **kwargs: pytest.fail("Metrics should make no requests.")
    )
    report = analyze(
        Brief(url=URL, brand="River"), network.Page(URL, 200, b"<h1>22 L</h1><p>Commuter pack.</p>")
    )
    storage.save(report)
    with TestClient(server.app) as client:
        yield client, BASE + "/" + report["id"]


def preview(data):
    return outcomes.preview(SITE, outcomes.Entry(**data))


def test_owner_csv_matches_one_page_recalculates_from_counts_and_drops_other_rows(project):
    c, path = project
    before = c.get(path).json()
    payload = PERIOD | {"table": FILE}
    uri = path + "/outcomes"
    r = c.post(uri + "/preview", json=payload)
    assert r.status_code == 200, r.text
    item = r.json()
    assert item["skipped"] == 3
    assert item["row"]["clicks"] == 24 and item["row"]["impressions"] == 1200 and item["row"]["days"] == 28
    assert item["row"]["target"] == URL and "ctr" not in item["row"]
    assert "UnrelatedSecret" not in r.text and "table" not in item["row"]
    assert "outcomes" not in c.get(path).json()
    body = {"preview": item["preview"], "entry": payload}
    assert c.post(uri, json=body | {"entry": payload | {"context": "different"}}).status_code == 409
    result = c.post(uri, json=body)
    assert result.status_code == 201, result.text
    saved = result.json()
    assert len(saved["outcomes"]) == 1 and saved["outcomes"][0]["method"] == "table"
    assert "UnrelatedSecret" not in json.dumps(storage.get(saved["id"]))
    for key in ("answers", "metrics", "summary", "checks", "rounds", "brief"):
        assert before[key] == saved[key]
    assert c.post(uri, json=body).status_code == 409
    assert c.post(uri + "/preview", json=PERIOD | {"clicks": 4, "impressions": 40}).status_code == 422
    assert c.delete(uri + "/" + saved["outcomes"][0]["id"]).json()["outcomes"] == []


@pytest.mark.parametrize(
    "bad",
    [
        {"clicks": -1},
        {"clicks": True},
        {"clicks": 3.5},
        {"clicks": "9"},
        {"clicks": 3, "impressions": 0},
        {"clicks": 5, "impressions": 100, "sessions": 10},
        {"start": "2026-04-15"},
        {"end": "2101-02-01"},
        {"end": 0},
        {"start": "2026-02-30"},
        {"extra": "foo"},
        {"source": "chatgpt.com"},
        {"kind": "referral", "sessions": 10, "converted": 2},
        {"kind": "topic", "impressions": 33},
        {"kind": "topic", "topic": "New bags", "band": "40%"},
        {"band": "60–80%"},
    ],
)
def test_rejects_partial_or_mixed_owner_records(bad):
    with pytest.raises(ValueError):
        preview(PERIOD | {"clicks": 5, "impressions": 100} | bad)


@pytest.mark.parametrize(
    "text",
    [
        FILE + URL + ",2,100,2%,2\n",
        FILE.replace(URL, URL + "1"),
        FILE.replace(URL, URL + "#wrong"),
        FILE.replace("Top pages", "Top queries"),
        FILE.replace("Top pages", "Date"),
        FILE.replace("Clicks", "Impressions"),
        FILE.replace("Clicks", "Date"),
        FILE.replace(',24,"1,200"', ",24%,1200"),
        FILE.replace(',24,"1,200"', ",~,1200"),
        FILE.replace("Position", "Date"),
        FILE.replace("Position", "Start Date"),
        FILE.replace("Position", "Source"),
        FILE.replace("Position", "Device"),
        FILE.replace("Position", "Query group"),
        FILE + "a,b\n",
        FILE.replace("1,200", "1,2"),
        FILE + '"\n',
        FILE + ("https://outside.example/category,3,42,11%,2.0\n" * 1000),
    ],
)
def test_ambiguous_unrelated_and_malformed_rows_are_not_combined(text):
    with pytest.raises(ValueError):
        preview(PERIOD | {"table": text})


def test_referral_channel_and_optional_missing_counts_are_separate_series():
    table = f"Landing page\tSession source\tSessions\tConverted sessions\n{URL}\tchatgpt.com\t30\t2\n{URL}\tperplexity.ai\t18\t\n"
    common = PERIOD | {"kind": "referral", "table": table, "goal": "Demo signup", "source": "chatgpt.com"}
    a = preview(common)
    assert a["row"]["sessions"] == 30 and a["row"]["converted"] == 2 and not a["notes"]
    b = preview(common | {"source": "perplexity.ai"})
    assert b["row"]["sessions"] == 18 and b["row"]["converted"] is None and b["notes"]
    assert a["row"]["series"] != b["row"]["series"]
    same = preview(
        common | {"start": "2026-02-01", "end": "2026-02-28", "source": "CHATGPT.COM", "goal": "Demo Signup"}
    )
    assert a["row"]["series"] == same["row"]["series"]
    for patch in ({"context": "Desktop"}, {"goal": "Checkout"}):
        assert preview(common | patch)["row"]["series"] != a["row"]["series"]
    for patch in ({"goal": ""}, {"table": table.replace("\t2\n", "\t31\n")}, {"source": "other"}):
        with pytest.raises(ValueError):
            preview(common | patch)


def test_topic_share_stays_a_property_range_and_does_not_become_a_page_or_ctr():
    data = PERIOD | {"kind": "topic", "topic": "commuter backpacks"}
    for token in ("20%-40%", "20-40%", "20 – 40%"):
        row = preview(data | {"band": token})["row"]
        assert row["band"] == "20–40%" and row["target"] == "example.com" and row["impressions"] is None
    group = preview(
        data | {"table": "Query group,Impressions,Impression share\nCommuter backpacks,212,60–80%\nBags,24,-"}
    )
    with pytest.raises(ValueError, match="extra breakdowns"):
        preview(data | {"table": f"Query group,Impressions,Page\nCommuter backpacks,212,{URL}"})
    assert group["row"]["impressions"] == 212 and group["row"]["band"] == "60–80%" and group["skipped"] == 1
    web = preview(PERIOD | {"kind": "google_web", "clicks": 1, "impressions": 212})["row"]
    ai = preview(PERIOD | {"clicks": 1, "impressions": 212})["row"]
    assert len({group["row"]["series"], web["series"], ai["series"]}) == 3


def test_export_placeholders_and_draft_and_demo_rules(project):
    c, path = project
    data = PERIOD | {"table": "Page,Clicks,Impressions\n" + URL + ",0,0\n"}
    assert len(preview(data)["notes"]) == 2
    assert c.post(path + "/outcomes/preview", json=data | {"clicks": 0}).status_code == 422
    assert c.post(path + "/outcomes/preview", json=data | {"table": "a" * 2_000_001}).status_code == 422
    draft = c.post(BASE, json={"name": "Bag", "description": "A commuting bag with a sleeve."}).json()
    assert c.post(BASE + "/" + draft["id"] + "/outcomes/preview", json=data).status_code == 422
    assert c.post(BASE + "/geo-example/outcomes/preview", json=data).status_code == 404


def test_topic_starts_from_saved_property_but_never_masquerades_as_an_engine_query(project):
    c, path = project
    data = PERIOD | {"kind": "topic", "topic": "commuter backpacks", "band": "0–20%"}
    token = c.post(path + "/outcomes/preview", json=data).json()["preview"]
    result = c.post(path + "/outcomes", json={"entry": data, "preview": token}).json()
    row = result["outcomes"][0]
    detail = c.get(path + "/outcomes/" + row["id"] + "/topic").json()
    assert "commuter backpacks" in detail["prompt"] and detail["segment"] == "Search Console topic"
    assert detail["intent"] == "specific" and "answers" not in detail
    assert not c.get(path + "/coverage").json()["observed"]
    assert not c.get(path).json()["answers"]
    assert c.get(path + "/outcomes/unknown/topic").status_code == 404
    demo = c.get(BASE + "/geo-example").json()
    assert len(demo["outcomes"]) == 6 and len(demo["answers"]) == 18
    assert all(r["days"] == 28 for r in demo["outcomes"])
