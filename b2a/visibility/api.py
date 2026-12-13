from __future__ import annotations

import os
from contextlib import contextmanager
from threading import BoundedSemaphore

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import answers, benchmark, catalog, research, robots, storage
from .audit import Brief, audit
from .example import example
from .feed import FeedRow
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
    return {
        **report,
        "feed_warnings": catalog.discrepancies(report, report["feed"]) if report.get("feed") else [],
        "metrics": benchmark.metrics(report["answers"]),
        "suggested_questions": benchmark.suggestions(report),
    }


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
        "providers": [
            name
            for name, key in (("openai", "OPENAI_API_KEY"), ("perplexity", "PERPLEXITY_API_KEY"))
            if os.getenv(key, "").strip()
        ],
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
            return _present(storage.save(audit(brief)))
        except InvalidURL as exc:
            raise HTTPException(422, str(exc)) from exc
        except ReadError as exc:
            raise HTTPException(502, str(exc)) from exc


@router.get("/audits/{audit_id}")
def report(audit_id: str):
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


def _add(audit_id, answer):
    return _required(storage.update(audit_id, lambda r: r["answers"].insert(0, answer)))


@router.post("/audits/{audit_id}/answers")
def attach(audit_id: str, body: answers.ImportAnswer):
    return _add(audit_id, answers.import_answer(body, _saved(audit_id)["url"]))


@router.post("/audits/{audit_id}/search")
def search(audit_id: str, body: answers.SearchQuestion):
    with _capacity():
        try:
            if body.provider == "perplexity":
                from .perplexity import live_answer
            else:
                live_answer = answers.live_answer
            return _add(audit_id, live_answer(body, _saved(audit_id)["url"]))
        except answers.SearchUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc


@router.delete("/audits/{audit_id}/answers/{answer_id}")
def delete_answer(audit_id: str, answer_id: str):
    def discard(r):
        r["answers"] = [a for a in r["answers"] if a["id"] != answer_id]

    return _required(storage.update(audit_id, discard))


@router.put("/audits/{audit_id}/answers/{answer_id}/review")
def review_answer(audit_id: str, answer_id: str, body: answers.AnswerReview):
    def review(report):
        answer = next((a for a in report["answers"] if a["id"] == answer_id), None)
        if not answer:
            raise HTTPException(404, "The answer was deleted.")
        answer["review"] = body.model_dump()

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
    return _required(storage.update(audit_id, lambda r: r.update(benchmark=body.model_dump())))


@router.post("/audits/{audit_id}/import")
def attach_samples(audit_id: str, body: benchmark.Samples):
    source = _saved(audit_id)["url"]
    observations = [answers.import_answer(item, source) for item in body.answers]
    return _required(storage.update(audit_id, lambda r: r.update(answers=observations[::-1] + r["answers"])))
