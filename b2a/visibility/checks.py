"""Ten diagnostics. Missing observations are always distinct from visible gaps."""

from __future__ import annotations

import re
from collections import Counter
from decimal import Decimal
from urllib.parse import parse_qsl, urlsplit

from . import buyer, context
from .extract import Content, google_directives
from .network import Page, ReadError, Render, domain
from .robots import SCORED, path_of, policy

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
    try:
        rules = policy(robots)
    except ReadError as exc:
        return check(
            "crawl",
            "unknown",
            "Couldn’t verify the site’s robots.txt rules.",
            [str(exc)],
            "Verify robots.txt",
            "Open /robots.txt and check the public URL for each search crawler. A server error can interrupt crawling.",
        )
    blocked = [name for name in SCORED if not rules.can_fetch(url, name)]
    details = []
    for agent, suffix in (
        ("OAI-SearchBot", ""),
        ("Googlebot", ""),
        ("GPTBot", " (training only, unscored)"),
        ("PerplexityBot", " (additional search check, unscored)"),
    ):
        trace = rules.explain(url, agent)
        hint = f" · line {trace['line']} · {trace['rule']}" if trace["line"] else ""
        details.append(f"{agent} · {'Allowed' if trace['allowed'] else 'Disallowed'}{suffix}{hint}")
    if robots.status != 200:
        details.append(f"robots.txt returned HTTP {robots.status}. No rules found.")
    details.append("Rules for " + path_of(url) + ". Actual bot visits and firewall policy are unverified.")
    return check(
        "crawl",
        "gap" if blocked else "pass",
        f"{' and '.join(blocked)} disallowed for this URL."
        if blocked
        else "No robots.txt restriction found for OAI-SearchBot or Googlebot.",
        details,
        "Review access for " + " and ".join(blocked) if blocked else "",
        "If the page should be public, adjust the matching path rule in robots.txt and check server logs. Keep private routes and your training preferences intact.",
    )


def _destination(url: str):
    """Keep real subdomains and variant parameters while ignoring common tracking tags."""
    address = urlsplit(url)
    params = sorted(
        (k, v)
        for k, v in parse_qsl(address.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in {"gclid", "fbclid", "msclkid"}
    )
    return address.scheme, address.netloc, address.path.rstrip("/"), params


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
        or any(_destination(c) != _destination(page.url) for c in canonical)
    )
    details = [
        f"HTTP {page.status}",
        *instructions,
        *(f"Canonical · {u or 'Invalid URL'}" for u in sorted(canonical)),
    ]
    if raw.title:
        details.append(f"Title · {raw.title}")
    if sections := max(raw.nosnippet_sections, rendered.nosnippet_sections if rendered else 0):
        details.append(
            f"data-nosnippet on {sections} section(s). Check which facts may be excluded from previews. This is not a whole-page block."
        )
    if any(re.search(r"\bnofollow\b", value, re.I) for value in instructions):
        details.append(
            "Page-level nofollow can limit link discovery. Check important destinations separately."
        )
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


