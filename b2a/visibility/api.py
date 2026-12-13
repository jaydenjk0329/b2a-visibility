from __future__ import annotations

import os
from contextlib import contextmanager
from threading import BoundedSemaphore

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import answers, storage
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


def _required(report):
    if report is None:
        raise HTTPException(404, "This report is unavailable. It may have been deleted.")
    return report


def _saved(audit_id):
    return _required(storage.get(audit_id))


@router.get("/settings")
def settings():
    return {
        "sources": SOURCES,
        "web_search": bool(os.getenv("OPENAI_API_KEY")),
        "shoppers": bool(os.getenv("ANTHROPIC_API_KEY")),
    }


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
            return storage.save(audit(brief))
        except InvalidURL as exc:
            raise HTTPException(422, str(exc)) from exc
        except ReadError as exc:
            raise HTTPException(502, str(exc)) from exc


@router.get("/audits/{audit_id}")
def report(audit_id: str):
    if audit_id in {"example", "example-revised"}:
        return example(audit_id == "example-revised")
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
def search(audit_id: str, body: answers.Question):
    with _capacity():
        try:
            return _add(audit_id, answers.live_answer(body, _saved(audit_id)["url"]))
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
