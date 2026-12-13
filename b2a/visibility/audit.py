"""One page or draft in, a reproducible snapshot of observed evidence out."""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urljoin, urlsplit
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from . import assets, buyer, checks, context, network, publisher, research
from .extract import Content, clean, extract, link
from .network import Page, ReadError, Render, domain, normalize_url
from .robots import SCORED, Policy, policy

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


class _Blocked(ReadError):
    def __init__(self, url: str, message: str):
        super().__init__(message)
        self.url = url


class _Permissions:
    """One audit, with fresh permission checks before page, redirect and asset requests."""

    def __init__(self):
        self.files: dict[str, Page | None] = {}
        self.policies: dict[str, Policy | None] = {}
        self.restrictions: list[str] = []

    def rules(self, url: str):
        location = urljoin(url, "/robots.txt")
        if location not in self.files:
            try:
                self.files[location] = network.fetch(location, timeout=4, limit=550_000)
            except (ReadError, ValueError):
                self.files[location] = None
            try:
                self.policies[location] = policy(self.files[location])
            except ReadError:
                self.policies[location] = None
        return self.policies[location]

    def page(self, url: str) -> bool:
        rules = self.rules(url)
        if rules is None:
            raise _Blocked(
                url,
                "Shortlist couldn’t confirm the site’s robots.txt rules. No page was requested at this address. Check the file or paste your copy.",
            )
        if not rules.can_fetch(url, "ShortlistAudit"):
            raise _Blocked(
                url,
                "The site’s robots.txt excludes ShortlistAudit here. The reader skipped this address. You can still check pasted copy.",
            )
        return True

    def resource(self, url: str) -> bool:
        rules = self.rules(url)
        if rules is None:
            return False
        blocked = [name for name in (*SCORED, "ShortlistAudit") if not rules.can_fetch(url, name)]
        if blocked and len(self.restrictions) < 4:
            # Asset queries can carry transient identifiers.
            reason = f"Resource blocked for {', '.join(blocked)} · {urlsplit(url).path[:160]}"
            if reason not in self.restrictions:
                self.restrictions.append(reason)
        return "ShortlistAudit" not in blocked


def _read_source(url: str):
    if not url:
        return None, ""
    try:
        return network.fetch(url, timeout=9, limit=1_500_000, allowed=_Permissions().page), ""
    except _Blocked as exc:
        return None, "Outside review skipped. " + str(exc)
    except (ReadError, ValueError):
        return None, "We couldn’t read the outside source. Check it manually."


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
    access = _Permissions()
    try:
        page = network.fetch(brief.url, timeout=14, allowed=access.page)
    except _Blocked as exc:
        return analyze(brief, robots=access.files.get(urljoin(exc.url, "/robots.txt")), skipped=exc)
    if page.status == 200 and not _html(page):
        raise ReadError("This address didn’t return a web page. Use the product page or paste its copy.")
    with ThreadPoolExecutor(max_workers=1) as pool:
        source = pool.submit(_read_source, brief.source_url)
        rendered = (
            network.render(page, allowed=access.resource) if page.status == 200 and page.body else Render()
        )
        rendered.restrictions = tuple(access.restrictions)
        article, reason = source.result()
    return analyze(
        brief,
        page,
        access.files.get(urljoin(page.url, "/robots.txt")),
        rendered,
        article,
        source_note=reason,
    )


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
    *,
    skipped: _Blocked | None = None,
    source_note: str = "",
) -> dict:
    url = page.url if page else skipped.url if skipped else ""
    raw = extract(page.text, url) if page and page.status == 200 else Content() if url else _draft(brief)
    shown = extract(rendered.html, url) if rendered and rendered.html else None
    if shown:
        shown.text = clean(rendered.text)
        for label, href in rendered.shadow_links:
            if target := link(url, href):
                shown.links.append((clean(label), target))
    snapshot = shown if shown and shown.text else raw
    data = {**raw.data, **snapshot.data}
    if snapshot is not raw:
        # Keep both original observations intact for the rendering comparison.
        snapshot = replace(snapshot, data=data)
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
    warning = str(skipped) if skipped else ""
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
            checks.check(key, "unknown", warning or "Publish this draft to check the live page.")
            for key in ("index", "render")
        ]

    needs, questions, claims = [], [], []
    ambiguous = max(raw.product_count, snapshot.product_count, raw.offer_count, snapshot.offer_count) > 1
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
    results.append(
        checks.external(url, brand, None, "", source_note or warning)
        if source_note or skipped
        else _outside(brief, url, brand, source)
    )
    results.append(
        checks.check("identity", "unknown", warning) if warning else checks.identity(kind, snapshot, not page)
    )
    # Critical conflicts can't be averaged away by unrelated passing checks.
    for result in results:
        if result["id"] in {"crawl", "index"} and result["status"] == "gap":
            result["hold"] = result["summary"]
        elif result["id"] == "crawl" and url and result["status"] == "unknown":
            result["hold"] = "Check robots.txt before relying on a public-page score."
        elif result["id"] == "identity" and kind == "product" and not warning and not language_warning:
            stock, detail = buyer.stock_state(text, data)
            if stock == "review":
                result["hold"] = (
                    "Stock information is conditional or inconsistent. Verify the selected offer."
                )
            elif (
                stock == "unavailable"
                and brief.prompt
                and not re.search(r"\b(?:sold[- ]out|out of stock|discontinued)\b", brief.prompt, re.I)
                and not any(n["state"] == "conflict" for n in needs)
            ):
                result["hold"] = "This offer appears unavailable. Verify current stock for this buyer."
                result["evidence"].insert(0, detail)
            if buyer.price_discrepancy(text, data):
                result["hold"] = (
                    result.get("hold", "")
                    + " The displayed price and offer metadata disagree. Verify the active price, seller and variant."
                ).strip()
            elif ambiguous and buyer.BUDGET.search(brief.prompt):
                result["hold"] = (
                    result.get("hold", "")
                    + " Select the seller and variant before deciding whether the price meets this budget."
                ).strip()
        elif result["id"] == "needs" and any(n["state"] == "conflict" for n in needs):
            result["hold"] = result["summary"]
        elif result.get("coverage") == "adverse":
            result["hold"] = (
                "The supplied source contains potential criticism. Check it before drawing conclusions."
            )
    if page and not warning and not data.get("description"):
        # A small, editable excerpt for trying revised copy when no description was published.
        data["excerpt"] = text[:1800]
    editorial = (
        publisher.evidence(snapshot, url, claims, rendered) if not (warning or language_warning) else []
    )
    samples = list(rendered.assets) if page and rendered and not warning else []
    if samples:
        editorial.append(assets.evidence(samples))
    return {
        "id": uuid4().hex,
        "method": 4,
        "claims": claims,
        "suggestions": research.suggestions(url, raw.links + (shown.links if shown else []))
        if not warning
        else [],
        "publisher": editorial,
        "assets": samples,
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
            "ambiguous": ambiguous,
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
