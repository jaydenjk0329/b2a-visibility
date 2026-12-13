"""Turn one observed reply into a copy experiment with inspectable, local evidence."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from . import buyer, geo
from .extract import clean

# Exclude question scaffolding from excerpt selection. No text is sent to a model.
_FILLER = frozenset(
    "what which when where should would could explain suggest recommended recommendations choose consider "
    "find compare leading options buyer sources cite these their about your this with that each other "
    "have does show include give reliable clear request best more good before each them there "
    "hands evidence compare across cheapest cheaper alternative please check shortlist most using links "
    "from make between want look need offer list like different including available option why terms eligibility "
    "rank shopping put".split()
)
_CONDITION = re.compile(
    r"\b(?:no|not|never|cannot|only|unless|except|without|requires?|excludes?|ineligible|unavailable|"
    r"members?|subject to|upgrades?|conditions?|restrictions?|full[- ]price|final sale)\b|n['’]t\b",
    re.I,
)
_NUMBER = re.compile(
    r"(?<!\w)(?:[$£€]\s*)?\d+(?:[,.]\d+)*(?:%|(?:[\s-]?(?:inch(?:es)?|cm|mm|kg|lb|gb|mg|ml|oz|days?|months?|years?|minutes?|hours?|liters?|l))\b)?",
    re.I,
)


class Experiment(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    method: Literal["evidence", "source", "quote", "comparison", "clarity", "limitations"]
    proposal: str = Field(min_length=10, max_length=3000)
    proof: list[str] = Field(default_factory=list, max_length=8)
    note: str = Field("", max_length=500)


def _terms(text):
    return {w for w in re.findall(r"\w{3,}", text.casefold()) if w not in _FILLER}


def _evidence(report: dict, answer: dict) -> list[dict]:
    """Only show verbatim page extracts. A brand hit in an assistant reply is not proof."""
    wanted = _terms(answer["prompt"])
    limits = [m[0] for m in buyer.LIMIT.finditer(answer["prompt"])]
    budget = buyer.BUDGET.search(answer["prompt"])
    # Generic descriptive copy can have more words in common with the
    # question than a terse size table or an offer with two prices.
    priority = {}
    urls = {x["url"] for x in answer["sources"]}
    passages = []
    for page in (
        {
            "url": report["url"],
            "title": report["title"],
            "role": "page",
            "passages": report.get("passages", []),
        },
        *report.get("research", {}).get("pages", []),
    ):
        role = page["role"]
        relevant = role in {"page", "site"} or page["url"] in urls
        if not relevant or page.get("error"):
            continue
        for line in page.get("passages", []):
            match = len(wanted & _terms(line))
            if role == "page":
                if any(buyer.limit_evidence(n, line)[2] for n in limits):
                    priority[line] = 2
                elif budget and buyer.PRICE.search(line):
                    priority[line] = 2 if buyer.STOCK.search(line) or buyer.PURCHASE.search(line) else 1
                if line in priority:
                    match += 1
            if not match and role != "page":
                continue
            passages.append(
                {
                    "id": geo.key((page["url"], role, line)),
                    "url": page["url"],
                    "role": role,
                    "title": page["title"],
                    "quote": line,
                    "matches": match,
                }
            )
    result = []
    for kind, limit in (("page", 6), ("site", 4), ("source", 4), ("competitor", 3)):
        rows = [p for p in passages if p["role"] == kind]
        result += sorted(rows, key=lambda p: (-priority.get(p["quote"], 0), -p["matches"]))[:limit]
    return result


def _needs(report: dict, prompt: str):
    original = report["brief"]["prompt"] == prompt and bool(report.get("needs"))
    offer = {**report["data"], "ambiguous": report.get("facts", {}).get("ambiguous", False)}
    if original:
        needs = report["needs"]
    elif report.get("passages") and not report.get("warning"):
        needs = buyer.buyer_needs(prompt, "\n".join(report["passages"]), offer)
    else:
        needs = []
    rows = []
    for row in needs:
        label = row["label"].casefold()
        if label in _FILLER:
            continue
        # For an ordinary plural, check the corresponding singular in context.
        # Never turn a simple substring or negated occurrence into a match.
        if (
            row["state"] == "missing"
            and re.fullmatch("[a-z]{3,}s", label)
            and not label.endswith(("ss", "is", "us", "ics", "ies"))
        ):
            singular = buyer.buyer_needs(label[:-1], "\n".join(report.get("passages", [])), report["data"])
            if singular and singular[0]["state"] != "missing":
                row = {**singular[0], "label": row["label"]}
        rows.append(row)
    return original, rows


def page_fix(report: dict, prompt: str) -> dict | None:
    """Offer a specific test from the audited copy, never from a model's claims."""
    if report.get("warning") or not report.get("passages"):
        return None
    _, needs = _needs(report, prompt)
    if not needs:
        return None

    def specific(need):
        return bool(_NUMBER.search(need["label"])) or " " in need["label"]

    def order(need):
        priority = {"conflict": 0, "review": 1, "missing": 2, "found": 3}
        return (
            need["state"] != "conflict",
            not specific(need),
            priority.get(need["state"], 4),
            not need.get("quote"),
        )

    focus = min(needs, key=order)
    topic = "“" + focus["label"] + "”"
    quote = focus.get("quote")
    if focus["state"] == "conflict":
        action = f"Check the conflict with {topic}. State the actual limit next to the offer and flag any exceptions."
    elif buyer.BUDGET.fullmatch(focus["label"]) and (
        offer := next(
            (line for line in report["passages"] if buyer.PRICE.search(line) and buyer.STOCK.search(line)),
            None,
        )
    ):
        action = f"Check the active price and stock for this variant against {topic}. Mark discounts and unavailable options separately."
        quote = offer
    elif buyer.LIMIT.fullmatch(focus["label"]):
        action = f"Verify {topic} for this variant. {focus['reason']}"
    elif not specific(focus):
        return None
    elif focus["state"] == "review":
        action = f"Verify the terms for {topic}. Put the eligibility conditions beside the claim."
    elif focus["state"] == "missing":
        action = f"Check whether {topic} applies to this product. If verified, add the exact detail and its limits beside the offer."
    else:
        action = f"Test placing the evidence for {topic} next to the price and variant it covers. Verify the terms before publishing."
    # A formatted price comparison is an assessment. Only quote original copy.
    return {
        "action": action,
        "quote": quote if quote and any(quote in line for line in report["passages"]) else "",
    }


