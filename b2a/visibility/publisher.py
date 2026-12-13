"""Editorial observations for GEO. Optional context, never a crawler or ranking score."""

from __future__ import annotations

import re
from collections import Counter
from datetime import date

from . import buyer, context
from .extract import Content, clean
from .network import Render, domain

_HYPE = re.compile(
    r"(!{2,}|\b(?:unbelievable|shocking|mind[- ]blowing|you won['’]t believe|guaranteed #?1|world['’]s best|best ever|miracle cure|secret they)\b)",
    re.I,
)
_ATTRIBUTION = re.compile(
    r"\b(?:said|says|reported|according to|wrote|found by|as reported by|told us)\b", re.I
)
_QUOTE = re.compile(r'["“][^"”\n]{12,260}["”]')
_DISCLOSURE = re.compile(
    r"\b(?:AI[- ](?:assisted|generated|written)|(?:written|generated|drafted|edited|produced|translated|created|summarized) (?:in part )?(?:using|with|by) (?:an? )?(?:AI|artificial intelligence|ChatGPT|Claude|Gemini)|"
    r"(?:we|I) (?:used|use) (?:generative )?(?:AI|ChatGPT|Claude|Gemini) to (?:generate|write|produce|translate|summarize|draft|edit))\b",
    re.I,
)
_SUPPORT = re.compile(
    r"\b(?:test(?:s|ing)?|report|data|research|methodology|study|survey|measurements?|standards?|technical|documentation|specifications?|results?|review|warranty|polic(?:y|ies))\b",
    re.I,
)
_CORRECTION = re.compile(
    r"\b(?:correct(?:ed|ion)|revised|last updated|updated on|fact[- ]checked|reviewed by)\b", re.I
)


def _repetition(text: str) -> str:
    rows = [s for s in context.sentences(text)[:700] if 55 <= len(s) <= 420]
    counts = Counter(s.casefold() for s in rows)
    return next((s for s in rows if counts[s.casefold()] >= 3), "")


def _date_issues(info: dict) -> list[str]:
    parsed = {}
    issues = []
    for key in ("published", "updated"):
        if not info.get(key):
            continue
        try:
            parsed[key] = date.fromisoformat(info[key][:10])
        except ValueError:
            issues.append("Check the " + key + " date format.")
        else:
            if parsed[key] > date.today():
                issues.append("The " + key + " date appears to be in the future.")
    if "published" in parsed and "updated" in parsed and parsed["updated"] < parsed["published"]:
        issues.append("The update predates publication.")
    return issues


