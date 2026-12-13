"""Independent search-demand observations never become assistant observations."""

import pytest
from fastapi.testclient import TestClient

import server
from b2a.visibility import answers, benchmark, demand, network, storage

BASE = "/api/visibility/audits"
QUESTION = {
    "brand": "Maple",
    "competitors": ["Oak", "Pine"],
    "engine": "Example",
    "search_setting": "on",
    "intent": "broad",
    "context": "US",
    "prompt": "Which bags are best for a commuter?",
    "text": "Pine makes a popular commuter bag.",
}
DATA = {
    "market": "United States",
    "sector": "Commuter bags",
    "source": "Independent monthly search study",
    "start": "2025-04-01",
    "end": "2026-03-31",
    "volumes": {"Maple": 0, "Oak": 9, "Pine": 99},
}


def observed(**fields):
    return answers.import_answer(answers.ImportAnswer(**(QUESTION | fields)), "https://shop.example.com/bag")


def group(rows):
    return benchmark.metrics(rows)["groups"][0]


def test_equal_prompt_weight_ignores_repetition_and_case_differences_in_brand_spelling():
    standard = [observed(segment=str(n)) for n in range(9)]
    specific = observed(
        text="Maple is my pick. Maple is $80. Oak is another option.",
        competitors=["pine", "OAK"],
        prompt="Which bags fit bike commuters under $100?",
        intent="specific",
    )
    rows = standard + [specific, observed(prompt="How do I buy Pine?"), observed(intent="other")]
    summary = demand.compare(group(rows), DATA)
    assert summary["all"]["questions"] == 2 and summary["all"]["replies"] == 10
    assert summary["all"]["draws"] == 0 and summary["all"]["slope"] == 0
    assert [r["rate"] for r in summary["all"]["brands"]] == [50, 50, 50]
    assert [r["index"] for r in summary["all"]["brands"]] == [100, 100, 100]
    assert summary["broad"]["slope"] == 50 and summary["specific"]["slope"] == -50
    assert summary["specific"]["brands"][0]["hits"] == 1
    assert summary["all"]["frequent_slope"] is None and summary["all"]["frequent"] == 1
    assert summary["all"]["brands"][0]["volume"] == 0


def test_mixed_intent_text_is_in_overall_once_and_left_out_of_segment_comparisons():
    data = demand.compare(group([observed(), observed(intent="specific", text="Maple is good.")]), None)
    assert data["mixed"] == data["all"]["questions"] == 1
    assert data["broad"] is data["specific"] is data["all"]["slope"] is None
    assert data["all"]["brands"][0]["rate"] == 50 and data["all"]["brands"][0]["volume"] is None


@pytest.mark.parametrize("values", [(1, 1, 1), (0, 5, None)])
def test_missing_or_constant_volumes_leave_association_unknown(values):
    ref = DATA | {"volumes": dict(zip(DATA["volumes"], values))}
    section = demand.compare(group([observed(text="Several options are available.")]), ref)["all"]
    assert section["slope"] is None and all(r["index"] is None for r in section["brands"])
    assert section["brands"][2]["volume"] == values[2]


def test_no_brand_mentions_leave_the_slope_and_relative_index_unavailable():
    result = demand.compare(group([observed(text="Several options are available.")]), DATA)["all"]
    assert result["slope"] is None and all(v["index"] is None for v in result["brands"])
    assert all(v["rate"] == 0 for v in result["brands"])


def test_prompt_resampling_is_deterministic_preserves_clusters_and_uses_each_name_once():
    rows = [
        observed(
            prompt=f"Which bags are best for a commuter in city {i}?",
            text="Maple and Pine." if i < 5 else "Oak and Pine, Pine or Pine.",
        )
        for i in range(10)
    ]
    first = demand.compare(group(rows), DATA)
    second = demand.compare(group(list(reversed(rows)) + rows), DATA)
    s = first["all"]
    assert s["draws"] == 1000 and s["slope"] == s["frequent_slope"] == 25
    assert s["slope_range"] == second["all"]["slope_range"]
    assert s["slope_range"][0] < 25 < s["slope_range"][1]
    assert s["brands"][2]["range"] == [100, 100] and s["brands"][2]["hits"] == 10
    assert s["brands"][0]["range"] == second["all"]["brands"][0]["range"]
    assert s["brands"][0]["range"][0] < 50 < s["brands"][0]["range"][1]


@pytest.mark.parametrize(
    "patch",
    [
        {"volumes": {"A": None, "B": 12}},
        {"volumes": {"A": 5, "a": 7}},
        {"volumes": {"A": -1, "B": 1}},
        {"volumes": {"A": 1, "B": True}},
        {"volumes": {"A": 0, "B": 3.1}},
        {"volumes": {"A": 1, "B": 10**13}},
        {"source": " "},
        {"sector": ""},
        {"market": None},
        {"start": "2026-05-01"},
        {"end": "2100-01-01"},
        {"end": 0},
        {"inferred": True},
    ],
)
def test_reject_mislabeled_and_unusable_references(patch):
    with pytest.raises(ValueError):
        demand.Reference(**(DATA | patch))


def test_reference_is_optional_reversible_and_bound_to_brand_list_and_context(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATABASE", tmp_path / "projects.db")
    monkeypatch.setattr(network, "fetch", lambda *a, **kw: pytest.fail("unexpected network call"))
    with TestClient(server.app) as c:
        project = c.post(
            BASE, json={"name": "Bag", "brand": "Maple", "description": "A practical commuter bag."}
        ).json()
        uri = BASE + "/" + project["id"]
        for patch in [{}, {"engine": "Other"}, {"context": "France"}, {"competitors": ["Pine"]}]:
            response = c.post(uri + "/answers", json=QUESTION | patch)
            assert response.status_code == 200, response.text
        report = response.json()
        changed, france, other, core = report["metrics"]["groups"]
        assert core["demand_scope"] == other["demand_scope"]
        assert len({core["demand_scope"], changed["demand_scope"], france["demand_scope"]}) == 3

        def read(g):
            return c.get(uri + "/rounds/baseline/groups/" + g["key"] + "/demand").json()["all"]

        assert read(core)["slope"] is None
        path = uri + "/demand/" + core["demand_scope"]
        body = {"reference": DATA}
        assert c.put(path, json={"reference": DATA | {"volumes": {"Pine": 8, "Oak": 2}}}).status_code == 409
        item = c.put(path, json=body)
        assert item.status_code == 200, item.text
        result = item.json()
        for key in ("answers", "metrics", "summary", "checks", "rounds"):
            assert result[key] == report[key]
        assert read(core)["slope"] == read(other)["slope"] == 50
        assert read(changed)["slope"] is read(france)["slope"] is None
        assert c.put(path, json=body).status_code == 409
        existing = result["demand"][core["demand_scope"]]
        saved = c.put(path, json={"reference": DATA | {"source": "Updated"}, "prior": existing["id"]})
        latest = saved.json()["demand"][core["demand_scope"]]
        assert latest["source"] == "Updated"
        assert c.delete(path + "/" + existing["id"]).status_code == 409
        assert not c.delete(path + "/" + latest["id"]).json()["demand"]
        assert read(core)["slope"] is None
        assert c.get(uri + "/rounds/stale/groups/" + core["key"] + "/demand").status_code == 404
        assert c.put(BASE + "/geo-example/demand/x", json=body).status_code == 404
