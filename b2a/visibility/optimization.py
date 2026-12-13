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
    "from make between want look need offer need list like different including available".split()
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
        result += sorted(rows, key=lambda p: -p["matches"])[:limit]
    return result


def opportunity(report: dict, answer: dict) -> dict:
    prompt = answer["prompt"]
    original = report["brief"]["prompt"] == prompt and bool(report.get("needs"))
    if original:
        needs = report["needs"]
    elif report.get("passages") and not report.get("warning"):
        needs = buyer.buyer_needs(prompt, "\n".join(report["passages"]), report["data"])
    else:
        needs = []
    needs = [need for need in needs if need["label"].casefold() not in _FILLER]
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
