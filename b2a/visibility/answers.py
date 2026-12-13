"""Observe a specific answer. A brand mention, an official link and a recommendation differ."""

from __future__ import annotations

import math
import os
import re
from bisect import bisect_right
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from .network import InvalidURL, domain, normalize_url

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
URL = re.compile(r"https?://[^\s<>\"()\[\]]+", re.I)
COMMUNITY = {
    "reddit.com",
    "youtube.com",
    "youtu.be",
    "quora.com",
    "instagram.com",
    "x.com",
    "facebook.com",
    "tiktok.com",
}


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    prompt: str = Field(min_length=5, max_length=600)
    brand: Name
    competitors: list[Name] = Field(default_factory=list, max_length=5)
    intent: Literal["broad", "specific", "other"] = "specific"

    segment: str = Field("", max_length=60)

    @model_validator(mode="after")
    def distinct_names(self):
        names = [x.casefold() for x in (self.brand, *self.competitors)]
        if len(names) != len(set(names)):
            raise ValueError("Use each name once, including the tracked brand.")
        return self


Provider = Literal["openai", "perplexity", "claude", "gemini"]


class SearchQuestion(Question):
    provider: Provider = "openai"


class ImportAnswer(Question):
    engine: str = Field(min_length=1, max_length=70)
    search_setting: Literal["on", "off", "unknown"] = "unknown"
    context: str = Field("", max_length=90)
    queries: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]] = (
        Field(default_factory=list, max_length=20)
    )
    text: str = Field(min_length=1, max_length=18_000)
    sources: list[str] = Field(default_factory=list, max_length=40)

    @field_validator("sources")
    @classmethod
    def links(cls, links):
        return [normalize_url(link) for link in links]


