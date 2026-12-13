"""Ten diagnostics. Missing observations are always distinct from visible gaps."""

from __future__ import annotations

import re
from collections import Counter
from urllib.parse import urlsplit

from protego import Protego

from . import buyer
from .extract import Content, google_directives
from .network import Page, Render, domain

# The first three checks are about access. The rest describe evidence.
LABELS = {
    "crawl": ("Search crawler access", "Discovery", ["bots", "search"]),
    "index": ("Indexing and snippets", "Discovery", ["search", "js"]),
    "render": ("Content before JavaScript", "Discovery", ["js"]),
    "questions": ("Related buyer questions", "Relevance", ["search", "shopping"]),
    "needs": ("Buyer requirements", "Relevance", ["shopping"]),
    "compare": ("Reasons to choose you", "Relevance", ["helpful", "earned"]),
    "niche": ("Specific audience", "Relevance", ["bias", "helpful"]),
    "proof": ("Evidence for claims", "Trust", ["geo", "helpful"]),
    "external": ("Outside coverage", "Trust", ["earned", "bias"]),
    "identity": ("Product and seller identity", "Trust", ["feed", "shopping"]),
}


def check(key, status, summary, evidence=(), action="", how="", *, title=None, refs=None):
    label, group, sources = LABELS[key]
    return {
        "id": key,
        "title": title or label,
        "group": group,
        "status": status,
        "summary": summary,
        "evidence": [s[:320] for s in evidence if s][:12],
        "action": action,
        "how": how,
        "sources": refs or sources,
    }


def access(url: str, robots: Page | None):
    if not url:
        return check("crawl", "unknown", "A draft has no public robots.txt file.")
    if (
        robots is None
        or robots.status not in (200, 404, 410)
        or (robots.status == 200 and re.search(r"<(?:html|!doctype|body)\b", robots.text[:600], re.I))
    ):
        msg = f"HTTP {robots.status}" if robots else "No response"
        return check(
            "crawl",
            "unknown",
            "Couldn’t verify the site’s robots.txt rules.",
            [msg],
            "Verify robots.txt",
            "Open /robots.txt and check the public URL for each search crawler. A server error can interrupt crawling.",
        )
    text = robots.text if robots.status == 200 else ""
    rules = Protego.parse(text)
    bots = {name: rules.can_fetch(url, name) for name in ("OAI-SearchBot", "Googlebot", "GPTBot")}
    blocked = [name for name in ("OAI-SearchBot", "Googlebot") if not bots[name]]
    details = [
        f"{name} · {'Allowed' if allowed else 'Disallowed'}"
        + (" (training only, unscored)" if name == "GPTBot" else "")
        for name, allowed in bots.items()
    ]
    if robots.status != 200:
        details.append(f"robots.txt returned HTTP {robots.status}. No rules found.")
    details.append(
        "Rules for " + (urlsplit(url).path or "/") + ". Actual bot visits and firewall policy are unverified."
    )
    return check(
        "crawl",
        "gap" if blocked else "pass",
        f"{' and '.join(blocked)} disallowed for this URL."
        if blocked
        else "No robots.txt restriction found for either search crawler.",
        details,
        "Review access for " + " and ".join(blocked) if blocked else "",
        "If the page should be public, adjust the matching path rule in robots.txt and check server logs. Keep private routes and your training preferences intact.",
    )


def indexing(page: Page, raw: Content, rendered: Content | None):
    instructions = list(
        dict.fromkeys(
            [
                *raw.directives,
                *google_directives(page.robots_headers),
                *(rendered.directives if rendered else []),
            ]
        )
    )
    # Values like "max-image-preview: none" are image controls, not "none".
    limits = sorted(
        {
            match[1]
            for row in instructions
            for match in re.finditer(
                r"(?:^|,)\s*(noindex|none|nosnippet|max-snippet\s*:\s*0)(?=\s*(?:,|$))",
                row.split("·", 1)[-1].lower(),
            )
        }
    )
    canonical = set(raw.canonical + (rendered.canonical if rendered else []))
    conflict = (
        len(canonical) > 1
        or len(raw.canonical) > 1
        or (rendered and len(rendered.canonical) > 1)
        or any(
            domain(c) != domain(page.url)
            or urlsplit(c).path.rstrip("/") != urlsplit(page.url).path.rstrip("/")
            for c in canonical
        )
    )
    details = [
        f"HTTP {page.status}",
        *instructions,
        *(f"Canonical · {u or 'Invalid URL'}" for u in sorted(canonical)),
    ]
    if raw.title:
        details.append(f"Title · {raw.title}")
    if limits or page.status != 200:
        reason = f"HTTP {page.status} on this page" if page.status != 200 else ", ".join(limits)
        return check(
            "index",
            "gap",
            "Search visibility may be restricted by " + reason + ".",
            details,
            "Resolve page access or snippet restrictions",
            "Verify the intended URL returns a public 200 response. If it should appear, review robots meta tags and X-Robots-Tag headers in the original response. Check URL Inspection in Search Console after the change.",
        )
    if conflict:
        return check(
            "index",
            "partial",
            "The canonical URL is inconsistent or points to another page.",
            details,
            "Verify the preferred page",
            "Check that exactly one canonical points to the intended page. Keep it stable through rendering. Syndicated content may intentionally point elsewhere.",
        )
    return check(
        "index",
        "pass",
        "No obvious indexing or snippet block found.",
        details
        + ["Check URL Inspection and AI feature settings in Google Search Console to confirm eligibility."],
    )


