"""Evidence-preserving trends and actionable changes, separate from the page score."""

from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

import server
from b2a.visibility import answers, api, storage
from b2a.visibility.audit import Brief, analyze
from b2a.visibility.network import Page

SITE = "https://store.example.org/pack?size=22"
REVIEW = "https://trail.example.net/roundup"
TOPIC = "Which packs are best for commuters?"
FIT = "Which bags take a 16-inch laptop?"


def project():
    r = analyze(
        Brief(url=SITE, brand="Cypress", category="commuter bags"),
        Page(SITE, 200, b"<h1>City Pack</h1><p>Padded 16-inch sleeve.</p>"),
    )
    r["created_at"] = "2026-04-01T09:00:00+00:00"
    r["geo_rounds"] = [
        {"id": "b" * 32, "created_at": "2026-04-02T09:00:00+00:00", "name": "Retest", "note": ""}
    ]
    return r


def add(r, current=False, *, verdict="recommended", text="Cypress suits commuters.", links=(SITE,), **extras):
    base = dict(
        intent="broad",
        brand="Cypress",
        competitors=["Grove", "Arc"],
        engine="Model A",
        prompt=TOPIC,
        segment="Cycling",
        search_setting="on",
        text=text,
        sources=list(links),
    )
    a = answers.import_answer(answers.ImportAnswer(**{**base, **extras}), SITE)
    a["review"]["verdict"] = verdict
    a["round_id"] = r["geo_rounds"][-1]["id"] if current else "baseline"
    r["answers"].insert(0, a)
    return a


def only(r):
    (series,) = api._present(r)["trends"]["series"]
    return series


def test_losses_rank_a_recommendation_ahead_of_a_citation_with_exact_evidence():
    r = project()
    score = deepcopy(r["summary"])
    prior = add(r)
    add(r, prompt=FIT)
    after = add(r, True, text="Grove has a large sleeve.", verdict="absent", links=[REVIEW])
    add(r, True, prompt=FIT, links=["https://store.example.org/policy"])
    s = only(r)
    a, b = s["actions"]
    assert a["title"] == "Recommendation down" and b["title"] == "Page citation down"
    assert a["prior"] == [prior["id"]] and a["ids"] == [after["id"]]
    assert [x["name"] for x in a["changes"]] == [
        "Recommended",
        "Audited page",
        "Site citations",
        "Mentions",
        "Grove",
    ]
    assert a["rivals"] == ["Grove"] and s["unread"] == 2
    assert s["points"][-1]["rates"]["peers"] == {"Grove": 50, "Arc": 0}
    assert s["points"][-1]["rates"]["site"] == 50 and s["points"][-1]["rates"]["page"] == 0
    dropped = next(row for row in s["citations"] if row["url"] == SITE)
    assert dropped["state"] == "lost" and dropped["counts"] == [2, 0]
    assert len(dropped["ids"][0]) == 2 and not dropped["ids"][1]
    assert r["summary"] == score


def test_repeats_in_one_question_do_not_change_another_questions_weight():
    r = project()
    for current in [False, True]:
        for _ in range(1 if not current else 10):
            add(r, current, links=[SITE, SITE + "&utm_medium=referral"])
        add(r, current, prompt=FIT, verdict="absent", text="Grove.", links=[REVIEW])
    s = only(r)
    assert all(p["rates"]["mentions"] == 50 for p in s["points"])
    assert s["points"][0]["rates"] == s["points"][1]["rates"]
    assert not s["alerts"]
    assert len(s["citations"]) == 2
    source = next(row for row in s["citations"] if row["official"])
    assert source["counts"] == [1, 1] and source["state"] == "kept" and len(source["ids"][-1]) == 10


@pytest.mark.parametrize(
    "patch",
    [
        {"engine": "Other"},
        {"context": "Netherlands"},
        {"segment": "Travel"},
        {"competitors": ["Grove"]},
        {"search_setting": "off"},
        {"intent": "specific"},
        {"prompt": TOPIC + " Explain."},
        {"brand": "Juniper"},
    ],
)
def test_changed_inputs_cannot_make_alerts_or_comparisons(patch):
    r = project()
    add(r)
    add(r, True, text="Grove.", verdict="absent", links=[REVIEW], **patch)
    data = api._present(r)["trends"]
    assert len(data["series"]) == 2 and data["unread"] == 0
    assert all(len(s["points"]) == 1 for s in data["series"])


