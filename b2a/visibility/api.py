from __future__ import annotations

import os
from contextlib import contextmanager
from threading import BoundedSemaphore

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import (
    answers,
    benchmark,
    catalog,
    demand,
    geo,
    identity,
    monitor,
    optimization,
    outcomes,
    providers,
    rankings,
    research,
    revenue,
    robots,
    storage,
    trials,
    trends,
)
from .audit import Brief, audit
from .example import example, geo_example
from .feed import FeedRow
from .monitor_example import monitor_example
from .network import InvalidURL, ReadError
from .sources import SOURCES

router = APIRouter(prefix="/api/visibility", tags=["Visibility"])
_slots = BoundedSemaphore(3)


@contextmanager
def _capacity():
    if not _slots.acquire(blocking=False):
        raise HTTPException(429, "This workspace has three active requests. Try again when one finishes.")
    try:
        yield
    finally:
        _slots.release()


def _present(report):
    result = {
        **trends.project(report),
        "feed_warnings": catalog.discrepancies(report, report["feed"]) if report.get("feed") else [],
        "coverage_version": geo.key(
            [
                report.get("benchmark"),
                (report.get("research") or {}).get("id"),
                report.get("identity"),
                [a["id"] for a in report["answers"]],
            ]
        ),
        "question_flags": identity.question_flags(report),
        "suggested_questions": benchmark.suggestions(report),
    }
    result.pop("_order_keys", None)
    return result


def _required(report):
    if report is None:
        raise HTTPException(404, "This report is unavailable. It may have been deleted.")
    return _present(report)


def _saved(audit_id):
    return _required(storage.get(audit_id))


@router.get("/settings")
def settings():
    return {
        "sources": SOURCES,
        "web_search": bool(os.getenv("OPENAI_API_KEY", "").strip()),
        "providers": providers.connected(),
        "provider_models": providers.models(),
        "monitor_daily_limit": monitor.daily_limit(),
        "revenue_currencies": revenue.CURRENCIES,
        "shoppers": bool(os.getenv("ANTHROPIC_API_KEY")),
    }


@router.post("/robots")
def check_robots(body: robots.RobotsInput):
    with _capacity():
        try:
            return robots.inspect(body)
        except InvalidURL as exc:
            raise HTTPException(422, str(exc)) from exc


@router.get("/audits")
def history():
    return storage.history()


@router.post("/audits", status_code=201)
def create(brief: Brief):
    if brief.previous_id:
        previous = _saved(brief.previous_id)
        # Drafts can precede or follow a public page. A page-to-page
        # comparison always stays on the original URL.
        previous_url = previous["brief"]["url"]
        if brief.url and previous_url and previous_url != brief.url:
            raise HTTPException(422, "Choose a previous audit of this same URL.")
    with _capacity():
        try:
            fresh = audit(brief)
            if (
                brief.previous_id
                and fresh["url"]
                and fresh["url"] == previous["url"]
                and previous.get("identity")
            ):
                fresh["identity"] = previous["identity"]
            return _present(storage.save(fresh))
        except InvalidURL as exc:
            raise HTTPException(422, str(exc)) from exc
        except ReadError as exc:
            raise HTTPException(502, str(exc)) from exc


@router.post("/geo", status_code=201)
def start_geo(body: benchmark.Project):
    """A single atomic save of a page audit and its editable, unbranded question set."""
    with _capacity():
        try:
            report = audit(body.brief)
        except InvalidURL as exc:
            raise HTTPException(422, str(exc)) from exc
        except ReadError as exc:
            raise HTTPException(502, str(exc)) from exc
        questions = [
            q
            for q in benchmark.suggestions(report)
            if q["intent"] != "other"
            and not any(
                answers.in_prompt(n, q["prompt"])
                for n in [body.brief.brand, *body.competitors, report["domain"]]
            )
        ]
        if not questions:
            raise HTTPException(422, "Use a category or buyer question that leaves out the tracked names.")
        report["benchmark"] = benchmark.Plan(
            brand=body.brief.brand, competitors=body.competitors, questions=questions
        ).model_dump()
        return _present(storage.save(report))