def rendering(raw: Content, shown: Content | None, render: Render):
    if not shown:
        return check(
            "render",
            "unknown",
            "We could only read the original HTML.",
            [render.note, f"Initial text · {len(raw.text):,} characters"],
        )
    before = set(re.findall(r"\w+", raw.text.casefold()))
    after = set(re.findall(r"\w+", shown.text.casefold()))
    missing = [
        k.replace("_", " ")
        for k in ("price", "availability", "seller_name", "item_id")
        if shown.data.get(k) and not raw.data.get(k)
    ]
    for label, pattern in [("visible price", buyer.PRICE), ("purchase step", buyer.PURCHASE)]:
        if pattern.search(shown.text) and not pattern.search(raw.text):
            missing.append(label)
    if shown.heading and shown.heading.casefold() not in raw.text.casefold():
        missing.append("main heading")
    initial_links = {target for _, target in raw.links}
    browser_links = {target for _, target in shown.links}
    new_links = browser_links - initial_links
    if new_links and (not initial_links or len(new_links) > len(browser_links) / 2):
        missing.append("navigation links")
    details = [
        f"Text in HTML · {len(raw.text):,} characters",
        f"Browser text · {len(shown.text):,} characters",
        f"Distinct links · {len(initial_links)} in HTML, {len(browser_links)} in the browser",
        "Only after rendering · " + ", ".join(missing) if missing else "",
        "Example of a new link · " + sorted(new_links)[0] if new_links else "",
        render.note,
        f"{raw.fragment_links} links use fragment routing." if raw.fragment_links else "",
    ]
    if not after:
        return check("render", "unknown", "No readable body in the browser snapshot.", details)
    if missing or (len(after) > 12 and len(before & after) < len(after) / 2) or raw.fragment_links:
        return check(
            "render",
            "gap" if not before else "partial",
            "Important content or links depend on JavaScript.",
            details,
            "Serve key facts in the initial HTML",
            "Render the name, price, availability and primary links on the server. Use normal href links for distinct pages. Verify the result with Search Console’s rendered page test.",
        )
    return check("render", "pass", "The main text is present before rendering.", details)


def relevance(questions: list, needs: list, comparison: str, detail: str, audience: str):
    missing_topics = [q["topic"] for q in questions if not q["evidence"]]
    count, total = len(questions) - len(missing_topics), len(questions)
    questions_check = check(
        "questions",
        "pass" if not missing_topics else "partial" if count >= total / 2 else "gap",
        f"Found signals for {count} of {total} related questions.",
        [f"{q['topic']} · {q['evidence'] or 'No matching detail found'}" for q in questions],
        "Answer the missing buyer questions",
        "Add useful details about "
        + ", ".join(missing_topics).lower()
        + " where visitors compare options. Combine related answers on the same page. These are suggested questions, not a log of Google’s queries.",
    )
    if not needs:
        needs_check = check(
            "needs",
            "unknown",
            "Add a shopper’s request to check specific constraints.",
            [],
            "Test a real request",
            "Use a concrete budget, use case and must-have feature. Use quotes around any phrases that belong together.",
        )
    else:
        found = [n for n in needs if n["state"] == "found"]
        conflicts = [n["label"] for n in needs if n["state"] == "conflict"]
        unconfirmed = [n["label"] for n in needs if n["state"] != "found"]
        needs_check = check(
            "needs",
            "gap" if conflicts or not found else "partial" if unconfirmed else "pass",
            "The listed price conflicts with the request."
            if conflicts
            else f"Matched {len(found)} of {len(needs)} terms or budget checks.",
            [f"{n['label']} · {n['evidence']}" for n in needs],
            "Check the budget against the listed price" if conflicts else "Clarify the buyer’s requirements",
            "Verify "
            + ", ".join(unconfirmed)
            + ". Give the actual values and limitations. If the item doesn’t fit, explain which option does. Word matches alone cannot establish suitability.",
        )
    return [
        questions_check,
        needs_check,
        check(
            "compare",
            "pass" if comparison and detail else "partial" if comparison or detail else "gap",
            "Found a comparison and a concrete feature."
            if comparison and detail
            else "A feature is listed without a clear trade-off."
            if detail
            else "No specific comparison with supporting details found.",
            [comparison, detail],
            "Show a measurable trade-off",
            "Name a realistic alternative, compare one feature under the same conditions, then say when the alternative makes more sense.",
        ),
        check(
            "niche",
            "pass" if audience else "gap",
            "Found wording that names an intended use or customer."
            if audience
            else "Couldn’t find a clear use case or intended customer.",
            [audience],
            "Describe the audience and the job",
            "Name a particular buyer and the situation you solve well. Test a broad question and a second one with that situation. A niche alone can’t guarantee a recommendation.",
        ),
    ]