def test_partial_reviews_and_unavailable_citations_are_gaps():
    r = project()
    add(r)
    add(r, True, links=[], verdict="unreviewed")
    add(r, True, links=[REVIEW], verdict="absent")
    series = only(r)
    rates = series["points"][-1]["rates"]
    assert rates["recommended"] is None and rates["page"] is None and rates["site"] is None
    assert not series["alerts"]
    assert next(s["state"] for s in series["citations"] if s["official"]) == "unknown"
    r["answers"][1]["citation_incomplete"] = True
    r["answers"][1]["cited"] = False
    assert next(s["state"] for s in only(r)["citations"] if s["official"]) == "unknown"


def test_partial_runs_never_enter_trends_and_completed_runs_stay_separate():
    r = project()
    add(r)
    a = add(r, True, verdict="absent", text="Grove.", links=[REVIEW])
    r["geo_rounds"] = []
    run = {
        "id": a["round_id"],
        "status": "partial",
        "name": "Attempt",
        "saved": 1,
        "expected": 2,
        "started_at": a["created_at"],
    }
    r["monitor_runs"] = [run]
    data = api._present(r)["trends"]
    assert data["excluded_runs"] == 1 and not data["unread"]
    assert len(only(r)["points"]) == 1
    run.update(status="complete", expected=1)
    data = api._present(r)["trends"]
    assert len(data["series"]) == 2 and data["series"][0]["scheduled"] and data["unread"] == 0


def test_matching_brand_and_other_prompts_do_not_change_alerts():
    r = project()
    add(r)
    add(r, True)
    for prompt in ("Which alternative to Grove?", "Why Cypress?", "Is store.example.org any good?"):
        add(r, True, prompt=prompt, verdict="absent", text="Grove.")
    add(r, True, prompt=FIT, intent="other", verdict="against")
    assert only(r)["questions"] == 1 and only(r)["unread"] == 0


def test_acknowledgment_survives_reload_and_review_correction_recomputes_history(monkeypatch, tmp_path):
    r = project()
    add(r)
    a = add(r, True, verdict="against")
    r["geo_rounds"].append(
        {"id": "c" * 32, "created_at": "2026-04-03T09:00:00+00:00", "name": "Third", "note": ""}
    )
    add(r, True)
    monkeypatch.setattr(storage, "DATABASE", tmp_path / "alerts.sqlite")
    storage.save(r)
    path = "/api/visibility/audits/" + r["id"]
    with TestClient(server.app) as client:
        res = client.get(path).json()
        (series,) = res["trends"]["series"]
        assert not series["actions"] and len(series["alerts"]) == 1
        token = series["alerts"][0]["id"]
        read = client.put(path + "/monitor/alerts", json={"ids": [token], "read": True})
        assert read.status_code == 200 and client.get(path).json()["trends"]["unread"] == 0
        undo = client.put(path + "/monitor/alerts", json={"ids": [token], "read": False})
        assert undo.json()["trends"]["unread"] == 1
        change = client.put(path + "/answers/" + a["id"] + "/review", json={"verdict": "recommended"})
        assert change.json()["trends"]["unread"] == 0
        assert client.put(path + "/monitor/alerts", json={"ids": [token], "read": True}).status_code == 409
        removed = client.delete(path + "/answers/" + a["id"]).json()
        assert len(removed["trends"]["series"][0]["points"]) == 2
        assert "trends" not in storage.get(r["id"])


def test_empty_or_primed_has_no_series():
    r = project()
    add(r, prompt="Do you like Cypress?")
    assert api._present(r)["trends"] == {"series": [], "unread": 0, "excluded_runs": 0}


def test_competitor_can_gain_without_displacing_brand():
    r = project()
    add(r)
    add(r, True, text="Cypress and Grove suit commuters.")
    series = only(r)
    assert series["points"][-1]["rates"]["mentions"] == 100
    assert series["points"][-1]["rates"]["competing"] == 0
    (change,) = series["alerts"]
    assert change["title"] == "Competitor gaining"
    assert change["changes"] == [{"name": "Grove", "before": 0, "after": 100}]


def test_removed_scheduled_answer_excludes_all_remaining_series_in_that_run():
    r = project()
    add(r)
    a = add(r, True, verdict="absent", text="Grove.", links=[REVIEW])
    r["geo_rounds"] = []
    r["monitor_runs"] = [
        dict(
            id=a["round_id"],
            status="complete",
            name="Automatic",
            saved=2,
            expected=2,
            started_at=a["created_at"],
        )
    ]
    data = api._present(r)["trends"]
    assert len(data["series"]) == 1
    assert data["excluded_runs"] == 1 and not data["series"][0]["scheduled"]


