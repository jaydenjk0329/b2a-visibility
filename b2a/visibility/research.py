"""Bounded, on-demand reading of first-party, competitor and editorial pages.

Secondary pages are observations, never silent changes to the primary score.
No search engine or LLM is needed. The scanner follows selected public HTML
links on the original origin only, with separate explicit outside targets.
"""

from __future__ import annotations

import re
import time
from collections import Counter
from dataclasses import asdict
from datetime import UTC, datetime
from urllib.parse import unquote, urljoin, urlsplit, urlunsplit
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from . import buyer, checks, context, network
from .extract import Content, extract
from .network import InvalidURL, Page, ReadError, domain, normalize_url
from .robots import Policy
from .robots import policy as parse_policy

# Only navigate to likely informational documents. Never follow transactional links.
_SKIP = re.compile(
    r"(?:^|[^a-z0-9])(?:add[-_]?to[-_]?(?:cart|wishlist|basket|bag)|cart|checkout|order|buy|delete|remove|pay|payment|logout|log[-_]?in|signup|register|account|auth|admin|wp-admin|unsubscribe|subscribe|confirm|submit|download|billing-portal|api|search|wishlist|session)(?=$|[^a-z0-9])|\.(?:js|css|pdf|txt|zip|jpg|jpeg|png|webp|svg|ico|mp[34]|xml|json)(?:$|\?)",
    re.I,
)
_TOPICS = (
    (
        "Policies",
        r"\b(?:returns?|shipping|delivery|refunds?|exchanges?|cancel\w*|warranty|guarantee|pickup|repairs?)\b",
    ),
    ("Pricing", r"\b(?:pricing|prices?|costs?|plans?|subscriptions?|billing|packages?)\b"),
    (
        "Help",
        r"\b(?:help|faq\w*|support|questions|docs?|documentation|compatibility|sizing|specifications?)\b",
    ),
    (
        "Testing",
        r"\b(?:stud(?:y|ies)|reports?|reviews?|test\w*|methodology|research|results?|proof|certification|benchmarks?|press|awards?)\b",
    ),
    (
        "Alternatives",
        r"\b(?:compar\w*|versus|vs|alternatives?|features?|integrations?|use cases?|customers?)\b",
    ),
    ("Business", r"\b(?:about|team|contact|story|company|locations?)\b"),
    ("Product", r"\b(?:products?|collections?|services?|catalog|shop|solutions?)\b"),
)
_CUES = [(label, re.compile(exp, re.I)) for label, exp in _TOPICS]
KEYS = ("title", "brand", "seller_name", "price", "currency", "availability", "item_id", "gtin", "category")
PUBLIC_FACTS = (
    "Cost",
    "Availability",
    "Use case",
    "Delivery",
    "After purchase",
    "Compatibility",
    "Billing",
    "Terms",
    "Coverage",
    "Comparison",
    "Evidence",
)


class ResearchInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    site_pages: int = Field(5, ge=0, le=12, strict=True)
    competitors: list[str] = Field(default_factory=list, max_length=3)
    sources: list[str] = Field(default_factory=list, max_length=5)

    @field_validator("competitors", "sources")
    @classmethod
    def targets(cls, raw):
        urls = [normalize_url(item) for item in raw]
        if any(not public_page(u) for u in urls):
            raise ValueError("Use public informational pages without account or checkout actions.")
        return list(dict.fromkeys(urls))

    @model_validator(mode="after")
    def distinct(self):
        if not (self.site_pages or self.competitors or self.sources):
            raise ValueError("Choose linked pages, competitors or outside sources.")
        if set(self.competitors) & set(self.sources):
            raise ValueError("A competitor page cannot also serve as an outside review.")
        return self


def public_page(url):
    parts = urlsplit(url)
    return not _SKIP.search(unquote(parts.path + "?" + parts.query))


def kind_of_link(label, url):
    wording = label + " " + unquote(urlsplit(url).path).replace("-", " ").replace("_", " ")
    return next((title for title, p in _CUES if p.search(wording)), "")


def suggestions(home: str, links: list[tuple[str, str]]) -> list[dict]:
    """Pick across topics so dozens of product cards cannot crowd out a policy."""
    if not home:
        return []
    buckets = {}
    seen = {home.rstrip("/")}
    for label, url in links:
        parsed = urlsplit(url)
        if not public_page(url):
            continue
        if parsed.query and not all(p.startswith(("utm_", "ref=")) for p in parsed.query.split("&")):
            continue
        url = urlunsplit((*parsed[:3], "", ""))
        if url.rstrip("/") in seen:
            continue
        local = parsed[:2] == urlsplit(home)[:2]
        category = kind_of_link(label, url)
        if not category or (not local and (category != "Testing" or domain(url) == domain(home))):
            continue
        seen.add(url.rstrip("/"))
        bucket = category if local else "Outside"
        buckets.setdefault(bucket, []).append(
            {"url": url, "label": label[:100] or parsed.path[:100], "topic": bucket}
        )
    return [
        rows[i]
        for i in range(6)
        for name in [*[t for t, _ in _TOPICS], "Outside"]
        if len(rows := buckets.get(name, [])) > i
    ][:32]


