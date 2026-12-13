"""Measurements and evidence for generative engine optimization.

All observations are scoped to a specific set of names, a model and one collection
method. Keep raw answer ids so every figure is inspectable and can be recomputed
after review or deletion. These attributes never enter the page score.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from urllib.parse import urlsplit
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .network import domain, normalize_url

FIRST = "baseline"


class Round(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=70)
    note: str = Field("", max_length=600)
    previous: str = Field(pattern=r"^(?:baseline|[a-f0-9]{32})$")


def rounds(report: dict) -> list[dict]:
    """First round is implicit for reports created before rounds were supported."""
    base = {"id": FIRST, "name": "Baseline", "created_at": report["created_at"], "note": ""}
    recorded = {a.get("round_id") for a in report.get("answers", [])}
    automatic = [
        {
            "id": visit["id"],
            "name": visit["name"],
            "created_at": visit["started_at"],
            "note": f"Daily monitor · {visit['saved']} of {visit['expected']} replies saved · {visit['status']}",
            "scheduled": True,
            "local_date": visit.get("local_date"),
        }
        for visit in report.get("monitor_runs", [])
        if visit["id"] in recorded
    ]
    return [base, *sorted([*report.get("geo_rounds", []), *automatic], key=lambda r: r["created_at"])]


def active(report: dict) -> str:
    return report["geo_rounds"][-1]["id"] if report.get("geo_rounds") else FIRST


def begin(report: dict, body: Round) -> None:
    if active(report) != body.previous:
        raise ValueError("The active round has changed. Refresh before starting another.")
    if not any(a.get("round_id", FIRST) == body.previous for a in report["answers"]):
        raise ValueError("Add an answer to the active round before starting another.")
    if any(r["name"].casefold() == body.name.casefold() for r in rounds(report)):
        raise ValueError("Use a different round name.")
    report.setdefault("geo_rounds", []).append(
        dict(id=uuid4().hex, name=body.name, note=body.note, created_at=datetime.now(UTC).isoformat())
    )


def key(parts) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()[:24]


def verdict(row):
    return row.get("review", {}).get("verdict", "unreviewed")


def counts(rows: list[dict]) -> dict:
    """Never put a missing citation list or an unreviewed answer in the negative bucket."""
    links = [a["cited"] for a in rows if a["cited"] is not None]
    reviews = Counter(verdict(a) for a in rows)
    inline = [a["exposure"] for a in rows if a.get("exposure") and a["cited"]]

    def average(metric):
        return round(sum(e[metric] for e in inline) / len(inline), 1) if inline else None

    return {
        "samples": len(rows),
        "mentions": sum(a["mentioned"] for a in rows),
        "competing": sum(any(a["competitors"].values()) and not a["mentioned"] for a in rows),
        "unlinked": sum(a["mentioned"] and a["cited"] is False for a in rows),
        "cited": sum(links),
        "known": len(links),
        "graded": len(rows) - reviews["unreviewed"],
        "recommended": reviews["recommended"],
        "against": reviews["against"],
        "inline": len(inline),
        "word_share": average("word_share"),
        "weighted_share": average("weighted_share"),
    }


def document_key(url: str) -> tuple:
    """Compare normalized document URLs. Preserve the exact path and variant query."""
    parts = urlsplit(url)
    keep = []
    for token in parts.query.split("&"):
        name = token.partition("=")[0].casefold()
        if token and not name.startswith("utm_") and name not in {"gclid", "fbclid", "msclkid"}:
            keep.append(token)
    return parts.scheme, parts.netloc, parts.path, tuple(keep)


def destinations(rows: list[dict], url: str) -> list[dict]:
    """An observed target link settles a hit even if other citations are unresolved."""
    if not url:
        return rows
    target = document_key(url)
    annotated = []
    for a in rows:
        matching = [s["url"] for s in a["sources"] if document_key(s["url"]) == target]
        if matching:
            destination = "target"
        elif a["cited"] is None or a.get("citation_incomplete"):
            destination = "unknown"
        else:
            destination = "elsewhere" if a["cited"] else "absent"
        annotated.append({**a, "destination": destination, "page_links": matching})
    return annotated


def page_links(rows: list[dict]) -> dict | None:
    if not rows or "destination" not in rows[0]:
        return None
    groups = {k: [] for k in ("target", "elsewhere", "absent", "unknown")}
    other = defaultdict(list)
    for row in rows:
        kind = row["destination"]
        groups[kind].append(row["id"])
        if kind == "elsewhere":
            for s in row["sources"]:
                if s["group"] == "site":
                    other[s["url"]].append(row["id"])
    return {
        **groups,
        "known": len(rows) - len(groups["unknown"]),
        "other_pages": [
            {"url": u, "answers": ids} for u, ids in sorted(other.items(), key=lambda v: (-len(v[1]), v[0]))
        ],
    }


def source_mix(rows: list[dict], notes: dict) -> dict:
    """One hit per source type per reply. An unclassified URL never implies independent coverage."""
    by_role = defaultdict(list)
    urls, labeled = set(), set()
    pending = Counter()
    linked = 0
    for a in rows:
        linked += bool(a["sources"])
        seen = set()
        for s in a["sources"]:
            url = s["url"]
            if s["group"] == "site":
                role = "site"
            else:
                urls.add(url)
                role = notes.get(url, {}).get("role") or (
                    "community" if s["group"] == "community" else "unknown"
                )
                if url in notes and role != "unknown":
                    labeled.add(url)
                if role == "unknown":
                    pending[url] += 1
            if role not in seen:
                seen.add(role)
                by_role[role].append(a["id"])
    return {
        "samples": len(rows),
        "linked": linked,
        "outside": len(urls),
        "labeled": len(labeled),
        "roles": [
            {"role": role, "answers": by_role[role]}
            for role in sorted(by_role, key=lambda r: (-len(by_role[r]), r))
        ],
        "next_url": pending.most_common(1)[0][0] if pending else None,
    }


def breakdown(rows: list[dict], notes: dict | None = None) -> dict:
    questions, sources = defaultdict(list), defaultdict(list)
    for a in rows:
        questions[(a["prompt"], a["intent"], a.get("segment", ""))].append(a)
        for host in sorted({s["domain"] for s in a["sources"]}):
            sources[host].append(a)
    detail = []
    for identity, samples in questions.items():
        names = {n.casefold(): n for n in samples[0]["competitors"]}
        rivals = Counter(n.casefold() for a in samples for n, hit in a["competitors"].items() if hit)
        prompt, intent, segment = identity
        detail.append(
            {
                "id": key(identity),
                "prompt": prompt,
                "intent": intent,
                "segment": segment,
                "answers": [a["id"] for a in samples],
                "rivals": [{"name": names[n], "hits": hits} for n, hits in rivals.most_common()],
                **counts(samples),
            }
        )
    # Rank observed gaps, never predicted gains. Break ties in collection order.
    detail.sort(key=lambda q: (-q["against"], -q["competing"], -q["unlinked"], q["mentions"] / q["samples"]))
    hosts = [
        {
            "domain": host,
            "answers": [r["id"] for r in examples],
            "misses": sum(not a["mentioned"] for a in examples),
            "questions": len({a["prompt"] for a in examples}),
        }
        for host, examples in sources.items()
    ]
    hosts.sort(key=lambda s: (-len(s["answers"]), -s["misses"], s["domain"]))
    missed = [a for a in rows if not a["mentioned"] and any(a["competitors"].values())]
    return {
        "totals": counts(rows),
        "destinations": page_links(rows),
        "questions": detail,
        "hosts": hosts,
        "source_mix": {"all": source_mix(rows, notes or {}), "competing": source_mix(missed, notes or {})},
    }


class Attribution(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    url: str
    role: Literal["unknown", "editorial", "competitor", "retailer", "sponsored", "community", "partner"]
    note: str = Field("", max_length=500)


def classify(report: dict, body: Attribution) -> None:
    if domain(body.url) in report.get("identity", {}).get("domains", []):
        raise ValueError("This site is listed as an additional official domain.")
    if not any(
        s["url"] == body.url and s["group"] != "site" for a in report["answers"] for s in a["sources"]
    ):
        raise ValueError("Choose an outside URL cited in this report.")
    notes = report.setdefault("source_notes", {})
    if body.role == "unknown" and not body.note:
        notes.pop(body.url, None)
    else:
        notes[body.url] = {"role": body.role, "note": body.note}


class Organic(BaseModel):
    """An optional ordered, manually recorded search result for one exact answer."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    recorded: date
    market: str = Field(min_length=1, max_length=90)
    urls: list[str] = Field(min_length=1, max_length=10)

    @field_validator("recorded")
    @classmethod
    def past_date(cls, value):
        if value > (datetime.now(UTC) + timedelta(hours=14)).date():
            raise ValueError("Enter the date you collected these results.")
        return value

    @field_validator("urls")
    @classmethod
    def links(cls, urls):
        ordered = [normalize_url(url) for url in urls]
        if len(set(ordered)) != len(ordered):
            raise ValueError("Each organic result should appear once in rank order.")
        return ordered


def organic_comparison(answer: dict, results: Organic) -> dict:
    """The ordered baseline is user supplied. Never query a search engine implicitly."""
    if not answer["sources"]:
        raise ValueError("Include the assistant’s cited URLs before comparing organic results.")
    urls = {s["url"] for s in answer["sources"]}
    sites = {s["domain"] for s in answer["sources"]}
    organic_urls = set(results.urls)
    organic_sites = {domain(url) for url in results.urls}
    return {
        **results.model_dump(mode="json"),
        "url_ranks": [i for i, url in enumerate(results.urls, 1) if url in urls],
        "domain_ranks": [i for i, url in enumerate(results.urls, 1) if domain(url) in sites],
        "urls_union": len(urls | organic_urls),
        "domains_union": len(sites | organic_sites),
        "domains_shared": len(sites & organic_sites),
        "cited_only": sorted(urls - organic_urls),
    }
