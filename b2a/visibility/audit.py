"""One page or draft in, a reproducible snapshot of observed evidence out."""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urljoin, urlsplit
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from . import buyer, checks, context, network, research
from .extract import Content, clean, extract
from .network import Page, ReadError, Render, domain, normalize_url

WALL = re.compile(
    r"verify (?:that )?you(?: are|'re) (?:a )?human|checking your browser|are you a robot|attention required! \| cloudflare|^just a moment\W|performing security verification|enable javascript and cookies to continue",
    re.I,
)
UNAVAILABLE = re.compile(
    r"\b(?:system maintenance is in progress|(?:we(?:’re|'re| are)|the site is|website is) "
    r"(?:currently )?(?:down|closed|offline) for (?:scheduled )?maintenance|"
    r"(?:our |this )?(?:site|store|website) is temporarily unavailable|"
    r"(?:this page|the page you (?:requested|are looking for)) (?:does not exist|could not be found|is missing)|"
    r"we (?:could not|couldn't|couldn’t) find (?:that|this|the requested) page)\b",
    re.I,
)
ERROR_TITLE = re.compile(
    r"^(?:error\s*)?(?:404\b|page not found\b|access denied\b|service unavailable\b|just a moment\b)", re.I
)
SUPPORT = re.compile(
    r"\b(?:review|independent test|case study|lab report|results?|methodology|report|datasheet|research|source|spec sheet|study)\b",
    re.I,
)