def passages(text: str, prompt: str = "", limit: int = 4800) -> list[str]:
    """Keep bounded, verbatim passages for review, anchored to facts and constraints."""
    words = {w.lower() for w in re.findall(r"\w{4,}", prompt)}
    rows = {}
    for i, line in enumerate(context.sentences(text)[:1200]):
        # HTML without sentence punctuation sometimes collapses to a single long line.
        for j in range(0, min(len(line), 3000), 420):
            part = line[j : j + 420].strip()
            if (len(part) < 4 and not buyer.PRICE.search(part)) or part in rows:
                continue
            priority = sum(
                bool(p.search(part))
                for p in (
                    buyer.PRICE,
                    buyer.PROOF,
                    buyer.MEASURE_RE,
                    buyer.TERMS,
                    buyer.COMPARISON,
                    buyer.STOCK,
                    buyer.AUDIENCE,
                    buyer.DELIVERY,
                )
            )
            priority += min(3, len(words & set(re.findall(r"\w{4,}", part.lower()))))
            rows[part] = (priority + (i < 2 and j == 0), i, j)
    ordered = sorted(rows, key=lambda p: (-rows[p][0], rows[p][1], rows[p][2]))
    chosen = []
    for line in ordered:
        if len(line) + 1 <= limit:
            chosen.append(line)
            limit -= len(line) + 1
        if limit < 20 or len(chosen) >= 36:
            break
    return sorted(chosen, key=lambda p: rows[p][1:])


class Reader:
    """Per-scan policy cache. No cookies, form submissions or arbitrary navigations."""

    def __init__(self, seconds=32):
        self.end = time.monotonic() + seconds
        self.policies = {}
        self.remaining = 18_000_000

    def budget(self):
        return max(0, self.end - time.monotonic())

    def policy(self, url: str):
        origin = urljoin(url, "/robots.txt")
        if origin not in self.policies:
            self.policies[origin] = None
            try:
                file = network.fetch(origin, timeout=min(3, self.budget()), limit=520_000, origin=origin)
                self.policies[origin] = parse_policy(file)
            except (InvalidURL, ReadError):
                return None
        return self.policies[origin]

    def read(self, url: str):
        if not self.budget() or self.remaining <= 0:
            raise ReadError("Scan limit reached. Try fewer pages.")
        policy = self.policy(url)
        if policy is None:
            raise ReadError("Couldn’t verify robots.txt on this site.")

        def allowed(target):
            return (
                public_page(target)
                and policy.can_fetch(target, "ShortlistAudit")
                and urlsplit(target)[:2] == urlsplit(url)[:2]
            )

        if not allowed(url):
            raise ReadError("Skipped by the site’s crawl rules or the read-only policy.")
        if self.budget() <= 0:
            raise ReadError("The time limit was reached.")
        page = network.fetch(
            url,
            origin=url,
            allowed=allowed,
            timeout=min(5, self.budget()),
            limit=min(self.remaining, 2_000_000),
        )
        self.remaining -= len(page.body)
        if page.status != 200:
            raise ReadError(f"Received HTTP {page.status}.")
        from .audit import _html, _interruption

        if not _html(page):
            raise ReadError("This link does not point to an HTML page.")
        parsed = extract(page.text, page.url)
        if issue := _interruption(parsed):
            raise ReadError(issue)
        if not parsed.text:
            raise ReadError("No readable text in the original HTML.")
        return page, parsed, policy


def _facts(source: Content, name: str, kind: str) -> list[dict]:
    text = source.text
    return buyer.questions(
        name,
        kind,
        text,
        source.data,
        buyer.find(buyer.COMPARISON, text),
        buyer.find(buyer.PROOF, text),
        buyer.find(buyer.AUDIENCE, text),
    )


def _details(page: Page, source: Content, role: str, report: dict, policy: Policy):
    label = source.data.get("title") or source.heading or source.title or domain(page.url)
    english = not source.lang or source.lang.lower().split("-")[0] == "en"
    prompt = report["brief"]["prompt"]
    signals = checks.indexing(page, source, None)
    data = {k: source.data[k] for k in KEYS if source.data.get(k)}
    row = {
        "url": page.url,
        "role": role,
        "title": label[:140],
        "domain": domain(page.url),
        "index": signals["summary"],
        "index_status": signals["status"],
        "lang": source.lang,
        "blocked": [bot for bot in ("Googlebot", "OAI-SearchBot") if not policy.can_fetch(page.url, bot)],
        "facts": data,
        "passages": passages(source.text, prompt, 1600) if english else [],
        "questions": [],
        "needs": [],
        "claims": [],
    }
    if not english:
        row["note"] = "English copy checks skipped for this page."
        return row
    if role == "source":
        row["coverage"] = asdict(context.coverage(report["brand"], source.text))
    else:
        row["questions"] = [q for q in _facts(source, label[:80], report["kind"]) if q["evidence"]]
        row["claims"] = context.evidence_sentences(source.text, buyer.PROOF, buyer.QUANTITY)[:4]
        row["needs"] = buyer.buyer_needs(
            prompt, source.text, {**data, "ambiguous": source.offer_count > 1 or source.product_count > 1}
        )
        if role == "competitor":
            row["identity"] = checks.identity(report["kind"], source, False)
    return row