@router.get("/audits/{audit_id}")
def report(audit_id: str):
    if audit_id == "monitor-example":
        return _present(monitor_example())
    if audit_id == "geo-example":
        return _present(geo_example())
    if audit_id in {"example", "example-revised"}:
        return _present(example(audit_id == "example-revised"))
    return _saved(audit_id)


@router.delete("/audits/{audit_id}", status_code=204)
def remove(audit_id: str):
    if not storage.delete(audit_id):
        raise HTTPException(404, "This report is unavailable.")


class Progress(BaseModel):
    completed: bool


@router.put("/audits/{audit_id}/tasks/{key}")
def task(audit_id: str, key: str, body: Progress):
    def toggle(r):
        if not any(c["id"] == key and c["status"] != "pass" and c["action"] for c in r["checks"]):
            raise HTTPException(404, "No such action.")
        r["completed"] = [x for x in r["completed"] if x != key]
        if body.completed:
            r["completed"].append(key)

    return _required(storage.update(audit_id, toggle))


def _add(original, observations):
    # A long provider request belongs to the round in which it was issued.
    for answer in observations:
        answer["round_id"] = geo.active(original)

    def append(report):
        _check_peers(report, observations)
        report["answers"] = observations[::-1] + report["answers"]

    return _required(storage.update(original["id"], append))


def _check_peers(report, rows):
    try:
        identity.validate_names(report.get("identity"), rows)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/audits/{audit_id}/answers")
def attach(audit_id: str, body: answers.ImportAnswer):
    original = _saved(audit_id)
    return _add(original, [answers.import_answer(body, original["url"])])


@router.post("/audits/{audit_id}/search")
def search(audit_id: str, body: answers.SearchQuestion):
    with _capacity():
        try:
            original = _saved(audit_id)
            _check_peers(original, [body.model_dump()])
            return _add(original, [providers.collect(body, original["url"])])
        except answers.SearchUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc


@router.delete("/audits/{audit_id}/answers/{answer_id}")
def delete_answer(audit_id: str, answer_id: str):
    def discard(r):
        r["answers"] = [a for a in r["answers"] if a["id"] != answer_id]
        if "source_notes" in r:
            cited = {s["url"] for a in r["answers"] for s in a["sources"]}
            r["source_notes"] = {url: note for url, note in r["source_notes"].items() if url in cited}

    return _required(storage.update(audit_id, discard))


@router.put("/audits/{audit_id}/answers/{answer_id}/review")
def review_answer(audit_id: str, answer_id: str, body: answers.AnswerReview):
    def review(report):
        _answer(report, answer_id)["review"] = body.model_dump(exclude_none=True)

    return _required(storage.update(audit_id, review))


@router.put("/audits/{audit_id}/feed")
def save_feed(audit_id: str, body: FeedRow):
    def save(report):
        if report["kind"] != "product":
            raise HTTPException(422, "Select a product page to prepare a feed row.")
        report["feed"] = body.row()

    return _required(storage.update(audit_id, save))


@router.post("/audits/{audit_id}/catalog")
def check_catalog(audit_id: str, body: catalog.CatalogInput):
    with _capacity():
        report = _saved(audit_id)
        if report["kind"] != "product":
            raise HTTPException(422, "Choose a product audit to review a catalog.")
        try:
            return catalog.check(report, body)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc


@router.post("/audits/{audit_id}/research")
def investigate(audit_id: str, body: research.ResearchInput):
    with _capacity():
        try:
            snapshot = research.investigate(_saved(audit_id), body)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    def apply(report):
        report["research"] = snapshot
        report.pop("interpretation", None)

    return _required(storage.update(audit_id, apply))


@router.post("/audits/{audit_id}/interpret")
def interpret(audit_id: str):
    from .semantic import interpret as review

    with _capacity():
        original = _saved(audit_id)
        try:
            result = review(original)
        except answers.SearchUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    def apply(report):
        if report.get("research", {}).get("id") != original.get("research", {}).get("id"):
            raise HTTPException(409, "The evidence changed during this review. Run the review again.")
        report["interpretation"] = result

    return _required(storage.update(audit_id, apply))


