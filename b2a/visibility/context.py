"""Conservative, local checks for what a passage actually refers to.

A mention is a pointer into the source. Keep uncertainty and contradictions
visible instead of converting every nearby term into an endorsement.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .extract import clean

_SENTENCE = re.compile(r"(?<=[.!?;])\s+|[\r\n]+|[•│|]")
_MOVE = re.compile(
    r"\b(?:choose|try|upgrade to|go (?:with|for)|switch to|opt for|see (?:our|the)|consider (?:our|the)|look (?:at|for))\b"
    r"|\b(?:only (?:available |included )?(?:on|in|for|with)|exclusive(?:ly)? (?:on|to|for|with)|requires? (?:a |an |the )?(?:paid |premium )?(?:plan|subscription|membership|upgrade))\b"
    r"|\b(?:instead of|sold separately|other (?:versions?|models?|plans?)|larger (?:option|model|size)|upgrade required)\b",
    re.I,
)
_CONDITION = re.compile(
    r"\b(?:only|except|exclud\w*|unless|conditional|subject to|additional (?:fee|charge)|optional|accessory|"
    r"members?|subscribers?|qualifying|select (?:models?|styles?|plans?)|orders? (?:over|above)|on purchases|"
    r"with (?:an? )?(?:membership|subscription)|after (?:a )?rebate|when (?:you|purchased)|if (?:you|purchased)|"
    r"instead|alternative|(?:on|for) (?:the )?(?:premium|pro|enterprise|plus|deluxe)\b)\b|\?\s*$",
    re.I,
)
_NEGATIVE = re.compile(
    r"\b(?:not|no|without|never|cannot|can’t|can't|isn’t|isn't|doesn’t|doesn't|won't|won’t|excludes?|lacks?)\s+"
    r"(?:(?:really|quite|fully|currently|yet|a|the|any|include|support|offer|fit|provide|available|eligible|for|have|allow)\s+){0,4}$",
    re.I,
)
_AFTER = re.compile(
    r"^[\s,:\-]*(?:(?:is|are|was|does|do|will) )?(?:excluded|unavailable|unsupported|sold separately|"
    r"not\b|can(?:not|’t|'t) |won['’]t |doesn['’]t |requires? )",
    re.I,
)
_ADVERSE = re.compile(
    r"\b(?:advis\w* against|avoid(?:ed)?|steer clear|skip (?:it|this|the)|(?:do|would|can|could|did)n['’]t recommend|"
    r"(?:do|would|could|did) not recommend|cannot recommend|can['’]t recommend|not recommended|not worth|"
    r"failed (?:our|the|to)|fell short|leaked|broke (?:after|during|within)|misleading|unsafe|disappoint\w*|"
    r"doesn['’]t (?:fit|work|meet)|does not (?:fit|work|meet)|not (?:waterproof|compatible|as advertised)|"
    r"recommend (?:avoiding|against|skipping)|refused (?:a |to )?refund)\b",
    re.I,
)
_UNTESTED = re.compile(
    r"\b(?:never|not|haven['’]t|didn['’]t|couldn['’]t|unable to|could not|cannot|did not|hasn['’]t)\s+"
    r"(?:(?:personally|yet|independently|been|actually)\s+){0,2}(?:test\w*|review\w*|verif\w*|tried|try|confirm\w*|evaluat\w*|use[dn]?|measur\w*)\b"
    r"|\b(?:untested|unverified|no (?:independent )?(?:testing|evidence|review|test)|declined to send)\b",
    re.I,
)
_INCENTIVE = re.compile(
    r"\b(?:sponsored|paid partnership|advertorial|affiliate links?|earn (?:an? )?commission|paid promotion|provided for free)\b",
    re.I,
)
_FIRSTHAND = re.compile(
    r"\b(?:we|i|our (?:team|lab|reviewers?|testers?)) (?:have |also )?(?:rode|used|ran|tested|tried|measured|wore|carried|compared|put|found|verified|benchmarked)\b|\b(?:our (?:testing|tests?|review|trials?) (?:found|showed|confirmed)|hands-on review)\b",
    re.I,
)
_DETAIL = re.compile(
    r"\d+(?:[.,]\d+)?\s*(?:-|\s)?(?:inch|mm|cm|kg|lb|lit[er]|l\b|days?|years?|min|hours?|tests?|%|gb|users?|cycles?|runs?|miles?)|\b(?:for (?:a|one|two|three) (?:week|month|day)|recommend|outperformed|stayed dry|our top pick|excellent|verified|held up|performed well|best for|passed)\b",
    re.I,
)


def sentences(text: str) -> list[str]:
    return [s for raw in _SENTENCE.split(text[:150_000]) if (s := clean(raw))]


def phrase(name: str) -> re.Pattern:
    return re.compile(r"(?<!\w)" + re.escape(name) + r"(?!\w)", re.I)


def passage(text: str, match: re.Match) -> tuple[str, str, str]:
    # Limit context even on pages with a single run-on sentence.
    before = _SENTENCE.split(text[max(0, match.start() - 135) : match.start()])[-1]
    after = _SENTENCE.split(text[match.end() : match.end() + 155], maxsplit=1)[0]
    return before, after, clean(before + match[0] + after)


def scoped(text: str, match: re.Match, title: str = "") -> tuple[str, str, str]:
    before, after, quote = passage(text, match)
    # Negation and restricted offers take precedence over a positive word.
    if _NEGATIVE.search(before) or _AFTER.search(after):
        return "review", "The wording may rule this out.", quote
    # Examples such as "Unlike our smaller bag, this holds 20 L" put the
    # comparison on the left. Keep only the clause containing the offer.
    clause = re.split(r",\s*(?=(?:this|our|it|the)\s+)", before, flags=re.I)[-1] + match[0] + after
    if _MOVE.search(clause):
        return "review", "This passage refers to an alternative or an upgrade.", quote
    if re.search(r"\b(?:on|for|with|in) (?:the |our )?[\w-]+(?: [\w-]+){0,2} only\b", after, re.I):
        return "review", "Only a particular option qualifies.", quote
    # A suffix "only" on a measurement can express a limit of the current
    # item. Do not turn a conditional promise into an unconditional match.
    if _CONDITION.search(clause):
        return "review", "Check which option or condition applies.", quote
    if re.search(r"\b(?:unlike|compared (?:to|with)|versus|vs\.?)\s+[^,]*$", before, re.I):
        return "review", "This may describe the comparison product.", quote
    if title and (
        tier := re.search(
            r"\b(?:pro|premium|plus|enterprise|deluxe|lite|mini|max)\s+(?:plan|model|edition|version|tier)\b",
            clause,
            re.I,
        )
    ):
        if not phrase(tier[0].split()[0]).search(title):
            return "review", "A different plan or model is named here.", quote
    return "found", "", quote


def constraint(prompt_term: str, pattern: re.Pattern, text: str, title: str) -> tuple[str, str, str]:
    """Combine multiple mentions. Never allow one positive to erase a limitation."""
    if avoid := re.fullmatch(
        r"(?:without|no) (leather|wool|latex|cotton|fur|suede|nylon|silk|polyester|plastic)",
        prompt_term,
        re.I,
    ):
        material = re.escape(avoid[1])
        direct = re.compile(
            r"\b(?:genuine|real|100%|made (?:with|of|from)|contains?|material:)\s+(?:genuine |real )?"
            + material
            + r"\b",
            re.I,
        )
        for mention in direct.finditer(text):
            state, _, quote = scoped(text, mention, title)
            if (
                state == "found"
                and not pattern.search(text)
                and not re.search(
                    r"\b(?:alternative|vegan|imitat\w*|faux|synthetic|free of|not|without|no)\b|[- ]free\b",
                    quote,
                    re.I,
                )
            ):
                return "conflict", "This item names a material the buyer excluded.", quote
            return "review", "Verify whether this material belongs to the selected item.", quote

    matches = []
    for candidate in pattern.finditer(text):
        matches.append(scoped(text, candidate, title))
        if len(matches) >= 12:
            break
    # Check a numeric laptop/screen maximum only for explicit sizing context.
    size = re.fullmatch(r"(\d+(?:\.\d+)?)\s*[-– ]?\s*(?:inches|inch|in|[\"″])", prompt_term, re.I)
    if size:
        for limit in re.finditer(
            r"\b(?:fits?|supports?|holds?|accommodates?|max(?:imum)?|up to)\b[^.;!?\n]{0,55}?"
            r"(?P<amount>\d+(?:\.\d+)?)\s*[-– ]?\s*(?:inches|inch|in\b|[\"″])",
            text,
            re.I,
        ):
            _, _, quote = passage(text, limit)
            if (
                re.search(r"\b(?:laptop|notebook|screen|computer|sleeve|device)s?\b", quote, re.I)
                and re.search(
                    r"\b(?:up to|max(?:imum)?|only|or smaller|or less|no larger than)\b", quote, re.I
                )
                and not _MOVE.search(quote)
                and not _NEGATIVE.search(text[max(0, limit.start() - 24) : limit.start()])
                and float(limit["amount"]) < float(size[1])
            ):
                return "conflict", "The stated size limit is too small.", quote
    if not matches:
        return "missing", "No exact wording found. Check for synonyms.", ""
    qualified = next((m for m in matches if m[0] == "review"), None)
    if qualified and (
        len(matches) == 1 or "rule this out" in qualified[1] or all(m[0] == "review" for m in matches)
    ):
        return qualified
    return next((m for m in matches if m[0] == "found"), matches[0])


@dataclass(frozen=True)
class Coverage:
    state: str
    label: str
    quote: str
    incentive: bool = False


def coverage(brand: str, text: str) -> Coverage:
    """Classify a narrow brand window. This never certifies independence."""
    if not brand:
        return Coverage("unknown", "Supply the exact brand name.", "")
    mentions = phrase(brand)
    candidates = []
    incentive = bool(_INCENTIVE.search(text))
    lines = sentences(text)
    for i, line in enumerate(lines):
        match = mentions.search(line)
        if not match:
            continue
        # A round-up may discuss two competing items a sentence apart. Keep
        # evidence tied to a named subject or an immediate pronoun follow-up.
        quote = line[max(0, match.start() - 70) : match.end() + 240]
        following = lines[i + 1] if i + 1 < len(lines) else ""
        if re.match(
            r"^(?:it\b|this (?:one|model|product|item|bag)\b|"
            r"(?:we|i) (?:would |do |did |can |could )?(?:not |never )?"
            r"(?:test(?:ed)?|tried|recommend|avoid|use|used) (?:it|this one)\b)",
            following,
            re.I,
        ):
            quote = clean(quote + " " + following[:180])
        # Explicit contrast can move the subject mid-sentence.
        if re.search(
            r"\b(?:unlike|versus|vs\.?|compared (?:with|to)|whereas|while)\b",
            quote,
            re.I,
        ):
            candidates.append(
                Coverage(
                    "mention",
                    "Comparison mentions the brand. Verify which item was tested.",
                    quote,
                    incentive,
                )
            )
            continue
        if _ADVERSE.search(quote):
            return Coverage("adverse", "Potential criticism or contradictory evidence.", quote, incentive)
        if _UNTESTED.search(quote):
            row = Coverage("unverified", "The source qualifies or disclaims its evidence.", quote, incentive)
        elif incentive:
            row = Coverage("disclosed", "A commercial relationship may influence this source.", quote, True)
        elif _FIRSTHAND.search(quote) and _DETAIL.search(quote):
            row = Coverage(
                "firsthand", "A brand mention appears with a specific firsthand observation.", quote
            )
        else:
            row = Coverage("mention", "Brand mentioned. No clear supporting test detected.", quote)
        candidates.append(row)
        if len(candidates) >= 16:
            break
    for state in ("unverified", "disclosed", "firsthand", "mention"):
        if row := next((r for r in candidates if r.state == state), None):
            return row
    return Coverage("absent", "No exact brand name found on this page.", "", incentive)


def evidence_sentences(text: str, marker: re.Pattern, measurement: re.Pattern) -> list[dict]:
    rows = []
    lines = sentences(text)
    for i, line in enumerate(lines):
        if not marker.search(line):
            continue
        reason = "Testing or attribution language needs a result or a specific source."
        kind = "claim"
        if _UNTESTED.search(line) or _NEGATIVE.search(line[: marker.search(line).start()]):
            kind, reason = "qualified", "The wording limits or denies the underlying test."
        elif measurement.search(line) and re.search(
            r"\b(?:tested|measured|verified|surveyed|benchmarked|trial results|trials?|tests?|stud(?:y|ies)|test(?:ing)? (?:showed|found)|case study)\b",
            line,
            re.I,
        ):
            # Duration and sample size describe the method. A finding must
            # also be observable before this earns full evidence credit.
            next_line = lines[i + 1] if i + 1 < len(lines) else ""
            outcome = re.compile(
                r"\b(?:stayed|remained|lasted|held up|survived|broke|failed|passed|leaked|"
                r"recorded|lost|gained|outperformed|averaged|increased|decreased|reduced|improved|"
                r"(?:showed|found|observed|returned|yielded) (?:that |an? )?[^.!?]{0,50}\d|"
                r"measured (?:at |an? )?\d+(?:\.\d+)?\s*(?:%|kg|g|cm|mm|inches|ms|minutes|hours|days)\b|"
                r"\d+(?:\.\d+)?% (?:of |faster|slower|less|more|lower|higher))",
                re.I,
            )
            if (
                not outcome.search(line)
                and re.match(
                    r"^(?:it|they|we|our (?:test|results?)|the (?:lining|product|item|material|sample|result))\b",
                    next_line,
                    re.I,
                )
                and outcome.search(next_line)
            ):
                line += " " + next_line
            if outcome.search(line):
                kind, reason = (
                    "measured",
                    "A test, quantity and possible outcome appear together. Verify the result.",
                )
            else:
                kind, reason = (
                    "method",
                    "A test and quantity appear together, but the outcome needs verification.",
                )
        elif re.search(r"\baccording to\b", line, re.I):
            reason = "Attribution alone cannot substantiate a claim."
        rows.append({"kind": kind, "quote": line[:350], "reason": reason})
        if len(rows) >= 8:
            break
    return rows