def opportunity(report: dict, answer: dict) -> dict:
    original, needs = _needs(report, answer["prompt"])
    if any(n["state"] == "conflict" for n in needs):
        method = "limitations"
        guidance = "Address the limits first. Say which option qualifies, which does not and where the buyer can verify it."
    elif geo.verdict(answer) == "against":
        method = "limitations"
        guidance = "Verify the objection in the reply. Describe the actual limit or correct an outdated claim with a dated source."
    elif not answer["mentioned"] and any(answer["competitors"].values()):
        method = "comparison"
        guidance = "Compare the buying criteria used in this reply. Explain one specific trade-off, backed by a test or current terms."
    elif any(n["state"] == "review" for n in needs):
        method = "limitations"
        guidance = "Check the eligibility details in the excerpt before revising this answer. Keep any limits beside the offer."
    elif answer["mentioned"] and answer["cited"] is False:
        method = "source"
        guidance = "Make the decision detail easy to cite. Put a direct answer, its limits and a link to the original evidence together."
    elif any(n["state"] == "missing" for n in needs):
        method = "evidence"
        guidance = "Confirm the missing details. Add an observed result with units, conditions and who measured it, only where evidence exists."
    else:
        method = "clarity"
        guidance = "Test a concise answer to this specific buyer question. Keep the original facts, limitations and sources intact."
    return {
        "method": method,
        "guidance": guidance,
        "scope": "page" if original else "excerpts" if needs else "none",
        "needs": needs,
        "evidence": _evidence(report, answer),
    }


def _measurements(text):
    return {re.sub(r"[\s-]", "", n.casefold()): n for n in _NUMBER.findall(text)}


def save(report: dict, answer: dict, draft: Experiment) -> None:
    pool = {p["id"]: p for p in _evidence(report, answer)}
    if any(k not in pool for k in draft.proof):
        raise ValueError("A selected excerpt changed. Reopen the evidence and check your sources.")
    selected = [pool[k] for k in dict.fromkeys(draft.proof)]
    owned = [p["quote"] for p in selected if p["role"] in {"page", "site"}]
    warnings = []
    if not owned:
        warnings.append(
            "No excerpt from your own page or site was selected. Verify the facts before publishing."
        )
    # This catches some inconsistencies. Literal matches cannot verify support, units in
    # every language, attribution, or whether a number applies to the right variant.
    known = _measurements("\n".join(owned))
    extra = [n for k, n in _measurements(draft.proposal).items() if k not in known]
    if extra:
        warnings.append(
            "Check figures missing from your selected first-party excerpts — " + ", ".join(extra[:8])
        )
    if any(_CONDITION.search(s) for s in owned) and not _CONDITION.search(draft.proposal):
        warnings.append(
            "Your sources include restrictions or exclusions. Make sure the draft preserves them."
        )
    for quoted in re.findall(r'["“]([^"”\n]{5,})["”]', draft.proposal):
        if not any(clean(quoted) in clean(p["quote"]) for p in selected):
            warnings.append("At least one quotation was not found verbatim in the selected excerpts.")
            break
    if any(p["role"] == "competitor" for p in selected):
        warnings.append("A competitor’s page can document their offer. Verify your own claims separately.")
    answer["experiment"] = {
        "method": draft.method,
        "proposal": draft.proposal,
        "note": draft.note,
        "evidence": selected,
        "warnings": warnings,
        "saved_at": datetime.now(UTC).isoformat(),
    }