def proof(text: str, marker: str, supporting_links: list[str]):
    matched = buyer.PROOF.search(text)
    near = text[max(0, matched.start() - 110) : matched.end() + 140] if matched else ""
    measurement = buyer.find(buyer.QUANTITY, near)
    strong = marker and (measurement or supporting_links)
    return check(
        "proof",
        "pass" if strong else "partial" if marker or supporting_links else "gap",
        "Found a testing or attribution signal with a number or source."
        if strong
        else "Some sourcing cues appear, but the supporting detail is unclear."
        if marker or supporting_links
        else "No test method or named source was detected.",
        [marker, measurement if measurement != marker else "", *supporting_links[:3]],
        "Back one claim with a verifiable result",
        "Show what you tested, how you tested it, and the actual result. Link the test or quote an attributable source with permission. Check that the evidence supports this particular claim.",
    )


def external(url: str, brand: str, source: Content | None, source_url: str, note=""):
    if not url:
        return check("external", "unknown", "Publish the draft to compare it with an outside source.")
    action = "Check an outside source"
    how = "Supply an independent review or test URL with the brand name. Verify the author, date, incentives and whether the review supports the specific claim."
    if not source or not brand or not url:
        return check(
            "external",
            "unknown",
            note or "No outside page was checked. Coverage is unknown.",
            [],
            action,
            how,
        )
    if domain(url) == domain(source_url):
        return check(
            "external", "unknown", "The supplied page belongs to the same site.", [source_url], action, how
        )
    match = re.search(r"(?<!\w)" + re.escape(brand) + r"(?!\w)", source.text, re.I)
    return check(
        "external",
        "pass" if match else "partial",
        "Found the name on another domain. Check independence and context."
        if match
        else "No exact name match on the supplied page.",
        [source_url, buyer.clip(source.text, match) if match else f"Looked for “{brand}”"],
        action,
        how,
    )


def identity(kind: str, page: Content, draft: bool):
    data = page.data
    if kind != "product" or draft:
        name = data.get("title")
        company = data.get("organization") or data.get("brand") or data.get("seller_name")
        return check(
            "identity",
            "pass" if name and company else "partial" if name else "gap",
            "Found an offer name and a business identity."
            if name and company
            else "The offer or provider is unclear.",
            [f"Name · {name}" if name else "", f"Provider · {company}" if company else ""],
            "Identify the offer and its provider",
            "Use a consistent name in the headline and company details. State who provides the service or sells the product, especially when the maker and seller differ.",
            title="Offer and provider identity",
            refs=["helpful", "shopping"],
        )
    keys = ["title", "brand", "seller_name", "item_id", "price", "currency", "availability", "image_url"]
    absent = [k.replace("_", " ") for k in keys if not data.get(k)]
    alerts = []
    if page.product_count > 1:
        alerts.append(f"{page.product_count} products detected. Confirm the selected variant.")
    if page.offer_count > 1:
        alerts.append(f"{page.offer_count} offers detected. Choose one seller and price.")
    if page.bad_schema:
        alerts.append(f"{page.bad_schema} unreadable JSON-LD blocks.")
    if discrepancy := buyer.price_discrepancy(page.text, data):
        alerts.append(discrepancy)
    if data.get("price") and (
        not re.fullmatch(r"\d+(\.\d+)?", data["price"])
        or not re.search(r"[1-9]", data["price"])
        or not re.fullmatch(r"[A-Z]{3}", data.get("currency", ""))
    ):
        alerts.append("Check the amount and three-letter currency.")
    return check(
        "identity",
        "pass" if not absent and not alerts else "partial" if len(absent) <= 4 else "gap",
        f"{len(keys) - len(absent)} of {len(keys)} offer details found in page metadata."
        if absent or alerts
        else "Item, brand, seller and offer details are present.",
        alerts + [f"{k.replace('_', ' ').capitalize()} · {data.get(k, 'Not found')}" for k in keys],
        "Resolve missing or conflicting offer details",
        ("Check " + ", ".join(absent) + ". " if absent else "")
        + "Align visible copy with the item and seller in metadata. If you supply a feed, use a stable ID per variant. This check cannot see a feed you sent to a provider.",
    )


def summary(checks):
    counts = Counter(c["status"] for c in checks)
    assessed = len(checks) - counts["unknown"]
    score = round(100 * (counts["pass"] + 0.5 * counts["partial"]) / assessed) if assessed >= 4 else None
    return {
        "score": score,
        "assessed": assessed,
        **{k: counts[k] for k in ("pass", "partial", "gap", "unknown")},
    }