def _gaps(report: dict, rows: list[dict]) -> list[dict]:
    """Surface concrete differences without assuming another page covers this SKU."""
    opportunities = []
    on_page = {q["topic"] for q in report["questions"] if q["evidence"]}
    local_needs = {n["label"]: n["state"] for n in report["needs"]}

    def add(row, title, why, quote):
        opportunities.append(
            {"title": title, "why": why, "quote": quote[:320], "url": row["url"], "role": row["role"]}
        )

    for row in rows:
        if row.get("error"):
            continue
        if row["role"] == "source":
            c = row.get("coverage")
            if c and c["state"] in {"adverse", "unverified", "disclosed"}:
                add(row, "Review the outside claim", c["label"], c["quote"])
            continue
        if row["role"] == "site" and (row["blocked"] or row["index_status"] == "gap"):
            add(
                row,
                "Check access to " + row["title"],
                "Confirm this page should be public and eligible for search.",
                "Blocked for " + ", ".join(row["blocked"]) if row["blocked"] else row["index"],
            )
        for n in row["needs"]:
            if n["state"] == "found" and local_needs.get(n["label"]) in {"missing", "review", "conflict"}:
                if row["role"] == "competitor":
                    add(
                        row,
                        "Compare “" + n["label"] + "” against " + row["title"],
                        "This other page addresses a buyer requirement that your page leaves open. Check the exact version and compare both under the same terms.",
                        n["evidence"],
                    )
                elif row["topic"] in {"Policies", "Help", "Pricing"}:
                    add(
                        row,
                        "Confirm “" + n["label"] + "” on this offer",
                        "A linked page may answer the buyer. Check eligibility and link the applicable terms beside the offer.",
                        n["evidence"],
                    )
        for question in row["questions"]:
            topic = question["topic"]
            if topic in on_page or topic not in PUBLIC_FACTS:
                continue
            if row["role"] == "site":
                if row["topic"] == "Product" or topic == "Availability":
                    continue
                advice = "A linked page contains a potential answer. Check it applies to the exact offer before quoting or linking it."
            else:
                advice = "A competing page provides a detail your listing may lack. Verify your own terms and give buyers a direct comparison."
            add(row, "Clarify " + topic.lower(), advice, question["evidence"])
    # Keep a mix of sources when a single long comparison covers many questions.
    kept, counts = [], Counter()
    for item in opportunities:
        if counts[item["url"]] < 3 and not any(
            p["title"] == item["title"] and p["role"] == item["role"] for p in kept
        ):
            kept.append(item)
            counts[item["url"]] += 1
    return kept[:14]


def investigate(report: dict, params: ResearchInput) -> dict:
    home = report["url"]
    if params.site_pages and not home:
        raise ValueError("Provide a public URL to follow related pages, or set linked pages to zero.")
    if params.sources and not report["brand"]:
        raise ValueError("Set the brand on the audit before checking an outside source.")
    if any(home and domain(target) == domain(home) for target in params.competitors + params.sources):
        raise ValueError("Use a different domain for an outside source or competing page.")
    reader = Reader()
    rows = []
    queue = [
        s
        for s in report.get("suggestions", [])
        if s["topic"] != "Outside" and urlsplit(s["url"])[:2] == urlsplit(home)[:2]
    ]
    seen = {home.rstrip("/")}

    def collect(target, role, topic):
        row = {"url": target, "title": domain(target), "domain": domain(target), "role": role, "topic": topic}
        try:
            page, source, policy = reader.read(target)
            if page.url.rstrip("/") in seen:
                raise ReadError("Already covered by another URL in this scan.")
            seen.add(page.url.rstrip("/"))
            row.update(_details(page, source, role, report, policy))
            if role == "site":
                queue.extend(s for s in suggestions(home, source.links) if s["topic"] != "Outside")
        except (ReadError, InvalidURL) as exc:
            row["error"] = str(exc)
        rows.append(row)

    for link in params.competitors:
        collect(link, "competitor", "Competitor")
    for link in params.sources:
        collect(link, "source", "Outside")
    # A page can be an all-JavaScript shell or have no suitable links. In
    # that case, try the site's public root once to find the main navigation.
    root = urljoin(home, "/") if home else ""
    if root:
        queue.append({"url": root, "topic": "Home"})
    queued = set(seen)
    count = 0
    while queue and count < params.site_pages:
        link = queue.pop(0)
        key = link["url"].rstrip("/")
        if key in queued or key in seen:
            continue
        queued.add(key)
        collect(link["url"], "site", link["topic"])
        count += 1
    return {
        "id": uuid4().hex,
        "created_at": datetime.now(UTC).isoformat(),
        "settings": params.model_dump(),
        "pages": rows,
        "opportunities": _gaps(report, rows),
        "read": sum("error" not in r for r in rows),
    }
