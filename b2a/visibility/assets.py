"""Passive evidence from script and stylesheet responses already replayed in an audit."""

from __future__ import annotations

import hashlib
import re
from urllib.parse import urlsplit

# A review threshold for this workspace. It is not a crawler rule.
WEEK = 7 * 86400
_VERSION = re.compile(r"(?:^|[.-])([A-Za-z0-9_]{8,64})(?=\.|$)")
_AGE = re.compile(r'max-age\s*=\s*(?:"(\d{1,12})"|(\d{1,12}))')


def _cache(header: str) -> tuple[str, bool]:
    # Inspect the client policy. Shared-cache overrides do not describe a
    # browser's copy. Do not interpret directives embedded in quoted values.
    fields = [f.strip().lower() for f in re.split(r',(?=(?:[^"]*"[^"]*")*[^"]*$)', header[:2048])]
    names = {f.split("=", 1)[0].strip() for f in fields}
    if "no-store" in names:
        return "no-store", False
    if "no-cache" in names:
        return "no-cache", False
    ages = [f for f in fields if f.split("=", 1)[0].strip() == "max-age"]
    immutable = "immutable" in names
    if ages:
        match = _AGE.fullmatch(ages[0])
        if len(ages) != 1 or not match:
            return "ambiguous max-age", True
        seconds = int(match[1] or match[2])
        return f"max-age={seconds}" + (", immutable" if immutable else ""), seconds >= WEEK or (
            immutable and seconds > 0
        )
    return ("immutable, max-age unknown", True) if immutable else ("max-age unknown", False)


def observe(url: str, kind: str, body: bytes, cache_control: str) -> dict:
    """Store a short name and two equality keys, never a query, header dump or asset body."""
    address = urlsplit(url)
    name = address.path.rsplit("/", 1)[-1]
    tokens = _VERSION.findall(name)
    fingerprint = any(
        re.fullmatch("[a-fA-F0-9]{8,64}", token)
        or (
            any(c.isdigit() for c in token)
            and any(c.isupper() for c in token)
            and any(c.islower() for c in token)
        )
        for token in tokens
    )
    policy, long = _cache(cache_control)
    return {
        "name": re.sub(r"[^A-Za-z0-9._-]", "_", name)[:100] or "Unnamed file",
        "kind": kind,
        "address": hashlib.sha256(url.encode()).hexdigest(),
        "content": hashlib.sha256(body).hexdigest(),
        "policy": policy,
        "long": long,
        "fingerprint": fingerprint,
        "query": bool(address.query),
    }


def evidence(samples: list[dict], previous: dict | None = None) -> dict:
    """Prioritize same-address changes over filename heuristics."""
    old = {r["address"]: r for r in (previous or {}).get("assets", [])}
    rows = []
    for sample in samples:
        before = old.get(sample["address"])
        changed = bool(before and before["content"] != sample["content"])
        review = sample["long"] and not sample["fingerprint"]
        parts = [
            sample["name"],
            sample["policy"],
            "possible filename fingerprint" if sample["fingerprint"] else "no clear filename fingerprint",
        ]
        if sample["query"]:
            parts.append("query omitted")
        if changed:
            parts.append("different bytes at the same URL")
            parts.append("previously " + before["policy"])
        rows.append((changed, review, " · ".join(parts)))
    rows.sort(key=lambda r: (r[0], r[1]), reverse=True)
    summary = (
        f"Sampled {len(rows)} same-origin script or stylesheet responses. "
        f"{sum(r[1] for r in rows)} have long or unclear cache settings without an obvious filename fingerprint."
    )
    if old:
        summary += (
            f" Compared with {previous['created_at'][:10]} UTC, {sum(r[0] for r in rows)} changed at a matching URL"
            f" across {sum(s['address'] in old for s in samples)} matches."
        )
    return {
        "id": "assets",
        "title": "Script and stylesheet versions",
        "action": (
            "Check whether a release changes the filename when the file changes. Review max-age of at least "
            "seven days, immutable or conflicting settings. Filenames and headers are clues. A new response "
            "can also depend on the request, and this sample cannot show which version a crawler used."
        ),
        "excerpts": [summary, *[row[2] for row in rows]],
        "links": [],
        "state": "review" if any(changed or review for changed, review, _ in rows) else "located",
    }


def compare(report: dict, previous: dict | None):
    """Tie the observation to the last saved public visit, independent of a selected draft."""
    if not previous or not previous.get("assets") or previous.get("url") != report["url"]:
        return
    for i, row in enumerate(report["publisher"]):
        if row["id"] == "assets":
            report["publisher"][i] = evidence(report["assets"], previous)
            break