# These topics relate a question to existing page findings. They are possible
# areas to verify, not a reconstruction of an engine's hidden queries.
_TOPICS = [
    (
        r"\b(compare|comparison|alternative|alternatives|versus|trade[- ]?offs?|drawbacks?|cheaper)\b",
        "Comparison",
    ),
    (r"\b(price|costs?|under|budget|cheaper|pricing)\b", "Cost"),
    (r"\b(tests?|tested|data|sources|cases?|evidence|results|reviews?|benchmarks?)\b", "Evidence"),
    (r"\b(delivery|shipping|ship|ships|pickup)\b", "Delivery"),
    (r"\b(returns?|refunds?|warranty|repairs?)\b", "After purchase"),
    (r"\b(renewal|billing|cancel|subscription|upgrades?)\b", "Billing"),
    (r"\b(compatible|compatibility|integrates?|works with)\b", "Compatibility"),
    (r"\b(availability|deposits?|cancellations?|booking)\b", "Terms"),
    (r"\b(location|local|area|nearby|coverage)\b", "Coverage"),
]


def _question_check(report: dict, prompt: str) -> dict:
    original, needs = _needs(report, prompt)
    questions = {q["topic"]: q["evidence"] for q in report["questions"]}
    topics = [topic for pattern, topic in _TOPICS if topic in questions and re.search(pattern, prompt, re.I)]
    # Topic cues are labeled separately. A cue about testing cannot verify a
    # requested third-party test, just as a return condition cannot verify cost.
    related = [{"topic": t, "evidence": questions[t]} for t in topics]
    nearby = _evidence(report, {"prompt": prompt, "sources": []})
    excerpts = []
    for role in ("page", "site"):
        excerpts.extend([e for e in nearby if e["role"] == role and e["matches"] > 0][:2])
    blockers = [n["label"] for n in needs if n["state"] == "conflict"]
    conditional = [
        n["label"]
        for n in needs
        if n["state"] == "review"
        and n["label"].casefold()
        not in {"bag", "bags", "item", "items", "product", "products", "model", "models"}
    ]
    missing = [n["label"] for n in needs if n["state"] == "missing"]
    gaps = [t for t in topics if not questions[t]]
    qualifiers = []
    if excerpts:
        for e in excerpts:
            if e["role"] == "site" and _CONDITION.search(e["quote"]):
                terms = _terms(e["quote"]) & _terms(prompt)
                if any(
                    term in terms
                    for term in (
                        "return",
                        "returns",
                        "warranty",
                        "shipping",
                        "refund",
                        "cancellation",
                        "delivery",
                    )
                ):
                    qualifiers.append(e["title"])
    if report.get("warning") or not report.get("passages"):
        state, action = (
            "unknown",
            "The saved page has no usable English excerpts. Review the page manually or run a new audit.",
        )
    elif blockers:
        state, action = "conflict", "Resolve or explain the offer conflict for " + ", ".join(blockers) + "."
    elif qualifiers:
        state, action = (
            "terms",
            "Check eligibility on " + qualifiers[0] + ". Include applicable limits next to the offer.",
        )
    elif conditional:
        state, action = (
            "terms",
            "Check the conditions for " + ", ".join(conditional[:3]) + ". Keep limits beside the answer.",
        )
    elif gaps:
        state, action = (
            "gap",
            "Check the question about "
            + ", ".join(g.lower() for g in gaps)
            + ". Add a specific answer and a source if the detail is confirmed.",
        )
    elif missing:
        state, action = (
            "wording",
            "Check wording and synonyms for "
            + ", ".join(missing[:3])
            + ". Only add details that are true of this offer.",
        )
    elif excerpts or any(questions[t] for t in topics):
        state, action = (
            "evidence",
            "Read the excerpts in context. Confirm they answer the question for this exact version.",
        )
    else:
        state, action = "unknown", "Check manually. There isn’t a reliable match in the saved passages."
    return {
        "state": state,
        "action": action,
        "needs": needs,
        "topics": related,
        "excerpts": excerpts,
        "original": original,
    }


def topic_check(report: dict, topic: str) -> dict:
    """A suggested buyer question. Neither the query group nor this wording is an assistant trace."""
    prompt = f"What should I compare when choosing {topic.rstrip(' ?')}?"
    return {
        "prompt": prompt,
        "segment": "Search Console topic",
        "intent": "specific",
        **_question_check(report, prompt),
    }


def coverage(report: dict, group: dict | None) -> dict:
    """Plan plus up to 20 most frequent distinct observed searches in this exact group."""
    plan = report.get("benchmark", {}).get("questions", report["suggested_questions"])
    planned = [{**q, **_question_check(report, q["prompt"])} for q in plan if q["intent"] != "other"]
    searches = {}
    if group:
        ids = {aid for q in group["questions"] for aid in q["answers"]}
        for answer in report["answers"]:
            if answer["id"] not in ids:
                continue
            for query in dict.fromkeys(answer.get("queries", [])):
                searches.setdefault(query, []).append(answer["id"])
    observed = [
        {"prompt": query, "answers": ids, **_question_check(report, query)}
        for query, ids in sorted(searches.items(), key=lambda x: -len(x[1]))[:20]
    ]
    return {"planned": planned, "observed": observed, "omitted": len(searches) - len(observed)}
