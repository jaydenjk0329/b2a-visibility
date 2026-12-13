"""Compare like-for-like rounds, giving each buyer question one vote.

Derive everything from eligible answer IDs on read. Deleting or reclassifying a
reply therefore changes the trend and its alerts without an old cached verdict.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from statistics import fmean

from . import benchmark, geo, identity, optimization

# A direct buyer objection outranks a technical citation change. The order is
# for review, never a prediction of sales or the benefit of a particular edit.
PRIORITY = (
    "Recommendation down",
    "New objection",
    "Shortlist position down",
    "Page citation down",
    "Site citation down",
    "Brand mentions down",
    "Competitor gaining",
    "Advised against",
    "Competitor only",
    "Mention without a site link",
)
NEXT = (
    "Read both replies. Check which buying criterion changed, then put the verified answer and its limits next to the offer.",
    "Verify the objection. Explain the limitation or correct the outdated fact with dated evidence.",
    "Read the explicit ranking in both replies. Compare the criteria behind the options ahead of you and document the relevant trade-off.",
    "Compare the destination URLs. Check the product variant and make the relevant detail easy to find on the intended page.",
    "Inspect the replacement sources. Link the buyer’s question to an original test, specification or policy on your site.",
    "Check whether the page addresses this buyer’s constraint in plain language. Test one supported revision.",
    "Check the evidence behind the competitor mention. Compare the same criterion in a verifiable way.",
    "Verify whether the product actually fits. State exclusions and alternatives honestly.",
    "Compare the cited offers on this buyer’s criteria. Document a real difference using current facts.",
    "Put the supporting fact, conditions and primary source together so a reader can verify the claim.",
)


def _rate(samples: list[dict], predicate) -> float | None:
    values = [predicate(a) for a in samples]
    return None if not values or None in values else 100 * sum(values) / len(values)


def _rates(rows: list[dict], names: list[str]) -> dict:
    def link(a):
        return a["destination"] == "target" if a.get("destination") not in (None, "unknown") else None

    def recommend(a):
        return None if geo.verdict(a) == "unreviewed" else geo.verdict(a) == "recommended"

    return {
        "mentions": _rate(rows, lambda a: a["mentioned"]),
        "site": _rate(
            rows, lambda a: None if a.get("citation_incomplete") and not a["cited"] else a["cited"]
        ),
        "page": _rate(rows, link),
        "recommended": _rate(rows, recommend),
        "position": _average(a.get("review", {}).get("position") for a in rows),
        "against": _rate(rows, lambda a: geo.verdict(a) == "against"),
        "competing": _rate(rows, lambda a: not a["mentioned"] and any(a["competitors"].values())),
        "peers": {
            name: _rate(
                rows,
                lambda a: any(hit and n.casefold() == name.casefold() for n, hit in a["competitors"].items()),
            )
            for name in names
        },
    }


def _average(rates) -> float | None:
    known = list(rates)
    # Keep precision through subtraction. Rounding 5/6 and 4/6 separately
    # would make a one-answer loss look like 16.6 percentage points.
    return None if None in known else fmean(known)


def _point(group: dict, rounds: dict, answers: dict, peers: list[str]):
    topics = {}
    links = {}
    all_ids = []
    complete = True
    for q in group["questions"]:
        rows = [answers[i] for i in q["answers"]]
        topics[q["id"]] = {**_rates(rows, peers), "question": q}
        all_ids.extend(q["answers"])
        for a in rows:
            if a.get("citation_incomplete") or (not a["sources"] and a["cited"] is None):
                complete = False
            for ref in a["sources"]:
                key = geo.document_key(ref["url"])
                hit = links.setdefault(key, {"ref": ref, "ids": [], "topics": set()})
                if not hit["ids"] or hit["ids"][-1] != a["id"]:
                    hit["ids"].append(a["id"])
                hit["topics"].add(q["id"])
    rates = {
        kind: _average(row[kind] for row in topics.values())
        for kind in ("mentions", "site", "page", "recommended", "competing")
    }
    rates["peers"] = {peer: _average(r["peers"][peer] for r in topics.values()) for peer in peers}
    label = rounds[group["round_id"]]
    return (
        {
            "round": group["round_id"],
            "name": label["name"],
            "at": label["created_at"],
            "local_date": label.get("local_date"),
            "rates": rates,
            "ids": all_ids,
            "complete": complete,
            "graded": group["totals"]["graded"],
        },
        topics,
        links,
    )


def _drop(a, b):
    return a is not None and b is not None and a < b


def _issue(key, point, item, old, answers, read):
    q = item["question"]
    rows = [answers[i] for i in q["answers"]]
    labels = []
    changes = []

    def add(n, metric, before, after):
        labels.append(n)
        changes.append({"name": metric, "before": round(before, 1), "after": round(after, 1)})

    if old:
        if _drop(item["recommended"], old["recommended"]):
            add(0, "Recommended", old["recommended"], item["recommended"])
        if item["against"] > 0 and old["against"] == 0 and old["recommended"] is not None:
            add(1, "Advised against", old["against"], item["against"])
        # A larger numerical position means the product slipped down a ranked list.
        if _drop(old["position"], item["position"]):
            add(2, "Position", old["position"], item["position"])
            changes[-1]["unit"] = "position"
        if _drop(item["page"], old["page"]):
            add(3, "Audited page", old["page"], item["page"])
        if _drop(item["site"], old["site"]):
            add(4, "Site citations", old["site"], item["site"])
        if _drop(item["mentions"], old["mentions"]):
            add(5, "Mentions", old["mentions"], item["mentions"])
        for peer, pct in item["peers"].items():
            if pct > old["peers"][peer]:
                add(6, peer, old["peers"][peer], pct)
    if not labels:
        if item["against"]:
            labels.append(7)
        elif item["competing"]:
            labels.append(8)
        elif q["unlinked"]:
            labels.append(9)
        else:
            return None
    rank = min(labels)
    current = sorted(
        rows,
        key=lambda a: (
            geo.verdict(a) != "against",
            geo.verdict(a) == "recommended",
            a.get("destination") == "target",
            a["mentioned"],
            a["id"],
        ),
    )
    previous = sorted(
        (answers[i] for i in old["question"]["answers"]) if old else [],
        key=lambda a: (geo.verdict(a) != "recommended", a.get("destination") != "target", not a["mentioned"]),
    )
    ids, prior = [r["id"] for r in current], [r["id"] for r in previous]
    token = geo.key([key, point["round"], q["id"], sorted(ids), sorted(prior), rank, changes])
    return {
        "id": token,
        "round": point["round"],
        "priority": rank,
        "title": PRIORITY[rank],
        "action": NEXT[rank],
        "changes": changes,
        "prompt": q["prompt"],
        "segment": q["segment"],
        "ids": ids,
        "prior": prior,
        "alert": bool(changes),
        "read": token in read,
        "rivals": [r["name"] for r in q["rivals"]],
        "planned": any(a.get("experiment") for a in rows),
    }


def _timeline(points, history):
    keys = {k for refs in history for k in refs}
    rows = []
    for key in keys:
        hits = [links.get(key) for links in history]
        last = next(row for row in reversed(hits) if row)
        ref = last["ref"]
        series = [len(h["topics"]) if h else 0 if p["complete"] else None for p, h in zip(points, hits)]
        end = series[-1]
        if len(series) == 1:
            state = "first"
        elif None in series[-2:]:
            state = "unknown"
        elif not end and series[-2]:
            state = "lost"
        elif end and not series[-2]:
            state = "new"
        elif end:
            state = "kept"
        else:
            state = "earlier"
        rows.append(
            {
                "url": ref["url"],
                "domain": ref["domain"],
                "official": ref["group"] == "site",
                "state": state,
                "counts": series,
                "ids": [h["ids"] if h else [] for h in hits],
            }
        )
    order = ("lost", "new", "kept", "first", "unknown", "earlier")
    return sorted(
        rows, key=lambda r: (order.index(r["state"]), not r["official"], -(r["counts"][-1] or 0), r["url"])
    )


def _positions(topics):
    return [
        {
            "id": key,
            "prompt": item["question"]["prompt"],
            "segment": item["question"]["segment"],
            "positions": [day[key]["position"] for day in topics],
            "ids": [day[key]["question"]["answers"] for day in topics],
        }
        for key, item in topics[-1].items()
    ]


def project(report: dict, *, details: bool = True) -> dict:
    """One definition of eligible replies for the report and the project list."""
    projected = geo.destinations(
        identity.project(report["answers"], report.get("identity")), report.get("url", "")
    )
    result = {
        **report,
        "answers": projected,
        "metrics": benchmark.metrics(projected, report.get("source_notes")),
        "rounds": geo.rounds(report),
    }
    result["trends"] = build(result, details=details)
    return result


def build(report: dict, *, details: bool = True) -> dict:
    rounds = {r["id"]: r for r in report["rounds"]}
    order = {rid: i for i, rid in enumerate(rounds)}
    runs = {r["id"]: r for r in report.get("monitor_runs", [])}
    answers = {a["id"]: a for a in report["answers"]}
    read = set(report.get("monitor_read", []))
    retained = Counter(a.get("round_id") for a in report["answers"])
    # A user may remove a collected reply after a successful run. The remainder
    # must not masquerade as an approved, complete sample.
    excluded_runs = {r for r, v in runs.items() if v["status"] != "complete" or retained[r] != v["expected"]}
    fixes = {}
    bins = defaultdict(list)
    for g in report["metrics"]["groups"]:
        rid = g["round_id"]
        if rid not in rounds or rid in excluded_runs:
            continue
        ids = sorted(q["id"] for q in g["questions"])
        # Never splice a manual round into a daily series, even if the label matches.
        group_key = geo.key([g["key"], rid in runs, ids])
        bins[group_key].append(g)
    series = []
    for key, groups in bins.items():
        groups.sort(key=lambda g: order[g["round_id"]])
        latest = groups[-1]
        peers = [r["name"] for r in latest["names"][1:]]
        samples = [_point(g, rounds, answers, peers) for g in groups[-30:]]
        points, topics, history = zip(*samples)
        actions = []
        alerts = []
        for i in reversed(range(len(points))):
            for qid, row in topics[i].items():
                before = topics[i - 1].get(qid) if i else None
                issue = _issue(key, points[i], row, before, answers, read)
                if issue and issue["alert"]:
                    alerts.append(issue)
                if details and issue and i == len(points) - 1:
                    prompt = issue["prompt"]
                    if prompt not in fixes:
                        fixes[prompt] = optimization.page_fix(report, prompt)
                    actions.append({**issue, "page_fix": fixes[prompt]})
        actions.sort(key=lambda r: (r["priority"], -len(r["ids"]), r["prompt"]))
        series.append(
            {
                "id": key,
                "brand": latest["brand"],
                "engine": latest["engine"],
                "context": latest["context"],
                "provider": latest["provider"],
                "search": latest["search_setting"],
                "scheduled": latest["round_id"] in runs,
                "questions": len(latest["questions"]),
                "peers": peers,
                "points": list(points),
                "actions": actions,
                "citations": _timeline(points, history) if details else [],
                "positions": _positions(topics) if details else [],
                "alerts": alerts,
                "unread": sum(1 for a in alerts if not a["read"]),
            }
        )
    series.sort(key=lambda s: (-order[s["points"][-1]["round"]], -len(s["points"]), s["engine"]))
    return {"series": series, "unread": sum(s["unread"] for s in series), "excluded_runs": len(excluded_runs)}
