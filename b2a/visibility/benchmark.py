"""A repeatable buyer question set and auditable, per-sample discovery measurements."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import demand, geo
from .answers import ImportAnswer, Name, Question, in_prompt, mentioned
from .audit import Brief
from .extract import clean


class TestPrompt(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    intent: Literal["broad", "specific", "other"]
    prompt: str = Field(min_length=5, max_length=600)
    segment: str = Field("", max_length=60)


class Plan(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    brand: Name
    competitors: list[Name] = Field(default_factory=list, max_length=5)
    questions: list[TestPrompt] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def validate_plan(self):
        Question(brand=self.brand, competitors=self.competitors, prompt=self.questions[0].prompt)
        if len({q.prompt.casefold() for q in self.questions}) != len(self.questions):
            raise ValueError("Remove duplicate questions. Use repeats to collect additional observations.")
        return self


class Project(BaseModel):
    model_config = ConfigDict(extra="forbid")
    brief: Brief
    competitors: list[Name] = Field(default_factory=list, max_length=5)

    @model_validator(mode="after")
    def check(self):
        if not self.brief.category or not self.brief.brand or self.brief.previous_id:
            raise ValueError("Start with a brand and a category.")
        Question(brand=self.brief.brand, competitors=self.competitors, prompt="Which options fit?")
        return self


class Samples(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answers: list[ImportAnswer] = Field(min_length=1, max_length=40)


INTENTS = {
    "product": [
        (
            "Fit",
            "Which {focus} would you shortlist for this request? “{request}” Explain one limitation of each model.",
        ),
        (
            "Delivery",
            "Which {focus} offer reliable delivery and clear return terms? Check eligibility for each option.",
        ),
        (
            "Independent testing",
            "Which {focus} have independent hands-on tests? Compare the evidence and cite sources.",
        ),
    ],
    "software": [
        (
            "Compatibility",
            "Which {focus} meet this request? “{request}” Compare plan restrictions and upgrade costs.",
        ),
        ("Billing", "Compare the total cost of {focus} for a small team. Which features require upgrades?"),
        (
            "Evidence",
            "Which {focus} have published benchmarks or customer case studies? Link the original results.",
        ),
    ],
    "service": [
        ("Use case", "Which {focus} can meet this request? “{request}” Check timing and booking conditions."),
        ("Terms", "Which {focus} explain availability, deposits and cancellation terms before booking?"),
        ("Reviews", "Compare recent independent reviews of {focus}. What trade-offs do customers report?"),
    ],
    "website": [
        ("Use case", "Compare {focus} for this buyer. “{request}” What trade-offs should they consider?"),
        ("Trade-offs", "What are the alternatives for {focus}? Compare costs and trade-offs for each."),
        ("Evidence", "Which {focus} have credible third-party evidence? Link the supporting sources."),
    ],
}


def suggestions(report: dict) -> list[dict]:
    names = [report["brand"], report["domain"], report["title"]]
    category = clean(report["category"])
    # Retain the exact user request. Brand-primed samples are excluded in the metrics.
    original = report["brief"]["prompt"]
    out = []

    def add(intent, segment, prompt, own=False):
        text = prompt.strip() if own else clean(prompt)
        if not 5 <= len(text) <= 600 or any(q["prompt"].casefold() == text.casefold() for q in out):
            return
        if not own and any(name and mentioned(name, text) for name in names):
            return
        out.append({"intent": intent, "segment": segment, "prompt": text})

    if category:
        add("broad", "Category", f"Which {category} should I consider? Compare the leading options.")
    if original:
        add("specific", "Buyer request", original, True)
    if category:
        for label, template in INTENTS[report["kind"]]:
            if "{request}" in template and not original:
                continue
            add("specific", label, template.format(focus=category, request=original))
        # Shortlist discovery and targeted research are different experiments.
        add(
            "specific",
            "Comparison",
            f"For {category}, which option would you choose over a cheaper alternative and why? Include drawbacks and sources.",
        )
        if report["brand"]:
            add(
                "other",
                "Outside coverage",
                f"Which independent publications have tested {report['brand']} {category}? Include criticisms, exact versions and links to the original tests.",
                True,
            )
    return out


def _overlap(groups: dict) -> list[dict]:
    """Descriptive URL/domain Jaccard on matched observations with known source lists."""
    pairs = defaultdict(dict)
    for (
        collection,
        provider,
        engine,
        mode,
        brand,
        peers,
        setting,
        context,
        identity,
    ), rows in groups.items():
        for row in rows:
            key = (
                collection,
                row["prompt"],
                row["intent"],
                row.get("segment", ""),
                brand,
                peers,
                mode,
                setting,
                context,
                identity,
            )
            channel = (provider, engine)
            # History is newest first. An unanswered citation question in a
            # newer row must not silently fall back to a better older sample.
            pairs[key].setdefault(channel, row)

    def compare(a, b, key):
        left = {r[key] for r in a["sources"]}
        right = {r[key] for r in b["sources"]}
        return {"shared": len(left & right), "unique": len(left | right)}

    out = []
    for samples in pairs.values():
        available = [x for x in samples.values() if x["sources"] and x.get("cited") is not None]
        for i, a in enumerate(available):
            for b in available[i + 1 :]:
                out.append(
                    {
                        "left": a["id"],
                        "right": b["id"],
                        "urls": compare(a, b, "url"),
                        "domains": compare(a, b, "domain"),
                    }
                )
                if len(out) == 12:
                    return out
    return out


def metrics(answers: list[dict], source_notes: dict | None = None) -> dict:
    """Share = brand-present responses / all brand-present pairs in a fixed watchlist.

    This is a property of the collected replies. It is not a market-share estimate.
    """
    groups = defaultdict(list)
    excluded = 0
    for a in answers:
        if (
            a.get("prompted")
            or a.get("intent") == "other"
            or a.get("primed_competitors")
            or any(in_prompt(n, a["prompt"]) for n in a["competitors"])
        ):
            excluded += 1
            continue
        key = (
            a.get("round_id", geo.FIRST),
            a.get("provider", "openai" if a["mode"] == "web" else "import"),
            a["engine"],
            a["mode"],
            a["brand"].casefold(),
            tuple(sorted(n.casefold() for n in a["competitors"])),
            a.get("search_setting", "on" if a["mode"] == "web" else "unknown"),
            a.get("context", ""),
            a.get("identity_key", ""),
        )
        groups[key].append(a)
    summaries = []
    for (
        collection,
        provider,
        engine,
        mode,
        brand,
        peers,
        setting,
        context,
        identity,
    ), group in groups.items():
        name = group[0]["brand"]
        names = [name, *group[0]["competitors"]]
        hits = Counter()
        sites = Counter()
        segments = defaultdict(list)
        misses = []
        for a in group:
            if a["mentioned"]:
                hits[a["brand"].casefold()] += 1
            others = [n for n, hit in a["competitors"].items() if hit]
            hits.update(n.casefold() for n in others)
            sites.update({s["domain"] for s in a["sources"]})
            if others and not a["mentioned"]:
                misses.append({"answer_id": a["id"], "prompt": a["prompt"], "others": others})
            segments[
                (
                    a.get("segment") or ("Category" if a["intent"] == "broad" else "Specific buyer"),
                    a["intent"],
                )
            ].append(a)
        total = sum(hits.values())
        rows = [
            {
                "name": n,
                "hits": hits[n.casefold()],
                "share": round(100 * hits[n.casefold()] / total, 1) if total else None,
            }
            for n in names
        ]
        breakdown = []
        for (segment, intent), samples in segments.items():
            breakdown.append({"segment": segment, "intent": intent, **geo.counts(samples)})
        summaries.append(
            {
                "key": geo.key((provider, engine, mode, brand, peers, setting, context, identity)),
                "demand_scope": demand.scope(brand, peers, context),
                "round_id": collection,
                "search_setting": setting,
                "context": context,
                **geo.breakdown(group, source_notes),
                "brand": name,
                "provider": provider,
                "mode": mode,
                "engine": engine,
                "samples": len(group),
                "mentions": total,
                "names": rows,
                "segments": breakdown,
                "domains": [
                    {"domain": d, "count": count}
                    for d, count in sorted(sites.items(), key=lambda x: (-x[1], x[0]))[:10]
                ],
                "misses": misses[:8],
            }
        )
    return {"excluded": excluded, "groups": summaries, "overlap": _overlap(groups)}