def evidence(content: Content, url: str, claims: list[dict], rendered: Render | None = None) -> list[dict]:
    """A found cue is an excerpt for a person to inspect, never a quality verdict."""
    text = content.text
    lines = context.sentences(text)[:1200]
    rows = []

    def add(key, title, action, excerpts=(), links=(), flag=False):
        rows.append(
            {
                "id": key,
                "title": title,
                "action": action,
                "excerpts": [s[:420] for s in excerpts if s][:5],
                "links": [{"label": label[:160], "url": href} for label, href in links if href][:5],
                "state": "review" if flag else "located" if any(excerpts) or any(links) else "consider",
            }
        )

    measured = [c["quote"] for c in claims if c["kind"] == "measured"]
    incomplete = [c["quote"] for c in claims if c["kind"] in {"method", "claim", "qualified"}]
    add(
        "results",
        "Firsthand measurements",
        "Identify who tested what, how and when. Pair the conditions and units with the actual outcome. A price or product size alone does not establish that a test happened.",
        measured + incomplete,
        flag=bool(incomplete and not measured),
    )
    supporting = list(
        dict.fromkeys((label, target) for label, target in content.links if _SUPPORT.search(label))
    )
    links = sorted(supporting, key=lambda item: domain(item[1]) == domain(url))
    named = [s for s in lines if _ATTRIBUTION.search(s)]
    quotes = [s for s in lines if _QUOTE.search(s) and _ATTRIBUTION.search(s)]
    add(
        "sources",
        "Original sources and attributed quotes",
        "Link the original report near the claim. Keep quotations accurate and in context. A nearby link alone cannot establish that it supports the text.",
        list(dict.fromkeys(quotes + named))[:3],
        links,
        flag=bool(named and not links and url),
    )
    add(
        "comparison",
        "Concrete trade-offs",
        "State the buyer, the alternative and one verified difference with its limits. Explain when a competing option would fit better.",
        [
            s
            for s in lines
            if buyer.COMPARISON.search(s) and (buyer.DETAIL.search(s) or buyer.PRICE.search(s))
        ][:2],
    )
    info = content.editorial
    byline = [
        caption + " · " + info[k]
        for k, caption in (("byline", "Byline"), ("author", "Metadata author"), ("reviewer", "Reviewer"))
        if info.get(k)
    ]
    profile = [("Author profile", info["profile"])] if info.get("profile") else []
    add(
        "byline",
        "Who wrote or reviewed it",
        "For editorial advice, name the author or reviewer and link to relevant experience. On a storefront, identify the responsible seller. Check that metadata reflects the visible page.",
        byline,
        profile,
        flag=bool(info.get("author") and not info.get("byline")),
    )
    disclosure = [s for s in lines if _DISCLOSURE.search(s)]
    add(
        "disclosure",
        "How the material was produced",
        "Where readers would reasonably ask, explain any substantial automation and who checked the work. Missing disclosure text says nothing about how this page was made.",
        disclosure,
    )
    if not url:
        return rows
    title = clean(content.title)
    repeated = next(
        (
            word
            for word, count in Counter(w.casefold() for w in re.findall(r"\w{4,}", title)).items()
            if count >= 3
        ),
        "",
    )
    alert = bool(repeated or _HYPE.search(title) or not title)
    add(
        "title",
        "Page title and heading",
        "Name the subject and a distinguishing fact. Check for repeated terms, exaggerated promises and differences between the browser title and visible heading.",
        [
            f"Title · {title}" if title else "No document title found.",
            "Heading · " + content.heading if content.heading else "",
            f"Repeated term · {repeated}" if repeated else "",
            "Check the promise in this title." if _HYPE.search(title) else "",
        ],
        flag=alert,
    )
    date_notes = _date_issues(info)
    dates = [
        label + " · " + info[k]
        for k, label in (("published", "Published"), ("updated", "Modified"))
        if info.get(k)
    ]
    add(
        "dates",
        "Publication and review dates",
        "Check the cited version and update stale facts. Only change a date when the underlying material changes.",
        dates + date_notes + [s for s in lines if _CORRECTION.search(s)][:1],
        flag=bool(date_notes),
    )
    repeated_line = _repetition(text)
    add(
        "repetition",
        "Repeated copy",
        "Check whether recurring passages are navigation, product variants or repeated claims. Add useful differences where a buyer needs them. A single page cannot establish publishing volume.",
        [repeated_line],
        flag=bool(repeated_line),
    )
    if rendered and rendered.narrow_overflow is not None:
        add(
            "viewport",
            "Narrow layout",
            "Recheck the page on a real phone. This is a 390 px resize with additional network requests blocked. It cannot measure user performance or confirm that all media loaded.",
            [
                f"Horizontal overflow at 390 px · {rendered.narrow_overflow} px.",
                "Viewport metadata detected."
                if rendered.responsive_meta
                else "No viewport metadata detected.",
            ],
            flag=rendered.narrow_overflow > 1 or not rendered.responsive_meta,
        )
    media = content.media
    if media.get("images") or media.get("video"):
        add(
            "media",
            "Images and video",
            "Keep important facts in visible text. Describe meaningful images, leave decorative alt text empty and verify that media loads without user interaction. This check reads markup only.",
            [
                f"{media['described']} of {media['images']} sampled images have nonempty alt text. {media['missing_alt']} have no alt attribute.",
                f"{media['deferred']} use deferred data attributes without a normal image source. {media['video']} video elements found.",
            ],
            flag=bool(media["deferred"] or media["missing_alt"]),
        )
    return rows