class AnswerReview(BaseModel):
    """A person's interpretation, kept separate from exact-name detection."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    verdict: Literal["unreviewed", "recommended", "considered", "against", "absent", "unclear"]
    note: str = Field("", max_length=500)
    position: int | None = Field(None, ge=1, le=100, strict=True)

    @model_validator(mode="after")
    def explicit_shortlist(self):
        if self.position is not None and self.verdict != "recommended":
            raise ValueError("Only record an explicit position for a recommended option.")
        return self


def mentioned(name, text):
    return bool(re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", URL.sub(" ", text), re.I))


def in_prompt(name: str, text: str) -> bool:
    # A URL or a brand in the question can prime discovery even when the same
    # URL in the bibliography would not count as a prose mention.
    return bool(name and re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text, re.I))


def site_in_prompt(site: str, prompt: str) -> bool:
    return bool(site and re.search(r"(?<![\w-])" + re.escape(site) + r"(?![\w-]|\.\w)", prompt, re.I))


def name_prose(text: str) -> str:
    return re.sub(r"\b(?:[a-z0-9-]+\.)+[a-z]{2,}\b", " ", text, flags=re.I)


_BIBLIOGRAPHY = re.compile(
    r"^[ \t]*(?:#{1,6}[ \t]*)?[*_]{0,2}(?:sources(?: cited)?|references|bibliography|works cited)"
    r"[*_]{0,2}[:：]?[*_]{0,2}[ \t]*\r?$",
    re.I | re.M,
)
_WORD = re.compile(r"\w+(?:[’'’-]\w+)*")


def _prose_and_exposure(pieces: list, refs: list) -> tuple[str, dict | None]:
    """Estimate official-site coverage from inline anchors, backed by inspectable sentences.

    Adapted from the word and position measures in GEO Section 2.2.1. A separately
    pasted URL list says nothing about which sentence a source supports.
    """
    text = "".join(p["text"] for p in pieces)
    if refs and (heading := _BIBLIOGRAPHY.search(text)):
        text = text[: heading.start()]
    starts, counts = [], []
    offset = 0
    # Keep offsets in the original prose, including Markdown labels. Decimal
    # points within a price and dots inside a domain do not end a sentence.
    for segment in re.split(r"((?<=[.!?])\s+|[\r\n]+)", text):
        if match := _WORD.search(segment):
            starts.append(offset + match.start())
            counts.append(len(_WORD.findall(segment)))
        offset += len(segment)
    citations: dict[int, set[int]] = {}
    offset = 0
    for piece in pieces:
        offset += len(piece["text"])
        ref = piece["ref"]
        if not ref or offset > len(text):
            continue
        index = bisect_right(starts, offset - 1) - 1
        if index >= 0 and not re.search(r"[\r\n][ \t]*$", text[max(0, offset - 60) : offset]):
            citations.setdefault(index, set()).add(ref)
    attributed = 0.0
    weighted = 0.0
    positions = []
    for i, ids in citations.items():
        owned = sum(refs[n - 1]["group"] == "site" for n in ids)
        if owned:
            positions.append(i + 1)
            share = counts[i] * owned / len(ids)
            attributed += share
            weighted += share * math.exp(-i / len(counts))
    if not positions:
        return text, None
    total = sum(counts)
    return text, dict(
        sentences=len(counts),
        total_words=total,
        positions=positions,
        attributed_words=round(attributed, 2),
        word_share=round(100 * attributed / total, 1),
        weighted_share=round(100 * weighted / total, 1),
    )


def observe(
    question: Question,
    site: str,
    text: str,
    engine: str,
    *,
    annotations=None,
    sources=(),
    queries=(),
    live=False,
):
    refs = []
    official = domain(site)
    indices = {}

    def citation(href: str, title: str = "") -> int | None:
        try:
            url = normalize_url(href, auto_scheme=False)
        except InvalidURL:
            return None
        if url not in indices:
            host = domain(url)
            group = "site" if host == official else "community" if host in COMMUNITY else "other"
            refs.append({"url": url, "domain": host, "title": (title or "")[:250] or host, "group": group})
            indices[url] = len(refs)
        return indices[url]

    pieces = []
    offset = 0
    if annotations is None:
        annotations = []
        for m in URL.finditer(text):
            url = m[0].rstrip(",.;:")
            start, end = m.start(), m.start() + len(url)
            if text[:start].endswith("](") and text[end:].startswith(")"):
                # Keep the label in prose and replace only its URL with a clickable reference.
                start -= 1
                end += 1
            annotations.append({"start_index": start, "end_index": end, "url": url})
    uncertain = False
    for a in sorted(
        annotations, key=lambda x: x.get("start_index", 0) if isinstance(x.get("start_index", 0), int) else 0
    ):
        start, end = a.get("start_index"), a.get("end_index")
        if not isinstance(start, int) or not isinstance(end, int) or not 0 <= start <= end <= len(text):
            uncertain = True
            continue
        ref = citation(a.get("url", ""), a.get("title", ""))
        if not ref:
            uncertain = True
            continue
        if start < offset:
            # Multiple references can be anchored to the same span.
            pieces.append({"text": "", "ref": ref})
            continue
        # An annotated span can be ordinary linked prose. Only replace a
        # reference marker or URL. Keep names and claims inside other spans.
        span = text[start:end]
        marker = re.fullmatch(
            r"\s*(?:\[[^\n\]]*\]|【[^\n】]*】|\(?https?://\S+\)?|\(\s*\[[^\]]+\]\(https?://\S+\)\s*\))\s*",
            span,
            re.I,
        )
        pieces.append({"text": text[offset : start if marker else end], "ref": ref})
        offset = end
    pieces.append({"text": text[offset:], "ref": None})
    for url in sources:
        citation(url)
    prose, exposure = _prose_and_exposure(pieces, refs)
    # A linked domain in a bibliography should not count as a brand mention.
    prose = name_prose(prose)
    cited = any(r["group"] == "site" for r in refs)
    if not official or not cited and (uncertain or not refs and not live):
        cited = None
    return {
        "id": uuid4().hex,
        "created_at": datetime.now(UTC).isoformat(),
        "engine": engine,
        "mode": "web" if live else "import",
        "search_setting": "on" if live else getattr(question, "search_setting", "unknown"),
        "context": getattr(question, "context", ""),
        "prompt": question.prompt,
        "brand": question.brand,
        "segment": question.segment,
        "provider": "openai" if live else "import",
        "primed_competitors": [n for n in question.competitors if in_prompt(n, question.prompt)],
        "intent": question.intent,
        "prompted": in_prompt(question.brand, question.prompt) or site_in_prompt(official, question.prompt),
        "citation_incomplete": uncertain,
        "mentioned": mentioned(question.brand, prose),
        "cited": cited,
        "exposure": exposure if not uncertain and cited else None,
        "competitors": {name: mentioned(name, prose) for name in question.competitors},
        "text": text,
        "parts": pieces,
        "sources": refs,
        "queries": [q.strip()[:600] for q in queries if isinstance(q, str) and q.strip()][:30],
        "review": AnswerReview(verdict="unreviewed").model_dump(exclude_none=True),
    }


def import_answer(body: ImportAnswer, site: str):
    return observe(body, site, body.text, body.engine, sources=body.sources, queries=body.queries)


class SearchUnavailable(Exception):
    pass


def live_answer(question: Question, site: str):
    """One explicitly requested API search. Never prime it with the audited brand or page."""
    from openai import OpenAI, OpenAIError

    if not os.getenv("OPENAI_API_KEY"):
        raise SearchUnavailable("Set OPENAI_API_KEY on the server or import an existing answer.")
    try:
        response = OpenAI(max_retries=0, timeout=75).responses.create(
            model=os.getenv("VISIBILITY_MODEL") or "gpt-5.4-mini",
            tools=[{"type": "web_search"}],
            tool_choice="required",
            input=question.prompt,
            store=False,
            max_output_tokens=2200,
        )
    except OpenAIError as exc:
        raise SearchUnavailable(
            "Search failed. Check model access, API limits and the server key, or import an answer."
        ) from exc

    text = ""
    citations, queries = [], []
    searched = False
    for obj in response.output:
        item = obj.model_dump()
        if item["type"] == "web_search_call" and item.get("status") == "completed":
            searched = True
            action = item.get("action") or {}
            if action.get("type") == "search":
                queries.extend(action.get("queries") or ([action["query"]] if action.get("query") else []))
        if item["type"] != "message":
            continue
        for part in item["content"]:
            if part["type"] != "output_text":
                continue
            if text:
                text += "\n"
            for a in part.get("annotations", []):
                if a["type"] == "url_citation":
                    citations.append(
                        {
                            **a,
                            "start_index": len(text) + a["start_index"],
                            "end_index": len(text) + a["end_index"],
                        }
                    )
            text += part["text"]
    if not searched or not text.strip() or response.status != "completed":
        raise SearchUnavailable(
            "The provider did not return a complete web search answer. No observation was recorded."
        )
    return observe(question, site, text, response.model, annotations=citations, queries=queries, live=True)
