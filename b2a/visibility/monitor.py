"""Explicit, finite schedules for the private workspace.

The UTC timestamps reviewed by the user are the only slots we may claim. Claim a
slot and reserve each request in SQLite *before* dispatch. No retries after an
uncertain charge, no backfill past local midnight, no network inside a transaction.
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from datetime import UTC, datetime, time, timedelta
from threading import Event, Thread
from typing import Annotated, Literal
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import answers, geo, identity, providers, storage

logger = logging.getLogger(__name__)
PER_RUN = 24
POLL_SECONDS = 15
STALE = timedelta(minutes=10)
REVIEW_WINDOW = timedelta(minutes=15)
DISABLED = "Daily monitoring is disabled on this server."
CHANGED = "Questions, brand settings or models changed. Review a new schedule."
MISSING = "A selected provider is no longer connected. Check the server keys."
BUDGET = "The workspace hit its daily monitoring limit. Review the next run before continuing."


def now() -> datetime:
    return datetime.now(UTC)


def daily_limit() -> int:
    if os.getenv("SHORTLIST_MONITOR_DISABLED", "").strip().lower() in {"1", "true", "yes", "on"}:
        return 0
    try:
        return max(0, int(os.environ.get("SHORTLIST_MONITOR_DAILY_LIMIT", "96")))
    except ValueError:
        return 0


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    providers: list[answers.Provider] = Field(min_length=1, max_length=4)
    questions: list[Annotated[int, Field(ge=0, lt=12, strict=True)]] = Field(min_length=1, max_length=12)
    time: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    zone: str = Field(min_length=1, max_length=90)
    days: int = Field(ge=1, le=30, strict=True)
    first: Literal["next", "now"] = "next"

    @model_validator(mode="after")
    def valid(self):
        if len(set(self.questions)) != len(self.questions) or len(set(self.providers)) != len(self.providers):
            raise ValueError("Choose each provider and question only once.")
        if len(self.providers) * len(self.questions) > PER_RUN:
            raise ValueError(f"Choose at most {PER_RUN} requests per day for this project.")
        try:
            ZoneInfo(self.zone)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("Use a time zone such as America/Chicago or UTC.") from exc
        return self


class Approval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    draft: Draft
    preview: str = Field(pattern=r"^[a-f0-9]{24}$")
    reviewed_at: datetime
    max_requests: int = Field(strict=True, ge=1, le=PER_RUN * 30)


def _slots(draft: Draft, start: datetime) -> list[str]:
    """First occurrence at fall-back. Shift forward by the clock gap in spring."""
    zone = ZoneInfo(draft.zone)
    local = start.astimezone(zone)
    at = time.fromisoformat(draft.time)
    first = local.date()
    if draft.first == "next" and datetime.combine(first, at, zone).astimezone(UTC) <= start:
        first += timedelta(days=1)
    result = []
    for i in range(draft.days):
        t = datetime.combine(first + timedelta(days=i), at, zone).astimezone(UTC)
        if i == 0 and draft.first == "now":
            t = start
        result.append(t.isoformat())
    return result


def _models(selected: list[str]) -> dict:
    known = providers.models()
    return {p: known[p] for p in selected}


def _fingerprint(report: dict, selected: list[str]) -> str:
    return geo.key([report.get("benchmark"), report.get("identity"), report["url"], _models(selected)])


def running(report: dict) -> bool:
    return bool(report.get("monitor_runs") and report["monitor_runs"][-1]["status"] == "running")


def preview(report: dict, draft: Draft, stamp: datetime) -> dict:
    if running(report) or report.get("monitor", {}).get("state") == "active":
        raise ValueError("Pause the current schedule and let any request finish before starting another.")
    if not report.get("benchmark"):
        raise ValueError("Save a buyer question set first.")
    limit = daily_limit()
    if not limit:
        raise ValueError(DISABLED)
    if set(draft.providers) - set(providers.connected()):
        raise ValueError(MISSING)
    flags = identity.question_flags(report)
    if any(i >= len(flags) or flags[i] for i in draft.questions):
        raise ValueError(
            "Select only saved, unbranded discovery questions. Refresh the project and try again."
        )
    prompts = [report["benchmark"]["questions"][i]["prompt"] for i in draft.questions]
    each = len(draft.providers) * len(prompts)
    if each > limit:
        raise ValueError("This selection exceeds the workspace’s daily limit. Choose fewer requests.")
    slots = _slots(draft, stamp)
    current = report.get("monitor", {}).get("id")
    fingerprint = _fingerprint(report, draft.providers)
    return {
        "reviewed_at": stamp.isoformat(),
        "first_at": slots[0],
        "last_at": slots[-1],
        "daily": each,
        "max_requests": each * draft.days,
        "workspace_limit": limit,
        "prompts": prompts,
        "models": _models(draft.providers),
        "preview": geo.key([report["id"], current, fingerprint, draft.model_dump(), slots, limit]),
    }


def activate(report: dict, approval: Approval, stamp: datetime):
    checked = approval.reviewed_at
    if checked.tzinfo is None or not timedelta() <= stamp - checked <= REVIEW_WINDOW:
        raise ValueError("Preview this schedule again. The confirmation has expired.")
    draft = approval.draft
    checked = checked.astimezone(UTC)
    summary = preview(report, draft, checked)
    if approval.preview != summary["preview"] or approval.max_requests != summary["max_requests"]:
        raise ValueError("The approved request limit or configuration changed. Preview again.")
    if stamp.astimezone(ZoneInfo(draft.zone)).date() != checked.astimezone(ZoneInfo(draft.zone)).date():
        raise ValueError("The local date changed. Check your schedule again.")
    report["monitor"] = {
        "id": uuid4().hex,
        "state": "active",
        "reason": "",
        "draft": draft.model_dump(),
        "approved_at": stamp.isoformat(),
        "updated_at": stamp.isoformat(),
        "upcoming": _slots(draft, checked),
        "models": summary["models"],
        "daily": summary["daily"],
        "max_requests": summary["max_requests"],
        "attempted": 0,
        "skipped": 0,
        "fingerprint": _fingerprint(report, draft.providers),
    }


def pause(report: dict, stamp: datetime, reason: str = "Paused by you. No further requests are scheduled."):
    schedule = report.get("monitor")
    if schedule and schedule["state"] == "active":
        schedule.update(state="paused", reason=reason, updated_at=stamp.isoformat())


def pause_if_changed(report: dict):
    m = report.get("monitor")
    if m and m["fingerprint"] != _fingerprint(report, m["draft"]["providers"]):
        pause(report, now(), CHANGED)


def _block(report: dict) -> str:
    m = report["monitor"]
    names = m["draft"]["providers"]
    if not daily_limit():
        return DISABLED
    if _fingerprint(report, names) != m["fingerprint"]:
        return CHANGED
    if set(names) - set(providers.connected()):
        return MISSING
    return ""


class _Skip(Exception):
    """Abort an unneeded update without writing the report or reserving a request."""


def _claim(report: dict, stamp: datetime) -> None:
    m = report.get("monitor")
    if not m:
        raise _Skip
    if running(report):
        run = report["monitor_runs"][-1]
        if stamp - datetime.fromisoformat(run["updated_at"]) < STALE:
            raise _Skip
        run.update(status="interrupted", updated_at=stamp.isoformat())
        m["updated_at"] = stamp.isoformat()
        pause(
            report,
            stamp,
            "A run was interrupted. A pending call may have been billed. No requests were retried.",
        )
        return
    if m["state"] != "active":
        raise _Skip
    blocked = _block(report)
    if blocked:
        pause(report, stamp, blocked)
        return
    zone = ZoneInfo(m["draft"]["zone"])
    today = stamp.astimezone(zone).date()
    skipped = 0
    while m["upcoming"] and datetime.fromisoformat(m["upcoming"][0]).astimezone(zone).date() < today:
        m["upcoming"].pop(0)
        skipped += 1
    if skipped:
        m["skipped"] += skipped
        m["updated_at"] = stamp.isoformat()
    if not m["upcoming"]:
        m.update(state="finished", reason="The approved dates have passed.", updated_at=stamp.isoformat())
        return
    if stamp < datetime.fromisoformat(m["upcoming"][0]):
        if skipped:
            return
        raise _Skip
    slot = m["upcoming"].pop(0)
    m["updated_at"] = stamp.isoformat()
    runs = report.setdefault("monitor_runs", [])
    runs.append(
        {
            "id": uuid4().hex,
            "schedule": m["id"],
            "scheduled_at": slot,
            "local_date": today.isoformat(),
            "started_at": stamp.isoformat(),
            "updated_at": stamp.isoformat(),
            "name": f"Monitor {len(runs) + 1} · {today.isoformat()}",
            "expected": m["daily"],
            "attempted": 0,
            "saved": 0,
            "failures": {},
            "status": "running",
        }
    )


def _current(report: dict, run_id: str) -> tuple[dict, dict]:
    if not running(report) or report["monitor_runs"][-1]["id"] != run_id:
        raise _Skip
    return report["monitor"], report["monitor_runs"][-1]


def _reserve(report: dict, run_id: str, stamp: datetime):
    m, run = _current(report, run_id)
    if m["state"] != "active":
        raise _Skip
    if reason := _block(report):
        raise _Stop(reason)
    zone = ZoneInfo(m["draft"]["zone"])
    if stamp.astimezone(zone).date() != datetime.fromisoformat(run["scheduled_at"]).astimezone(zone).date():
        raise _Stop("The local day ended before all requests were sent. Review the run before continuing.")
    if m["attempted"] >= m["max_requests"] or run["attempted"] >= run["expected"]:
        raise _Stop("The approved request limit was reached.")
    m["attempted"] += 1
    run["attempted"] += 1
    run["updated_at"] = m["updated_at"] = stamp.isoformat()


class _Stop(Exception):
    pass


def _record(report: dict, run_id: str, stamp: datetime, name: str, reply: dict | None, error: str):
    m, run = _current(report, run_id)
    run["updated_at"] = m["updated_at"] = stamp.isoformat()
    if reply is None:
        run["failures"][name] = error
        return
    try:
        identity.validate_names(report.get("identity"), [reply])
    except ValueError:
        run["failures"][name] = "The brand rules changed during collection. Check the new names."
        return
    report["answers"].insert(0, {**reply, "round_id": run_id, "monitor_run": run_id})
    run["saved"] += 1


def _finish(report: dict, run_id: str, stamp: datetime, reason: str):
    m, run = _current(report, run_id)
    run["updated_at"] = m["updated_at"] = stamp.isoformat()
    if run["saved"] == run["expected"]:
        run["status"] = "complete"
    elif run["failures"]:
        run["status"] = "partial" if run["saved"] else "failed"
        reason = reason or "A provider failed. Check the run details before approving another schedule."
    else:
        run["status"] = "stopped"
    if reason:
        pause(report, stamp, reason)
    elif m["state"] == "active" and not m["upcoming"]:
        m.update(state="finished", reason="All approved runs have finished.")


def run_due(audit_id: str, *, clock=now, stopped=None):
    """Run at most one local date. Multiple worker processes may contend for a slot."""
    try:
        snapshot = storage.update(audit_id, lambda r: _claim(r, clock()))
    except _Skip:
        return
    if not snapshot or not running(snapshot):
        return
    run_id = snapshot["monitor_runs"][-1]["id"]
    config = snapshot["monitor"]["draft"]
    plan = snapshot["benchmark"]
    reason = ""
    try:
        for name in config["providers"]:
            for index in config["questions"]:
                if stopped and stopped():
                    raise _Stop("The server stopped during a run. Check the saved replies before continuing.")
                q = answers.SearchQuestion(
                    **plan["questions"][index],
                    provider=name,
                    brand=plan["brand"],
                    competitors=plan["competitors"],
                )
                stamp = clock()
                updated = storage.update(
                    audit_id,
                    lambda r: _reserve(r, run_id, stamp),
                    monitor_call=(stamp.astimezone(UTC).date().isoformat(), daily_limit()),
                )
                if updated is None:
                    return
                result = None
                error = ""
                try:
                    result = providers.collect(q, snapshot["url"])
                except answers.SearchUnavailable as exc:
                    error = str(exc)
                except Exception:
                    # Never send provider details, raw prompts or credentials to logs or history.
                    error = "The provider response could not be read. No retry was sent."
                saved = storage.update(audit_id, lambda r: _record(r, run_id, clock(), name, result, error))
                if saved is None:
                    return
                if name in saved["monitor_runs"][-1]["failures"]:
                    break  # Skip further requests to this provider, keep the others independent.
    except storage.DailyLimit:
        reason = BUDGET
    except _Stop as exc:
        reason = str(exc)
    except _Skip:
        pass
    except Exception:
        reason = "Collection stopped unexpectedly. Review the run before approving more requests."
        logger.warning("A monitored run stopped. Provider details were withheld.")
    try:
        storage.update(audit_id, lambda r: _finish(r, run_id, clock(), reason))
    except _Skip:
        pass


def tick(stop: Event):
    if not storage.DATABASE.is_file():
        return
    for row in reversed(storage.history()):
        if stop.is_set():
            return
        m = row.get("monitor")
        if m and (m["state"] == "active" or m["running"]):
            try:
                run_due(row["id"], clock=now, stopped=stop.is_set)
            except Exception:
                logger.warning("Could not process a monitored project. No request was retried.")


def _worker(stop: Event):
    while not stop.wait(POLL_SECONDS):
        try:
            tick(stop)
        except Exception:
            logger.warning("The monitor could not read local history. Check database availability.")


@asynccontextmanager
async def lifespan(app):
    """One private worker per API process. No external scheduler or browser tab required."""
    stop = Event()
    worker = Thread(target=_worker, args=(stop,), name="shortlist-monitor", daemon=True)
    worker.start()
    try:
        yield
    finally:
        stop.set()
        worker.join(timeout=0.25)