def test_overview_from_saved_copy_and_local_dates_is_stable_and_read_only(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATABASE", tmp_path / "read-only.sqlite")
    with TestClient(server.app) as client:
        first = client.get("/api/visibility/audits/monitor-example").json()
        second = client.get("/api/visibility/audits/monitor-example").json()
        assert first["trends"] == second["trends"]
        assert first["demo"] and len(first["answers"]) == 84
        a, b = first["trends"]["series"]
        assert a["actions"][0]["title"] == "Recommendation down"
        assert a["actions"][0]["page_fix"]["quote"] == "The padded sleeve fits a 16-inch laptop."
        assert a["actions"][0]["page_fix"]["quote"] not in next(
            row["text"] for row in first["answers"] if row["id"] == a["actions"][0]["ids"][0]
        )
        assert a["points"][-1]["local_date"] == "2026-06-14"
        assert any(c["state"] == "lost" for c in b["citations"])
        assert first["revenue"][0]["net"] == 117600
        assert client.get("/api/visibility/audits").json() == []
        assert client.post("/api/visibility/audits/monitor-example/monitor/pause").status_code == 404


def test_ungrounded_detail_is_never_used_as_evidence():
    r = project()
    add(r, prompt="Which bags support 40-inch laptops?", text="Cypress promises 40-inch capacity.")
    add(r, True, prompt="Which bags support 40-inch laptops?", verdict="absent", text="Try Grove instead.")
    fix = only(r)["actions"][0]["page_fix"]
    assert not fix["quote"]
    assert "40-inch" in fix["action"] and "verified" in fix["action"]


def test_reviewed_rank_erosion_without_a_lost_recommendation_is_visible():
    r = project()
    before = add(r, text="Cypress is our first choice.")
    after = add(r, True, text="Cypress is now third.")
    # A name or ordinal in ordinary prose cannot create a position.
    assert only(r)["positions"][0]["positions"] == [None, None]
    before["review"]["position"] = 1
    assert not only(r)["alerts"]
    after["review"]["position"] = 3
    group = only(r)
    assert group["points"][1]["rates"]["recommended"] == 100
    assert group["positions"][0]["positions"] == [1, 3]
    assert group["positions"][0]["ids"] == [[before["id"]], [after["id"]]]
    (change,) = group["alerts"]
    assert change["title"] == "Shortlist position down"
    assert change["changes"] == [{"name": "Position", "unit": "position", "before": 1, "after": 3}]
    repeat = add(r, True)
    assert only(r)["positions"][0]["positions"] == [1, None] and not only(r)["alerts"]
    repeat["review"]["position"] = 2
    assert only(r)["positions"][0]["positions"] == [1, 2.5]
    before["review"]["position"] = 4
    assert not only(r)["alerts"]


@pytest.mark.parametrize("value", [0, -1, 101, True, "3", 1.5])
def test_invalid_or_unreviewed_positions_are_rejected(value):
    with pytest.raises(ValueError):
        answers.AnswerReview(verdict="recommended", position=value)
    with pytest.raises(ValueError, match="recommended"):
        answers.AnswerReview(verdict="considered", position=2)


def test_monitor_keeps_the_size_limit_and_finds_the_table_among_matching_copy():
    from b2a.visibility import optimization

    r = project()
    table = "Product dimensions 12oz: 6.2(H) x 3.5(D). 18oz: 7.6(H) x 4.3(D)."
    r["passages"] = [f"Everyday travel mugs with insulated handles in style {i}." for i in range(9)]
    r["passages"].append(table)
    prompt = "Which 12 oz insulated travel mugs are no more than 4 inches in diameter?"
    reply = add(r, prompt=prompt, text="Consider Grove.", verdict="absent", links=())
    fix = only(r)["actions"][0]["page_fix"]
    assert "no more than 4 inches in diameter" in fix["action"]
    assert fix["quote"] in table and "3.5(D)" in fix["quote"]
    assert fix["quote"].startswith("dimensions 12oz")
    assert optimization.opportunity(r, reply)["evidence"][0]["quote"] == table
    r["benchmark"] = {"brand": "Cypress", "questions": [{"prompt": prompt, "intent": "specific"}]}
    check = optimization.coverage(api._present(r), None)["planned"][0]
    assert check["excerpts"][0]["quote"] == table
    assert "no more than 4 inches in diameter" in check["action"]


def test_monitor_surfaces_variant_price_instead_of_losing_it_in_repeated_descriptions():
    from b2a.visibility import optimization

    r = project()
    sales = "Special price $32.00. Regularly $39.00. Selected finish is out of stock."
    r["passages"] = [f"Insulated travel mugs in bright colors, style {i}" for i in range(9)] + [
        "The insulated travel mugs have been resold for $300.",
        sales,
    ]
    reply = add(r, prompt="Which insulated travel mugs in bright colors cost under $35?")
    assert optimization.opportunity(r, reply)["evidence"][0]["quote"] == sales
    fix = optimization.page_fix(r, reply["prompt"])
    assert "stock" in fix["action"] and "under $35" in fix["action"]
    assert fix["quote"] == sales