def _offer_changes(raw: Content, shown: Content) -> list[str]:
    changes = []

    def normalized(field, value):
        if field == "price" and re.fullmatch(r"\d+(?:\.\d+)?", value):
            return Decimal(value)
        if field == "availability":
            return re.sub(r"[-_ ]", "", value.lower())
        return value.casefold() if field in {"seller_name", "brand", "currency"} else value

    for key in (
        "item_id",
        "price",
        "currency",
        "availability",
        "brand",
        "seller_name",
        "gtin",
        "mpn",
    ):
        before, after = raw.data.get(key, ""), shown.data.get(key, "")
        if before and normalized(key, before) != normalized(key, after):
            changes.append(f"{key.replace('_', ' ')} · {before[:95]} → {after[:95] or 'removed'}")
    original, now = buyer.visible_prices(raw.text), buyer.visible_prices(shown.text)
    if len(original) == len(now) == 1 and original.keys() != now.keys():
        changes.append(f"visible price · {next(iter(original.values()))} → {next(iter(now.values()))}")
    left, _ = buyer.stock_state(raw.text, {})
    right, _ = buyer.stock_state(shown.text, {})
    if left != right and "missing" not in (left, right):
        changes.append(f"visible stock · {left} → {right}")
    return changes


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
    changes = _offer_changes(raw, shown)
    issues = list(render.restrictions)
    timing_notes = []
    if render.late_text:
        timing_notes.append(
            "Visible text changed between the early and final browser samples. Verify the settled offer."
        )
    if render.script_errors:
        timing_notes.append(
            f"The replay recorded {render.script_errors} uncaught script error(s). Check the live browser console."
        )
    if render.shadow_links:
        issues.append(
            f"Found {len(render.shadow_links)} link(s) inside open shadow DOM. Confirm they appear to the crawler."
        )
    if raw.scripted_links or shown.scripted_links:
        issues.append("Some navigation depends on a click without a normal href destination.")
    if (raw.nofollow_links and raw.nofollow_links == len(raw.links)) or (
        shown.nofollow_links and shown.nofollow_links == len(shown.links)
    ):
        issues.append("Every observed destination has rel=nofollow. Check alternate discovery paths.")
    if raw.title != shown.title:
        issues.append(
            f"Document title changed · {raw.title[:90] or 'absent'} → {shown.title[:90] or 'absent'}"
        )
    if raw.description != shown.description:
        issues.append("The meta description changes during rendering.")
    details = [
        *("Offer changed · " + change for change in changes),
        *issues,
        *timing_notes,
        f"Observed for {render.observation_ms:,} ms after DOMContentLoaded. Later changes may be missed."
        if render.observation_ms is not None
        else "",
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
    if (
        changes
        or issues
        or missing
        or (len(after) > 12 and len(before & after) < len(after) / 2)
        or raw.fragment_links
    ):
        return check(
            "render",
            "gap" if not before else "partial",
            "Offer details change between HTML and the browser."
            if changes
            else "Review resource permissions or link and metadata differences."
            if issues
            else "Important content or links depend on JavaScript.",
            details,
            "Reconcile initial and rendered facts" if changes else "Review page rendering and link access",
            "Confirm the selected option has a consistent ID, price, currency and stock status before and after JavaScript. Check that critical resources are accessible. Use normal href links for distinct pages. Verify the rendered page in Search Console.",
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
            "This offer conflicts with " + ", ".join(conflicts) + "."
            if conflicts
            else f"Matched {len(found)} of {len(needs)} terms or budget checks.",
            [f"{n['label']} · {n['evidence']}" for n in needs],
            "Resolve the mismatch with the buyer’s request"
            if conflicts
            else "Clarify the buyer’s requirements",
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
    claims = context.evidence_sentences(text, buyer.PROOF, buyer.QUANTITY)
    measured = next((c for c in claims if c["kind"] == "measured"), None)
    strong = bool(measured)
    return check(
        "proof",
        "pass" if strong else "partial" if marker or supporting_links else "gap",
        "Found a test, a quantity and a possible result. Check the method and outcome."
        if strong
        else "Some sourcing cues appear, but the supporting detail is unclear."
        if marker or supporting_links
        else "No test method or named source was detected.",
        [*(c["quote"] + " · " + c["reason"] for c in claims), *supporting_links[:3]],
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
    result = context.coverage(brand, source.text)
    status = {"adverse": "gap", "firsthand": "pass"}.get(result.state, "partial")
    if result.state == "adverse":
        action = "Investigate the criticism in the outside source"
        how = "Check the exact model and date, reproduce the issue and address any real limitation. Retain the criticism in your evaluation."
    row = check(
        "external",
        status,
        result.label,
        [
            source_url,
            result.quote or f"Looked for “{brand}”",
            "Domain and language are signals. Verify the author, independence and relevance.",
        ],
        action,
        how,
    )
    row["coverage"] = result.state
    return row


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
    stock, explanation = buyer.stock_state(page.text, data)
    if stock == "review":
        alerts.append(f"Confirm stock for this option · {explanation}")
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
    score = (
        round(100 * (counts["pass"] + 0.5 * counts["partial"]) / assessed)
        if assessed >= 4 and not any(c.get("hold") for c in checks)
        else None
    )
    return {
        "score": score,
        "assessed": assessed,
        **{k: counts[k] for k in ("pass", "partial", "gap", "unknown")},
    }