@router.put("/audits/{audit_id}/benchmark")
def plan(audit_id: str, body: benchmark.Plan):
    def store(report):
        _check_peers(report, [body.model_dump()])
        report["benchmark"] = body.model_dump()
        monitor.pause_if_changed(report)

    return _required(storage.update(audit_id, store))


class AlertRead(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=1000)
    read: bool


@router.put("/audits/{audit_id}/monitor/alerts")
def mark_alerts(audit_id: str, body: AlertRead):
    def save(report):
        current = trends.project(report, details=False)["trends"]
        known = {a["id"] for s in current["series"] for a in s["alerts"]}
        if set(body.ids) - known:
            raise HTTPException(409, "These alerts have changed. Refresh the project.")
        previous = set(report.get("monitor_read", [])) & known
        report["monitor_read"] = sorted(
            previous.union(body.ids) if body.read else previous.difference(body.ids)
        )

    return _required(storage.update(audit_id, save))


@router.get("/audits/{audit_id}/monitor/status")
def monitor_status(audit_id: str):
    row = storage.summary(audit_id)
    if not row:
        raise HTTPException(404, "This project is unavailable.")
    return row.get("monitor", {})


@router.post("/audits/{audit_id}/monitor/preview")
def preview_schedule(audit_id: str, body: monitor.Draft):
    original = storage.get(audit_id)
    if original is None:
        raise HTTPException(404, "This report is unavailable.")
    try:
        return monitor.preview(original, body, monitor.now())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.put("/audits/{audit_id}/monitor")
def activate_schedule(audit_id: str, body: monitor.Approval):
    try:
        return _required(storage.update(audit_id, lambda r: monitor.activate(r, body, monitor.now())))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/audits/{audit_id}/monitor/pause")
def pause_schedule(audit_id: str):
    return _required(storage.update(audit_id, lambda r: monitor.pause(r, monitor.now())))


@router.post("/audits/{audit_id}/import")
def attach_samples(audit_id: str, body: benchmark.Samples):
    original = _saved(audit_id)
    return _add(original, [answers.import_answer(item, original["url"]) for item in body.answers])


@router.post("/audits/{audit_id}/rounds", status_code=201)
def new_round(audit_id: str, body: geo.Round):
    try:
        return _required(storage.update(audit_id, lambda r: geo.begin(r, body)))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/audits/{audit_id}/rounds/{round_id}/groups/{key}/demand")
def demand_report(audit_id: str, round_id: str, key: str):
    snapshot = report(audit_id)
    for group in snapshot["metrics"]["groups"]:
        if group["round_id"] == round_id and group["key"] == key:
            return demand.compare(group, snapshot.get("demand", {}).get(group["demand_scope"]))
    raise HTTPException(404, "Choose an existing model and round with eligible replies.")


@router.put("/audits/{audit_id}/demand/{scope}")
def save_demand(audit_id: str, scope: str, body: demand.Save):
    def store(raw):
        groups = _present(raw)["metrics"]["groups"]
        eligible = next((g for g in groups if g["demand_scope"] == scope), None)
        if eligible is None:
            raise ValueError("Refresh the report and check the brand list and context.")
        demand.replace(raw, eligible, body)

    try:
        return _required(storage.update(audit_id, store))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.delete("/audits/{audit_id}/demand/{scope}/{record_id}")
def delete_demand(audit_id: str, scope: str, record_id: str):
    try:
        return _required(storage.update(audit_id, lambda r: demand.remove(r, scope, record_id)))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/audits/{audit_id}/revenue/preview")
def preview_orders(audit_id: str, body: revenue.File):
    raw = storage.get(audit_id)
    if not raw:
        raise HTTPException(404, "This project is unavailable.")
    try:
        return revenue.preview(raw, body)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/audits/{audit_id}/revenue", status_code=201)
