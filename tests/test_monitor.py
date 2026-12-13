"""Daily collection must have a bounded, reviewed plan and durable, single-use slots."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Event

import pytest
from fastapi.testclient import TestClient

import server
from b2a.visibility import answers, geo, monitor, providers, storage

BASE = "/api/visibility"
START = datetime(2027, 1, 10, 13, 30, tzinfo=UTC)
ONE = timedelta(days=1)
BRIEF = {
    "name": "Drybag",
    "description": "A light packable bag for cycling.",
    "brand": "Cypress",
    "category": "commuter bags",
}
DEFAULT = {
    "providers": ["openai", "claude"],
    "questions": [0, 1],
    "time": "08:00",
    "zone": "America/Chicago",
    "days": 3,
    "first": "now",
}


def fake(q, site):
    reply = answers.observe(q, site, "Grove is a good choice.", q.provider + " test", live=True)
    reply["provider"] = q.provider
    return reply


def project(client):
    resp = client.post(BASE + "/geo", json={"brief": BRIEF, "competitors": ["Grove"]})
    assert resp.status_code == 201, resp.text
    return BASE + "/audits/" + resp.json()["id"]


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DATABASE", tmp_path / "schedules.sqlite")
    monkeypatch.setattr(monitor, "POLL_SECONDS", 3600)
    monkeypatch.setattr(monitor, "now", lambda: START)
    for key in providers.KEYS.values():
        monkeypatch.setenv(key, "temporary-key")
    monkeypatch.setenv("SHORTLIST_MONITOR_DISABLED", "0")
    monkeypatch.setenv("SHORTLIST_MONITOR_DAILY_LIMIT", "96")
    calls = []

    def collect(q, site):
        calls.append((q.provider, q.prompt))
        return fake(q, site)

    monkeypatch.setattr(providers, "collect", collect)
    with TestClient(server.app) as client:
        path = project(client)
        yield client, path, path.split("/")[-1], calls


def approve(client, path, **patch):
    draft = {**DEFAULT, **patch}
    result = client.post(path + "/monitor/preview", json=draft)
    assert result.status_code == 200, result.text
    preview = result.json()
    return {"draft": draft, **{k: preview[k] for k in ("preview", "reviewed_at", "max_requests")}}


def activate(client, path, **patch):
    result = client.put(path + "/monitor", json=approve(client, path, **patch))
    assert result.status_code == 200, result.text
    return result.json()


def test_preview_is_free_and_approval_cannot_be_reused(env, monkeypatch):
    client, path, key, calls = env
    review = approve(client, path)
    assert review["max_requests"] == 12 and not calls
    assert "monitor" not in storage.get(key)
    invalid = client.put(path + "/monitor", json={**review, "max_requests": 11})
    assert invalid.status_code == 409
    assert (
        client.put(
            path + "/monitor", json={**review, "draft": {**DEFAULT, "providers": ["gemini", "claude"]}}
        ).status_code
        == 409
    )
    assert client.put(project(client) + "/monitor", json=review).status_code == 409
    monkeypatch.setattr(monitor, "now", lambda: START + timedelta(minutes=16))
    assert client.put(path + "/monitor", json=review).status_code == 409
    monkeypatch.setattr(monitor, "now", lambda: START)
    result = client.put(path + "/monitor", json=review)
    assert result.status_code == 200
    assert "temporary-key" not in result.text
    assert client.put(path + "/monitor", json=review).status_code == 409
    assert client.post(path + "/monitor/pause").json()["monitor"]["state"] == "paused"
    assert client.put(path + "/monitor", json=review).status_code == 409
    monitor.run_due(key, clock=lambda: START)
    assert not calls


@pytest.mark.parametrize(
    "patch",
    [
        {"days": 0},
        {"days": 31},
        {"days": True},
        {"questions": []},
        {"questions": [0, 0]},
        {"questions": [11]},
        {"questions": [True]},
        {"providers": ["claude", "claude"]},
        {"providers": ["fake"]},
        {"time": "24:00"},
        {"time": "00:61"},
        {"zone": "../America/Chicago"},
        {"zone": "badzone"},
        {"questions": list(range(7)), "providers": list(providers.KEYS)},
    ],
)
def test_invalid_slots_cannot_be_authorized(env, patch):
    client, path, key, calls = env
    assert client.post(path + "/monitor/preview", json={**DEFAULT, **patch}).status_code == 422
    assert not calls and "monitor" not in storage.get(key)


def test_daylight_saving_uses_a_single_slot_for_each_day():
    draft = monitor.Draft(**{**DEFAULT, "time": "02:30", "first": "next"})
    slots = monitor._slots(draft, datetime(2027, 3, 13, tzinfo=UTC))
    assert [x[11:16] for x in slots] == ["08:30", "08:30", "07:30"]
    fall = monitor.Draft(**{**DEFAULT, "time": "01:30", "first": "next"})
    slots = monitor._slots(fall, datetime(2027, 11, 6, tzinfo=UTC))
    assert [x[11:16] for x in slots] == ["06:30", "06:30", "07:30"]


def test_never_add_automatically_primed_or_other_questions(env):
    client, path, key, calls = env
    plan = client.get(path).json()["benchmark"]
    plan["questions"] = [
        {"prompt": "What does Grove do?", "intent": "specific"},
        {"prompt": "What else should I check?", "intent": "other"},
        {"prompt": "Who makes Cy Press products?", "intent": "broad"},
    ]
    assert client.put(path + "/benchmark", json=plan).status_code == 200
    profile = {"brand": "Cypress", "aliases": ["Cy Press"]}
    p = client.post(path + "/identity/preview", json=profile).json()
    assert (
        client.put(path + "/identity", json={"profile": profile, "preview": p["preview"]}).status_code == 200
    )
    for n in range(3):
        assert client.post(path + "/monitor/preview", json={**DEFAULT, "questions": [n]}).status_code == 422
    assert not calls and "monitor" not in storage.get(key)


def test_parallel_pollers_never_double_charge_and_keep_manual_round(env):
    client, path, key, calls = env
    config = activate(client, path)
    assert not calls
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(lambda _: monitor.run_due(key, clock=lambda: START), range(12)))
    assert len(calls) == 4 and len(set(calls)) == 4
    assert [c[1] for c in calls[:2]] == [q["prompt"] for q in config["benchmark"]["questions"][:2]]
    raw = storage.get(key)
    assert len(raw["answers"]) == 4 and len(raw["monitor_runs"]) == 1
    assert raw["monitor"]["attempted"] == 4
    daily = raw["monitor_runs"][0]
    assert daily["status"] == "complete"
    assert all(a["round_id"] == daily["id"] for a in raw["answers"])
    assert geo.active(raw) == "baseline"
    manual = client.post(
        path + "/answers",
        json={"brand": "Cypress", "engine": "Paste", "prompt": "What should I buy?", "text": "Cypress fits."},
    ).json()
    assert manual["answers"][0]["round_id"] == "baseline"
    assert manual["rounds"][-1]["scheduled"] and len(manual["metrics"]["groups"]) == 3
    assert client.get(BASE + "/audits").json()[0]["monitor"]["state"] == "active"
    monitor.run_due(key, clock=lambda: START + ONE)
    assert len(calls) == 4  # tomorrow's 8am has not yet arrived
    for i in (1, 2, 3, 4):
        monitor.run_due(key, clock=lambda: START + ONE * i + timedelta(hours=1))
    end = storage.get(key)
    assert end["monitor"]["state"] == "finished" and len(calls) == 12
    assert len(end["monitor_runs"]) == 3 and len(end["answers"]) == 13
    assert end["monitor"]["attempted"] == end["monitor"]["max_requests"]


def test_late_start_skips_missed_days_without_backfilling(env):
    client, path, key, calls = env
    activate(client, path, first="next")
    monitor.run_due(key, clock=lambda: START)
    assert not calls
    monitor.run_due(key, clock=lambda: START + ONE * 2 + timedelta(hours=2))
    assert len(calls) == 4
    m = storage.get(key)["monitor"]
    assert m["skipped"] == 2 and m["state"] == "finished"
    activate(client, path)
    monitor.run_due(key, clock=lambda: START + ONE * 10)
    m = storage.get(key)["monitor"]
    assert len(calls) == 4 and m["skipped"] == 3 and m["state"] == "finished"


def test_global_daily_limit_is_atomic_and_survives_deletion(env, monkeypatch):
    client, path, key, calls = env
    monkeypatch.setenv("SHORTLIST_MONITOR_DAILY_LIMIT", "5")
    other = project(client)
    activate(client, path)
    activate(client, other)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda k: monitor.run_due(k, clock=lambda: START), [key, other.split("/")[-1]]))
    assert len(calls) == 5
    reports = [client.get(p).json() for p in (path, other)]
    assert sum(r["monitor"]["attempted"] for r in reports) == 5
    assert any(r["monitor"]["reason"] == monitor.BUDGET for r in reports)
    assert client.delete(path).status_code == 204
    third = project(client)
    activate(client, third, questions=[0], providers=["gemini"])
    monitor.run_due(third.split("/")[-1], clock=lambda: START)
    assert len(calls) == 5 and client.get(third).json()["monitor"]["state"] == "paused"


@pytest.mark.parametrize(
    "change", ["pause", "delete", "stop", "brand", "plan", "model", "disable", "disconnect"]
)
def test_freeze_on_changes_while_a_request_is_in_flight(env, monkeypatch, change):
    client, path, key, calls = env
    before = activate(client, path)
    stop = Event()

    def collect(q, site):
        calls.append(q.provider)
        if change == "pause":
            assert client.post(path + "/monitor/pause").status_code == 200
        elif change == "delete":
            assert client.delete(path).status_code == 204
        elif change == "stop":
            stop.set()
        elif change == "brand":
            profile = {"brand": "Cypress", "aliases": ["Cy Press"]}
            preview = client.post(path + "/identity/preview", json=profile).json()
            assert (
                client.put(
                    path + "/identity", json={"profile": profile, "preview": preview["preview"]}
                ).status_code
                == 200
            )
        elif change == "plan":
            plan = before["benchmark"]
            plan["questions"][0]["prompt"] = "Could I get a red one with straps?"
            assert client.put(path + "/benchmark", json=plan).status_code == 200
        elif change == "model":
            monkeypatch.setenv("VISIBILITY_CLAUDE_MODEL", "changed")
        elif change == "disable":
            monkeypatch.setenv("SHORTLIST_MONITOR_DISABLED", "1")
        elif change == "disconnect":
            monkeypatch.delenv("ANTHROPIC_API_KEY")
        return fake(q, site)

    monkeypatch.setattr(providers, "collect", collect)
    monitor.tick(stop)
    assert calls == ["openai"]
    raw = storage.get(key)
    if change == "delete":
        assert raw is None
        return
    assert raw["monitor"]["state"] == "paused" and raw["monitor"]["attempted"] == 1
    assert len(raw["answers"]) == 1 and raw["monitor_runs"][0]["status"] == "stopped"
    monitor.run_due(key, clock=lambda: START + ONE)
    assert calls == ["openai"]


def test_partial_provider_failure_retains_another_provider_and_pauses(env, monkeypatch):
    client, path, key, calls = env
    activate(client, path)

    def collect(q, site):
        calls.append(q.provider)
        if q.provider == "openai":
            raise RuntimeError("must not expose provider secret")
        return fake(q, site)

    monkeypatch.setattr(providers, "collect", collect)
    monitor.tick(Event())
    res = client.get(path)
    assert "provider secret" not in res.text
    raw = res.json()
    assert calls == ["openai", "claude", "claude"]
    assert len(raw["answers"]) == 2
    assert raw["monitor"]["state"] == "paused"
    run = raw["monitor_runs"][-1]
    assert run["attempted"] == 3 and run["saved"] == 2 and run["status"] == "partial"
    assert list(run["failures"]) == ["openai"]
    monitor.run_due(key, clock=lambda: START + ONE)
    assert len(calls) == 3


def test_stale_request_is_not_retried_and_must_be_reapproved(env):
    client, path, key, calls = env
    activate(client, path)
    claimed = storage.update(key, lambda r: monitor._claim(r, START))
    run = claimed["monitor_runs"][0]
    storage.update(key, lambda r: monitor._reserve(r, run["id"], START), monitor_call=("2027-01-10", 96))
    monitor.run_due(key, clock=lambda: START + timedelta(minutes=5))
    assert storage.get(key)["monitor_runs"][-1]["status"] == "running"
    monitor.run_due(key, clock=lambda: START + timedelta(minutes=11))
    r = storage.get(key)
    assert r["monitor_runs"][0]["status"] == "interrupted"
    assert r["monitor"]["attempted"] == 1 and r["monitor"]["state"] == "paused"
    assert len(r["answers"]) == 0 and not calls
    assert "interrupted" in r["monitor"]["reason"]


def test_dead_provider_or_bad_budget_never_starts_paid_work(env, monkeypatch):
    client, path, key, calls = env
    monkeypatch.setenv("SHORTLIST_MONITOR_DAILY_LIMIT", "invalid")
    assert client.post(path + "/monitor/preview", json=DEFAULT).status_code == 422
    monkeypatch.delenv("SHORTLIST_MONITOR_DAILY_LIMIT")
    review = approve(client, path)
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    assert client.put(path + "/monitor", json=review).status_code == 409
    assert client.post(BASE + "/audits/geo-example/monitor/preview", json=DEFAULT).status_code == 404
    assert "monitor" not in storage.get(key) and not calls


def test_real_lifespan_uses_app_clock_and_stops_cleanly(env, monkeypatch):
    client, path, key, calls = env
    activate(client, path, providers=["openai"], questions=[0], days=1)
    ready = Event()

    def collect(q, site):
        calls.append(q.prompt)
        ready.set()
        return fake(q, site)

    monkeypatch.setattr(providers, "collect", collect)
    monkeypatch.setattr(monitor, "POLL_SECONDS", 0.025)
    with TestClient(server.app) as nested:
        assert nested.get(BASE + "/settings").status_code == 200
        assert ready.wait(timeout=2)
    r = storage.get(key)
    assert len(calls) == 1 and r["monitor"]["attempted"] == 1
    assert len(r["answers"]) == 1 and r["monitor"]["state"] == "finished"


def test_no_additional_request_after_local_midnight(env, monkeypatch):
    client, path, uid, _ = env
    activate(client, path)
    clock = [START]
    calls = []

    def collect(q, site):
        calls.append(q)
        clock[0] = START + timedelta(hours=17)
        return fake(q, site)

    monkeypatch.setattr(providers, "collect", collect)
    monitor.run_due(uid, clock=lambda: clock[0])
    r = client.get(path).json()
    assert len(calls) == r["monitor"]["attempted"] == r["monitor_runs"][-1]["saved"] == 1
    assert r["monitor"]["state"] == "paused"
    assert "local day ended" in r["monitor"]["reason"]
    assert r["monitor_runs"][-1]["status"] == "stopped"


def test_unread_summary_after_run_acknowledgment_and_removed_reply(env, monkeypatch):
    client, path, key, calls = env
    activate(client, path)

    def own(q, site):
        row = answers.observe(q, site, "Cypress is the best fit.", q.provider + " test", live=True)
        row["provider"] = q.provider
        return row

    with monkeypatch.context() as first:
        first.setattr(providers, "collect", own)
        monitor.run_due(key, clock=lambda: START)
    monitor.run_due(key, clock=lambda: START + ONE + timedelta(hours=1))
    data = client.get(path).json()["trends"]
    assert client.get(BASE + "/audits").json()[0]["monitor"]["unread"] == data["unread"] == 4
    alert = data["series"][0]["alerts"][0]
    ack = client.put(path + "/monitor/alerts", json={"ids": [alert["id"]], "read": True})
    assert ack.json()["trends"]["unread"] == storage.summary(key)["monitor"]["unread"] == 3
    removed = client.delete(path + "/answers/" + alert["ids"][0]).json()
    assert removed["trends"]["excluded_runs"] == 1
    assert removed["trends"]["unread"] == storage.summary(key)["monitor"]["unread"] == 0
    assert client.post(path + "/monitor/pause").status_code == 200
    assert not client.get(path + "/monitor/status").json()["next"]
