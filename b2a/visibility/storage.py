"""Single-workspace history. Store extracted evidence, never fetched HTML or keys."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from . import assets, trends
from .audit import Brief

DATABASE = Path(__file__).resolve().parents[2] / "runs" / "visibility.sqlite3"


@contextmanager
def _database():
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DATABASE, timeout=10)
    try:
        conn.execute("""CREATE TABLE IF NOT EXISTS audits (
            id TEXT PRIMARY KEY, target TEXT NOT NULL, created_at TEXT NOT NULL,
            summary TEXT NOT NULL, report TEXT NOT NULL)""")
        conn.execute("CREATE INDEX IF NOT EXISTS by_target ON audits(target, created_at DESC)")
        with conn:
            yield conn
    finally:
        conn.close()


def subject(brief: Brief):
    return brief.url or "draft:" + brief.name.casefold()


def _row(report):
    monitor = report.get("monitor")
    runs = report.get("monitor_runs", [])
    last = runs[-1] if runs else None
    schedule = {}
    if monitor:
        schedule = {
            "monitor": {
                "state": monitor["state"],
                "next": monitor["upcoming"][0]
                if monitor["state"] == "active" and monitor["upcoming"]
                else None,
                "running": bool(last and last["status"] == "running"),
                "changed": monitor["updated_at"],
                "reason": monitor.get("reason", ""),
            }
        }
        # Publish a badge only between runs. The worker saves a snapshot after
        # each request but incomplete samples cannot create new alerts.
        if last and last["status"] != "running":
            schedule["monitor"]["unread"] = trends.project(report, details=False)["trends"]["unread"]
    return {k: report[k] for k in ("id", "created_at", "title", "domain", "url", "kind", "summary")} | {
        **schedule,
        "prompt": report["brief"]["prompt"],
        "answers": len(report["answers"]),
        "brand": report.get("benchmark", {}).get("brand") or report.get("brand", ""),
        "tracked": len(report.get("benchmark", {}).get("questions", [])),
        "rounds": len(report.get("geo_rounds", []))
        + 1
        + len({a["monitor_run"] for a in report["answers"] if a.get("monitor_run")}),
        "completed": len(report["completed"]),
    }


def save(report: dict):
    brief = Brief(**report["brief"])
    key = subject(brief)
    with _database() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if not brief.previous_id or brief.url:
            previous = conn.execute(
                "SELECT id FROM audits WHERE target=? ORDER BY created_at DESC LIMIT 1", (key,)
            ).fetchone()
            if previous and not brief.previous_id:
                report["brief"]["previous_id"] = previous[0]
            elif previous and brief.url and previous[0] != brief.previous_id:
                # Preserve the previous live baseline when publishing a draft
                # or continuing work from an older revision of the same page.
                report["previous_live_id"] = previous[0]
            if previous and brief.url and report.get("assets"):
                assets.compare(report, _get(conn, previous[0]))
        conn.execute(
            "INSERT INTO audits VALUES (?,?,?,?,?)",
            (report["id"], key, report["created_at"], json.dumps(_row(report)), json.dumps(report)),
        )
    return report


def history():
    with _database() as conn:
        return [json.loads(r[0]) for r in conn.execute("SELECT summary FROM audits ORDER BY created_at DESC")]


def summary(audit_id):
    with _database() as conn:
        row = conn.execute("SELECT summary FROM audits WHERE id=?", (audit_id,)).fetchone()
        return json.loads(row[0]) if row else None


def _get(conn, audit_id):
    row = conn.execute("SELECT report FROM audits WHERE id=?", (audit_id,)).fetchone()
    return json.loads(row[0]) if row else None


def get(audit_id):
    with _database() as conn:
        return _get(conn, audit_id)


class DailyLimit(Exception):
    pass


def _reserve_call(conn, day: str, limit: int):
    # Reserved attempts survive audit deletion and process restarts. Store no
    # identifying information, only a daily counter for this private workspace.
    conn.execute("CREATE TABLE IF NOT EXISTS monitor_usage (day TEXT PRIMARY KEY, attempts INTEGER NOT NULL)")
    conn.execute("INSERT OR IGNORE INTO monitor_usage VALUES (?,0)", (day,))
    if not conn.execute(
        "UPDATE monitor_usage SET attempts=attempts+1 WHERE day=? AND attempts<?", (day, limit)
    ).rowcount:
        raise DailyLimit


def update(audit_id, fn, *, monitor_call: tuple[str, int] | None = None):
    # Serialize short read-modify-write operations. No network calls in a transaction.
    with _database() as conn:
        conn.execute("BEGIN IMMEDIATE")
        report = _get(conn, audit_id)
        if report is None:
            return None
        fn(report)
        if monitor_call:
            _reserve_call(conn, *monitor_call)
        conn.execute(
            "UPDATE audits SET report=?, summary=? WHERE id=?",
            (json.dumps(report), json.dumps(_row(report)), audit_id),
        )
        return report


def delete(audit_id):
    with _database() as conn:
        return conn.execute("DELETE FROM audits WHERE id=?", (audit_id,)).rowcount > 0