def save_orders(audit_id: str, body: revenue.Save):
    try:
        return _required(storage.update(audit_id, lambda r: revenue.save(r, body)))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.delete("/audits/{audit_id}/revenue/{batch}")
def delete_orders(audit_id: str, batch: str):
    return _required(storage.update(audit_id, lambda r: revenue.remove(r, batch)))


@router.post("/audits/{audit_id}/outcomes/preview")
def preview_outcome(audit_id: str, body: outcomes.Entry):
    original = storage.get(audit_id)
    if original is None:
        raise HTTPException(404, "This report is unavailable.")
    try:
        return outcomes.preview(original, body)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/audits/{audit_id}/outcomes", status_code=201)
def save_outcome(audit_id: str, body: outcomes.Save):
    try:
        return _required(storage.update(audit_id, lambda r: outcomes.save(r, body)))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/audits/{audit_id}/outcomes/{observation_id}/topic")
def outcome_topic(audit_id: str, observation_id: str):
    snapshot = report(audit_id)
    row = next(
        (r for r in snapshot.get("outcomes", []) if r["id"] == observation_id and r["kind"] == "topic"), None
    )
    if row is None:
        raise HTTPException(404, "This query group is no longer available.")
    return optimization.topic_check(snapshot, row["topic"])


@router.delete("/audits/{audit_id}/outcomes/{observation_id}")
def delete_outcome(audit_id: str, observation_id: str):
    return _required(storage.update(audit_id, lambda r: outcomes.remove(r, observation_id)))


@router.post("/audits/{audit_id}/identity/preview")
def preview_identity(audit_id: str, body: identity.Profile):
    raw = storage.get(audit_id)
    if raw is None:
        raise HTTPException(404, "This report is unavailable.")
    try:
        return identity.preview(raw, body)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.put("/audits/{audit_id}/identity")
def save_identity(audit_id: str, body: identity.Apply):
    def save(r):
        identity.apply(r, body)
        monitor.pause_if_changed(r)

    try:
        return _required(storage.update(audit_id, save))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.put("/audits/{audit_id}/sources")
def label_source(audit_id: str, body: geo.Attribution):
    try:
        return _required(storage.update(audit_id, lambda r: geo.classify(r, body)))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def _answer(report, answer_id):
    found = next((a for a in report["answers"] if a["id"] == answer_id), None)
    if found is None:
        raise HTTPException(404, "The answer was deleted.")
    return found


@router.put("/audits/{audit_id}/answers/{answer_id}/organic")
def compare_organic(audit_id: str, answer_id: str, body: geo.Organic):
    def save(report):
        answer = _answer(report, answer_id)
        try:
            answer["organic"] = geo.organic_comparison(answer, body)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    return _required(storage.update(audit_id, save))


@router.delete("/audits/{audit_id}/answers/{answer_id}/organic")
def remove_organic(audit_id: str, answer_id: str):
    return _required(storage.update(audit_id, lambda r: _answer(r, answer_id).pop("organic", None)))


@router.get("/audits/{audit_id}/coverage")
def question_coverage(audit_id: str, group: str = "", round_id: str = geo.FIRST):
    snapshot = report(audit_id)
    selected = None
    if group:
        selected = next(
            (g for g in snapshot["metrics"]["groups"] if g["key"] == group and g["round_id"] == round_id),
            None,
        )
        if selected is None:
            raise HTTPException(404, "These answers changed. Refresh the report and choose a model.")
    return optimization.coverage(snapshot, selected)


@router.get("/audits/{audit_id}/answers/{answer_id}/opportunity")
def opportunity(audit_id: str, answer_id: str):
    item = report(audit_id)
    answer = _answer(item, answer_id)
    data = optimization.opportunity(item, answer)
    if answer.get("experiment"):
        data["trial_options"] = trials.options(item, answer)
    return data


@router.put("/audits/{audit_id}/answers/{answer_id}/experiment")
def save_experiment(audit_id: str, answer_id: str, body: optimization.Experiment):
    def apply(item):
        try:
            optimization.save(item, _answer(item, answer_id), body)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    return _required(storage.update(audit_id, apply))