class Brief(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    url: str = Field("", max_length=1500)
    description: str = Field("", max_length=8000)
    name: str = Field("", max_length=120)
    brand: str = Field("", max_length=100)
    price: str = Field("", max_length=60)
    prompt: str = Field("", max_length=450)
    category: str = Field("", max_length=100)
    kind: Literal["auto", "website", "product", "service", "software"] = "auto"
    source_url: str = Field("", max_length=1500)
    previous_id: str = Field("", max_length=32, pattern=r"^(?:[a-f0-9]{32})?$")

    @field_validator("url", "source_url")
    @classmethod
    def public_url(cls, url):
        target = normalize_url(url) if url else ""
        if len(target) > 1500:
            raise ValueError("Use a shorter page URL.")
        return target

    @model_validator(mode="after")
    def target(self):
        if self.url and self.description:
            raise ValueError("Choose either a URL or draft copy.")
        if not self.url and (len(self.description) < 10 or not self.name):
            raise ValueError("Give the draft a name and at least 10 characters of product copy.")
        if self.source_url and not self.url:
            raise ValueError("A public product URL is needed to compare other domains.")
        return self


def _optional(url: str, limit: int):
    if url:
        try:
            return network.fetch(url, timeout=5, limit=limit)
        except (ReadError, ValueError):
            return None


def _html(page: Page) -> bool:
    return not page.content_type or page.content_type.split(";")[0].lower().strip() in {
        "text/html",
        "application/xhtml+xml",
    }


def _interruption(page: Content) -> str:
    if WALL.search(page.title + " " + page.text[:550]):
        return "A verification page stopped the reader. Paste your copy to check it separately."
    if ERROR_TITLE.search(page.title) or (not page.product_count and UNAVAILABLE.search(page.text[:550])):
        return "The site returned an error or maintenance page instead of the offer. Try again later or paste your copy."
    return ""


def audit(brief: Brief) -> dict:
    if not brief.url:
        return analyze(brief)
    page = network.fetch(brief.url)
    if page.status == 200 and not _html(page):
        raise ReadError("This address didn’t return a web page. Use the product page or paste its copy.")
    with ThreadPoolExecutor(max_workers=2) as pool:
        robots = pool.submit(_optional, urljoin(page.url, "/robots.txt"), 550_000)
        source = pool.submit(_optional, brief.source_url, 1_500_000)
        rendered = network.render(page) if page.status == 200 and page.body else Render()
    return analyze(brief, page, robots.result(), rendered, source.result())


def _outside(brief: Brief, page_url: str, brand: str, source: Page | None):
    if not brief.source_url:
        return checks.external(page_url, brand, None, "")
    if not brand:
        return checks.external(page_url, "", None, "", "Add the exact brand name to check the source.")
    if source and source.status == 200 and _html(source):
        article = extract(source.text, source.url)
        if article.text and not _interruption(article):
            return checks.external(page_url, brand, article, source.url)
    return checks.external(
        page_url, brand, None, "", "We couldn’t read the outside source. Check it manually."
    )


def _draft(brief):
    text = clean(" ".join((brief.name, brief.description, brief.price)))
    data = {"title": brief.name, "description": brief.description}
    if brief.price:
        data["draft_price"] = brief.price
    if brief.brand:
        data["brand"] = brief.brand
    return Content(title=brief.name, heading=brief.name, data=data, text=text)


def analyze(
    brief: Brief,
    page: Page | None = None,
    robots: Page | None = None,
    rendered: Render | None = None,
    source: Page | None = None,
) -> dict:
    url = page.url if page else ""
    raw = extract(page.text, url) if page and page.status == 200 else Content() if page else _draft(brief)
    shown = extract(rendered.html, url) if rendered and rendered.html else None
    if shown:
        shown.text = clean(rendered.text)
    snapshot = shown if shown and shown.text else raw
    data = {**raw.data, **snapshot.data}
    if snapshot is not raw:
        snapshot.data = data
    text = snapshot.text
    title = brief.name or data.get("title") or urlsplit(url).hostname or "Untitled"
    brand = brief.brand or data.get("brand") or data.get("organization", "")
    category = brief.category or data.get("category", "")[:100]
    kind = (
        buyer.classify(text, data, snapshot.entities, snapshot.product_count)
        if brief.kind == "auto"
        else brief.kind
    )
    results = [checks.access(url, robots)]
    warning = ""
    if page:
        if page.status != 200:
            warning = f"Our reader received HTTP {page.status}. Check the URL or audit the copy separately."
        elif interruption := _interruption(snapshot):
            warning = interruption
        elif not text or (not raw.text and not shown):
            warning = "We couldn’t read any product copy. Check the render or paste a draft."
        if warning and page.status not in (404, 410):
            results.append(
                checks.check(
                    "index",
                    "unknown",
                    "The reader could not verify the page’s indexing instructions.",
                    [warning],
                )
            )
        else:
            results.append(checks.indexing(page, raw, shown))
        results.append(
            checks.check("render", "unknown", warning)
            if warning
            else checks.rendering(raw, shown, rendered or Render())
        )
    else:
        results += [
            checks.check(key, "unknown", "Publish this draft to check the live page.")
            for key in ("index", "render")
        ]

    needs, questions, claims = [], [], []
    language = snapshot.lang or raw.lang
    language_warning = bool(language and language.lower().split("-")[0] != "en")
    if warning or language_warning:
        reason = warning or "This page declares a non-English language. English text checks were skipped."
        results += [
            checks.check(key, "unknown", reason)
            for key in ("questions", "needs", "compare", "niche", "proof")
        ]
        if warning:
            title, data = urlsplit(url).hostname, {}
            brand, category = brief.brand, brief.category
    else:
        links = [f"{label} · {href}" for label, href in snapshot.links if SUPPORT.search(label)]
        comparison = buyer.find(buyer.COMPARISON, text)
        audience = buyer.find(buyer.AUDIENCE, text)
        evidence = buyer.find(buyer.PROOF, text)
        ambiguous = max(raw.product_count, snapshot.product_count, raw.offer_count, snapshot.offer_count) > 1
        needs = buyer.buyer_needs(brief.prompt, text, {**data, "ambiguous": ambiguous})
        claims = context.evidence_sentences(text, buyer.PROOF, buyer.QUANTITY)
        tradeoff = next(
            (s for s in context.sentences(text) if buyer.COMPARISON.search(s) and buyer.DETAIL.search(s)), ""
        )
        questions = buyer.questions(
            title[:80], kind, text, data, comparison, evidence or next(iter(links), ""), audience
        )
        results.extend(
            checks.relevance(
                questions,
                needs,
                comparison,
                (tradeoff[:220] if comparison else buyer.find(buyer.DETAIL, text)),
                audience,
            )
        )
        results.append(checks.proof(text, evidence, links))
    results.append(_outside(brief, url, brand, source))
    results.append(
        checks.check("identity", "unknown", warning) if warning else checks.identity(kind, snapshot, not page)
    )
    # Critical conflicts can't be averaged away by unrelated passing checks.
    for result in results:
        if result["id"] in {"crawl", "index"} and result["status"] == "gap":
            result["hold"] = result["summary"]
        elif result["id"] == "needs" and any(n["state"] == "conflict" for n in needs):
            result["hold"] = result["summary"]
        elif result.get("coverage") == "adverse":
            result["hold"] = (
                "The supplied source contains potential criticism. Check it before drawing conclusions."
            )
    if page and not warning and not data.get("description"):
        # A small, editable excerpt for trying revised copy when no description was published.
        data["excerpt"] = text[:1800]
    return {
        "id": uuid4().hex,
        "method": 2,
        "claims": claims,
        "suggestions": research.suggestions(url, raw.links + (shown.links if shown else []))
        if not warning
        else [],
        "passages": research.passages(text, brief.prompt) if not (warning or language_warning) else [],
        "created_at": datetime.now(UTC).isoformat(),
        "brief": brief.model_dump(),
        "title": title[:160],
        "brand": brand[:100],
        "category": category,
        "kind": kind,
        "url": url,
        "domain": domain(url),
        "data": data,
        "facts": {
            "http": page.status if page else None,
            "lang": language,
            "initial": len(raw.text) if page else None,
            "rendered": len(shown.text) if shown else None,
            "render_note": rendered.note if rendered else "",
            "entities": snapshot.entities,
            "links": len(snapshot.links),
        },
        "warning": warning
        or (
            "This page declares a non-English language. Only technical and identity signals were checked."
            if language_warning
            else ""
        ),
        "checks": results,
        "summary": checks.summary(results),
        "questions": questions,
        "needs": needs,
        "completed": [],
        "answers": [],
        "demo": False,
    }