@router.delete("/audits/{audit_id}/answers/{answer_id}/experiment")
def clear_experiment(audit_id: str, answer_id: str):
    return _required(storage.update(audit_id, lambda r: _answer(r, answer_id).pop("experiment", None)))


def _modify_trial(audit_id: str, answer_id: str, change):
    def modify(r):
        try:
            change(r, _answer(r, answer_id))
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    return _required(storage.update(audit_id, modify))


@router.post("/audits/{audit_id}/answers/{answer_id}/trials", status_code=201)
def begin_trial(audit_id: str, answer_id: str, body: trials.Setup):
    """Keep this test separate from the answer collection and from source research."""
    return _modify_trial(audit_id, answer_id, lambda r, a: trials.prepare(r, a, body))


@router.get("/audits/{audit_id}/answers/{answer_id}/trials/{test_id}/prompts")
def trial_prompts(audit_id: str, answer_id: str, test_id: str):
    answer = _answer(report(audit_id), answer_id)
    try:
        return trials.prompts(trials.find(answer, test_id))
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/audits/{audit_id}/answers/{answer_id}/trials/{test_id}/runs", status_code=201)
def record_trial(audit_id: str, answer_id: str, test_id: str, body: trials.Run):
    return _modify_trial(audit_id, answer_id, lambda r, a: trials.record(trials.find(a, test_id), body))


@router.delete("/audits/{audit_id}/answers/{answer_id}/trials/{test_id}/runs/{run_id}")
def discard_pair(audit_id: str, answer_id: str, test_id: str, run_id: str):
    def remove_pair(_, answer):
        runs = trials.find(answer, test_id)["runs"]
        runs[:] = [item for item in runs if item["id"] != run_id]

    return _modify_trial(audit_id, answer_id, remove_pair)


@router.delete("/audits/{audit_id}/answers/{answer_id}/trials/{test_id}")
def discard_trial(audit_id: str, answer_id: str, test_id: str):
    def discard(_, answer):
        answer["trials"] = [item for item in answer.get("trials", []) if item["id"] != test_id]

    return _modify_trial(audit_id, answer_id, discard)


_RANKING = "/audits/{audit_id}/answers/{answer_id}/trials/{test_id}/rankings"


@router.post(_RANKING, status_code=201)
def prepare_rankings(audit_id: str, answer_id: str, test_id: str, body: rankings.Setup):
    return _modify_trial(
        audit_id, answer_id, lambda r, a: rankings.prepare(r, a, trials.find(a, test_id), body)
    )


@router.get(_RANKING + "/{study_id}/prompts")
def ranking_prompts(audit_id: str, answer_id: str, test_id: str, study_id: str):
    try:
        trial = trials.find(_answer(report(audit_id), answer_id), test_id)
        return rankings.prompts(trial, rankings.find(trial, study_id))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post(_RANKING + "/{study_id}/orders", status_code=201)
def record_rankings(audit_id: str, answer_id: str, test_id: str, study_id: str, body: rankings.Record):
    def add(_, answer):
        trial = trials.find(answer, test_id)
        rankings.record(trial, rankings.find(trial, study_id), body)

    return _modify_trial(audit_id, answer_id, add)


@router.delete(_RANKING + "/{study_id}/last/{generation}")
def undo_rankings(audit_id: str, answer_id: str, test_id: str, study_id: str, generation: int):
    return _modify_trial(
        audit_id,
        answer_id,
        lambda _, a: rankings.undo(rankings.find(trials.find(a, test_id), study_id), generation),
    )


@router.delete(_RANKING + "/{study_id}")
def delete_rankings(audit_id: str, answer_id: str, test_id: str, study_id: str):
    def remove(_, answer):
        trial = trials.find(answer, test_id)
        study = rankings.find(trial, study_id)
        trial["rankings"].remove(study)

    return _modify_trial(audit_id, answer_id, remove)
