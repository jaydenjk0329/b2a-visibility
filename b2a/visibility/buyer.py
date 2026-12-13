"""Inspectable English-language shopping signals, deliberately separate from live answers."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from . import context
from .extract import clean

MONEY = r"(?:(?:[$€£¥]|\b(?:USD|GBP|EUR|CAD|AUD|JPY)\s+)\s*\d+(?:,\d+)*(?:\.\d+)?|\b\d+(?:,\d+)*(?:\.\d+)?\s*(?:USD|GBP|EUR|CAD|AUD|JPY|dollars?|euros?|pounds?)\b)"
PRICE = re.compile(MONEY, re.I)
BUDGET = re.compile(
    r"\b(under|below|less than|up to|no more than|at most|budget(?: of)?|within|max(?:imum)?(?: of)?)\s*("
    + MONEY
    + ")",
    re.I,
)
MEASURE = r"\d+(?:[.,]\d+)?\s*[-–]?\s*(?:inches|inch|in\b|cm|mm|hours?|hrs?|minutes?|days?|months?|years?|kg|mg|ml|lb[s]?|oz|liters?|litres?|gb|tb|mah|users?|seats?|people|watts?|l\b|g\b|%)"
MEASURE_RE = re.compile(r"\b" + MEASURE, re.I)
# Match a buyer's whole bound before parsing negative preferences such as
# "no leather". Treat a limit as evidence to compare, not an exact value.
LIMIT = re.compile(
    r"\b(?:(?:no|not) (?:more|less|wider|larger|smaller|longer|taller|heavier) than|"
    r"at (?:most|least)|less than|more than|under|below|over|above|up to)\s+"
    + MEASURE
    + r"(?!\w)(?:\.?\s+(?:in (?:diameter|height|width|length|depth)|wide|tall|long|deep|high|thick))?(?!\w)",
    re.I,
)
_DIMENSION = re.compile(
    r"\b(?:dimensions?|diameter|width|length|height|depth|thickness)\b(?=[^\n•|]{0,65}\d)"
    r"|\d+(?:[.,]\d+)?\s*\([HWD]\)",
    re.I,
)


def limit_evidence(label: str, text: str) -> tuple[str, str, str]:
    """Point to a relevant table or unit without inferring fit across variants or axes."""
    amount = MEASURE_RE.search(label)[0]
    unit = re.search(r"[a-z]+|%", amount, re.I)[0].lower()
    length = unit in {"in", "inch", "inches", "cm", "mm"}
    if unit in {"in", "inch", "inches"}:
        suffix = r'(?:inches|inch|in\b|["″])'
    else:
        suffix = re.escape(unit.rstrip("s")) + ("s?" if len(unit) > 1 else "")
    value = re.compile(r"\b\d+(?:[.,]\d+)?[\s–-]*" + suffix + r"(?!\w)", re.I)
    # A compact table may omit units entirely. Keep the original notation
    # visible instead of converting e.g. lid width into a claimed diameter.
    hit = (length and _DIMENSION.search(text)) or value.search(text)
    if not hit:
        return "missing", "No matching measurement found. Verify the limit for this option.", ""
    before, after, quote = context.passage(text, hit)
    # A saved excerpt may begin mid-sentence just before a table heading.
    # Keep the row labels with their values and leave unrelated prose out.
    if before and hit[0].lower() in {"dimension", "dimensions"}:
        quote = clean(hit[0] + after)
    reason = (
        "Check the measured part, unit and selected size before claiming a fit."
        if length
        else "Compare the stated value with this limit for the selected option."
    )
    return "review", reason, quote


AUDIENCE = re.compile(
    r"\b(?:built|made|designed|ideal|intended|best|perfect|great|recommended|suited|tailored|created|useful|especially)\s+for\s+"
    r"(?!everyone\b|anyone\b|all\b|you\b|the best\b|life\b|free\b|every\b)[\w-]+(?:\s+[\w-]+){0,6}"
    r"|\b(?:for|helps)\s+(?:commuters|developers|designers|freelancers|photographers|founders|students|parents|teachers|teams|runners|athletes|small businesses|agencies|startups|professionals|travelers|cyclists)\b",
    re.I,
)
COMPARISON = re.compile(
    r"\b(?:unlike|compared (?:with|to)|instead of|trade[- ]?offs?|alternative to|opposed to|better for|versus|vs\.?|less expensive|more (?:durable|efficient)|not (?:ideal|recommended|designed) for|(?:lighter|quieter|cheaper|faster|longer|smaller|wider|heavier) than|choose .{1,50} if)\b",
    re.I,
)
DETAIL = re.compile(
    r"\b(?:"
    + MEASURE
    + r"|fits?\s+\d|compatible with|supports?\s+\w+|includes?\s+\w+|(?:has|features?)\s+an?\s+(?!(?:better|great|amazing|nice|good|best)\b)[\w-]+\s+[\w-]+|made (?:from|of)|materials?|integrates? with|capacity|unlimited|offline|waterproof|specifications?)",
    re.I,
)
PROOF = re.compile(
    r"\b(?:we (?:tested|measured|surveyed)|(?:lab|field)[ -]test(?:ed|s)?|benchmark(?:ed|s)?|case stud(?:y|ies)|trial results|according to|methodology|test (?:results|report|protocol)|certifi(?:ed|cation)|verified by|independently tested|research by|measured (?:at|by|under)|based on \d+)\b",
    re.I,
)
QUANTITY = re.compile(
    r"\b(?:\d+(?:[.,]\d+)?\s*%|"
    + MEASURE
    + r"|\d+\s*(?:trials|tests|participants|samples|customers|cycles|reviews|runs)\b)",
    re.I,
)
PURCHASE = re.compile(
    r"\b(?:add to (?:cart|bag|basket)|buy now|check ?out|order now|book now|sign up|start (?:your |a )?(?:free )?trial|get a quote|request (?:a )?demo|subscribe|download|try (?:it )?free|join now|get started|contact us)\b",
    re.I,
)
STOCK = re.compile(
    r"\b(?:in stock|out of stock|sold out|pre[- ]?order|backorder|available (?:now|today|for)|ships? (?:within|in|by|from)|\d+ left)\b",
    re.I,
)
TERMS = re.compile(
    r"\b(?:free returns?|returns? (?:within|accepted|allowed|for|up to)|(?:\d+[- ]days?|no) (?:money.back|refunds?|returns?)|final sale|warranty|cancel (?:any ?time|within)|no subscription|no credit card|money.back|refunds? (?:within|for)|no refunds?|non[- ]refundable|cancellation (?:fee|within))\b",
    re.I,
)
DELIVERY = re.compile(
    r"\b(?:free (?:standard )?(?:shipping|delivery)|delivery (?:in|within|from|to)|pick[- ]?up (?:in|at|available)|ships? (?:in|to|within|from|by)|shipping (?:in|to|costs?|within|from)|\d+[-– ](?:\d+ )?business days?)\b",
    re.I,
)
SOFTWARE = re.compile(
    r"\b(?:saas|per (?:seat|user)|software|api access|free trial|web app|macos|integrations?|developer tools|ios app|workflow automation|desktop app)\b",
    re.I,
)


def clip(text: str, match: re.Match, length: int = 155) -> str:
    start = max(0, match.start() - 55)
    stop = min(len(text), max(start + length, match.end() + 22))
    return ("…" if start else "") + text[start:stop].strip() + ("…" if stop < len(text) else "")


def find(pattern, text: str) -> str:
    match = pattern.search(text)
    return clip(text, match) if match else ""


def classify(text: str, data: dict, entities: list[str], count: int) -> str:
    if (
        count
        or data.get("item_id")
        or (STOCK.search(text) and PRICE.search(text))
        or re.search(r"\badd to (cart|basket|bag)\b", text, re.I)
    ):
        return "product"
    if set(entities) & {"softwareapplication", "webapplication", "mobileapplication"} or SOFTWARE.search(
        text
    ):
        return "software"
    if set(entities) & {"localbusiness", "service", "restaurant"} or re.search(
        r"\b(appointment|book now|service area|schedule a|request a quote|reservations?)\b", text, re.I
    ):
        return "service"
    if data.get("draft_price") or (DELIVERY.search(text) and TERMS.search(text)):
        return "product"
    return "website"


def questions(
    name: str, kind: str, text: str, data: dict, diff: str, evidence: str, audience: str
) -> list[dict]:
    """Related buyer questions and where each can be answered on this page."""
    price = find(PRICE, text) or find(
        re.compile(
            r"\b(?:free (?:plan|tier|trial)|request a quote|contact (?:sales|us) for pricing|free to use)\b",
            re.I,
        ),
        text,
    )
    if not price and data.get("price") and data.get("currency"):
        price = clean(f"Offer metadata · {data['price']} {data['currency']}")
    rows = [
        ("Use case", f"Who is {name} designed for?", audience),
        ("Cost", "What will I pay and how often?", price),
        ("Comparison", "When would I choose it over an alternative?", diff),
        ("Evidence", "How can I check the claims?", evidence),
    ]
    if kind == "product":
        rows += [
            (
                "Availability",
                "Can I buy this version now?",
                find(STOCK, text)
                or ("Offer metadata · " + data["availability"] if data.get("availability") else ""),
            ),
            ("Delivery", "How much is shipping or when can I pick it up?", find(DELIVERY, text)),
            ("After purchase", "Can I return it or get a repair?", find(TERMS, text)),
        ]
    elif kind == "software":
        rows += [
            (
                "Compatibility",
                "Which tools and platforms work with it?",
                find(
                    re.compile(
                        r"\b(?:integrates? with|available (?:on|for)|works with|iOS|Windows|macOS|Linux|Android|supports?)\b",
                        re.I,
                    ),
                    text,
                ),
            ),
            (
                "Billing",
                "What happens at renewal or if I cancel?",
                find(TERMS, text)
                or find(re.compile(r"\b(?:billed annually|per month|auto[- ]?renews?)\b", re.I), text),
            ),
        ]
    elif kind == "service":
        rows += [
            (
                "Coverage",
                "Where or when is it available?",
                find(
                    re.compile(
                        r"\b(?:serving|based in|locations?|open (?:daily|from)|(?:am|pm)\s*(?:-|to)|service area|virtual|online appointments)\b",
                        re.I,
                    ),
                    text,
                ),
            ),
            (
                "Terms",
                "Is a deposit required or can I cancel?",
                find(TERMS, text) or find(re.compile(r"\bdeposit\b", re.I), text),
            ),
        ]
    rows.append(("Next step", "How do I get started?", find(PURCHASE, text)))
    return [{"topic": topic, "question": q, "evidence": ev} for topic, q, ev in rows]


def _amount(s: str):
    number = re.search(r"\d+(?:,\d+)*(?:\.\d+)?", s)
    if not number:
        return None
    digits = number[0]
    if "," in digits and not re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", digits):
        return None
    try:
        return Decimal(digits.replace(",", ""))
    except InvalidOperation:
        return None


def _currency(s: str) -> str:
    unit = re.sub(r"[\s\d,.]", "", s).upper()
    return {
        "€": "EUR",
        "£": "GBP",
        "¥": "JPY",
        "EUROS": "EUR",
        "EURO": "EUR",
        "POUND": "GBP",
        "POUNDS": "GBP",
        "DOLLAR": "$",
        "DOLLARS": "$",
    }.get(unit, unit)


def visible_prices(text: str) -> dict:
    values = {}
    for m in PRICE.finditer(text):
        if re.search(
            r"\b(?:tax|sales tax|shipping|delivery|save|fees?|discount|orders over|orders above)\s*(?:[:+]|is|costs?)?\s*$",
            text[max(0, m.start() - 30) : m.start()],
            re.I,
        ):
            continue
        if re.match(
            r"^\s+(?:(?:standard|flat[- ]rate)\s+)?(?:shipping|delivery)(?:\s+(?:fee|charge))?\s*(?:[.,;!]|$)",
            text[m.end() :],
            re.I,
        ):
            continue
        values[_amount(m[0]), _currency(m[0])] = m[0]
        if len(values) >= 12:
            break
    return values


def price_discrepancy(text: str, data: dict) -> str:
    """One displayed amount and one structured offer disagree."""
    if not data.get("price") or not data.get("currency"):
        return ""
    visible = visible_prices(text)
    if len(visible) == 1:
        (amount, unit), label = next(iter(visible.items()))
        if (amount is not None and amount != _amount(data["price"])) or (
            unit != "$" and unit != data["currency"].upper()
        ):
            return f"Visible price · {label}. Offer metadata · {data['price']} {data['currency']}. Verify the selected option and any discount."
    return ""


# Presence of a stock *word* is not evidence that a buyer can order today.
_NOW = re.compile(r"\b(?:in[- ]stock|available (?:now|today)|ready to ship)\b", re.I)
_INVENTORY = re.compile(
    r"\b(?:not (?:currently )?(?:in[- ]stock|available(?: now| today)?)|no longer available|"
    r"out[- ]of[- ]stock|sold[- ]out|currently unavailable|temporarily unavailable|discontinued|"
    r"(?:on )?back[- ]?order(?:ed)?|pre[- ]?orders?|in[- ]stock|available (?:now|today)|ready to ship)\b",
    re.I,
)
_STOCK_VALUES = {
    "instock": "available",
    "availablenow": "available",
    "availabletoday": "available",
    "readytoship": "available",
    "outofstock": "unavailable",
    "soldout": "unavailable",
    "currentlyunavailable": "unavailable",
    "temporarilyunavailable": "unavailable",
    "discontinued": "unavailable",
    "nolongeravailable": "unavailable",
}


def stock_state(text: str, data: dict) -> tuple[str, str]:
    """Compare explicit stock statements without resolving competing variants by guesswork."""
    hits = {}

    def add(value: str, label: str):
        token = re.sub(r"[-_ ]", "", value.rsplit("/", 1)[-1].lower())
        state = _STOCK_VALUES.get(token, "")
        if token.startswith("not"):
            state = "unavailable"
        if token.startswith(("preorder", "presale", "backorder", "onbackorder")):
            state = "later"
        if state:
            hits.setdefault(state, label)

    if availability := data.get("availability"):
        add(availability, f"Offer metadata · {availability}")
    for match in _INVENTORY.finditer(text):
        before, after, line = context.passage(text, match)
        if re.search(r"\b(?:when|if|until|unless|never|not|no longer)\s+$", before, re.I) or re.match(
            r"^\s*(?:\?|(?:only )?(?:for|on|with)\b)", after, re.I
        ):
            hits.setdefault("conditional", line[:145])
        else:
            add(match[0], line[:145])
        if len(hits) > 1:
            break
    if not hits:
        return "missing", "No definite current stock status found."
    quote = " · ".join(hits.values())
    if data.get("ambiguous") or len(hits) > 1 or "conditional" in hits:
        return "review", quote
    return next(iter(hits)), quote


_DELIVERED = re.compile(
    r"\b(?:(?:including|with|after|plus|incl\.?) (?:standard )?(?:shipping|delivery)|"
    r"(?:shipping|delivery) included|delivered|all[- ]in|total (?:cost|price))\b",
    re.I,
)
_SHIPPING_LINE = re.compile(
    r"(?:flat[- ]rate )?(?:shipping|delivery)(?: charge| cost)?\s*(?:is|costs?|:)?\s*(" + MONEY + r")\.?",
    re.I,
)


def _delivered_match(prompt: str, text: str, price: str, cap: Decimal, strict: bool, ambiguous: bool):
    """Only add an explicitly stated, unconditional charge to a single offer."""
    unknown = (
        "review",
        f"Listed price {price}. Confirm shipping, currency, taxes and any fees before comparing the total.",
    )
    if ambiguous:
        return unknown
    lines = [s for s in context.sentences(text) if re.search(r"\b(?:shipping|delivery)\b", s, re.I)]
    if len(lines) != 1:
        return unknown
    if re.fullmatch(r"free (?:standard )?(?:shipping|delivery)\.?", lines[0], re.I):
        charge = Decimal(0)
    elif match := _SHIPPING_LINE.fullmatch(lines[0]):
        if _currency(match[1]) != _currency(price) and {_currency(price), _currency(match[1])} != {
            "USD",
            "$",
        }:
            return unknown
        charge = _amount(match[1])
    else:
        return unknown
    if charge is None:
        return unknown
    subtotal = _amount(price) + charge
    message = f"Item {price} plus shipping {charge} gives {subtotal} {_currency(price)} before taxes and fees. Confirm the checkout total."
    if subtotal > cap or (strict and subtotal == cap):
        return "conflict", message
    if re.search(r"\b(?:all[- ]in|tax(?:es)?|fees?|total|delivered)\b", prompt, re.I):
        return "review", message
    return "found", message


def _price_match(budget: re.Match, text: str, data: dict, prompt: str) -> tuple[str, str]:
    cap = _amount(budget[2])
    symbol = _currency(budget[2])
    values = visible_prices(text)
    if data.get("ambiguous"):
        return "review", "Several offers are present. Verify the selected price, seller and variant."
    if mismatch := price_discrepancy(text, data):
        return "review", mismatch
    if len(values) > 1:
        return "review", "Several prices appear on the page. Check the selected option and billing period."
    if data.get("price") and data.get("currency"):
        if not re.fullmatch(r"\d+(?:\.\d+)?", data["price"]):
            return "review", "Confirm the amount and currency in the offer metadata."
        values = {None: clean(f"{data['price']} {data['currency']}")}
    if not values:
        return "missing", "No item price was found."
    price = next(iter(values.values()))
    for match in PRICE.finditer(text):
        if _amount(match[0]) == _amount(price):
            _, _, snippet = context.passage(text, match)
            if re.search(
                r"\b(?:starting (?:at|from)|as low as|from|first (?:month|year)|introductory|members? only|after rebate|billed annually|per seat|per user)\b",
                snippet,
                re.I,
            ):
                return "review", f"Check the quantity, eligibility and billing terms. {snippet}"
    amount = _amount(price)
    if (
        amount is None
        or cap is None
        or _currency(price) != symbol
        and not (symbol == "$" and _currency(price) == "USD")
    ):
        return "review", f"Confirm the currency and amount shown as {price}."
    strict = budget[1].lower() in {"under", "below", "less than"}
    fits = amount < cap if strict else amount <= cap
    if fits and _DELIVERED.search(prompt):
        return _delivered_match(prompt, text, price, cap, strict, data.get("ambiguous", False))
    return (
        "found" if fits else "conflict"
    ), f"Listed price {price}. Check fees, billing period and the final total separately."


_STOP = set(
    """i me please best top find get recommend show buy my want need help looking that with for from the and under over less than into can would should could which what where how about have does will good priced who our are your like only you their them that has these without within something any out budget must per not use more least fits fit for up there options another first works work compare have product products offer offers there this including much shop choose want costs cost take make needs takes give some also comes around look able prefer comes before price give affordable make""".split()
)


def buyer_needs(prompt: str, text: str, data: dict) -> list[dict]:
    """Link a requirement to a local passage, tracking exclusions and conflicts."""
    rows = []
    rest = prompt
    if budget := BUDGET.search(prompt):
        state, evidence = _price_match(budget, text, data, prompt)
        rows.append({"label": budget[0], "state": state, "evidence": evidence})
        rest = rest.replace(budget[0], " ")
    if request := _NOW.search(rest):
        before = rest[: request.start()]
        if not re.search(r"\b(?:not|isn't|without|out of)\s+$", before, re.I):
            state, detail = stock_state(text, data)
            outcome = {
                "available": "found",
                "unavailable": "conflict",
                "later": "conflict",
            }.get(state, state)
            rows.append({"label": request[0].lower(), "state": outcome, "evidence": detail})
            rest = _NOW.sub(" ", rest)
    # Keep numbers with their units and protect explicit multi-word requirements.
    phrases = re.compile(
        r'["“]([^"”]{2,65})["”]|'
        + LIMIT.pattern
        + r"|(?:\b(?:no|without|free|not)\s+[\w-]+)|(?:\b"
        + MEASURE
        + r")",
        re.I,
    )
    needs = []
    for match in phrases.finditer(rest):
        needs.append(match[1] or match[0])
    rest = phrases.sub(" ", rest)
    needs += [x for x in re.findall(r"[\w]+(?:-[\w]+)*", rest) if len(x) > 2 and x.lower() not in _STOP]
    for need in list(dict.fromkeys(x.lower() for x in needs))[:10]:
        if LIMIT.fullmatch(need):
            state, reason, quote = limit_evidence(need, text)
            rows.append(
                {
                    "label": need,
                    "state": state,
                    "evidence": clean(reason + " " + quote),
                    "quote": quote,
                    "reason": reason,
                }
            )
            continue
        chunks = re.findall(r"\d+(?:\.\d+)?|[^\W\d]+|%", need)
        if not chunks:
            continue
        pattern = r"[\s\-–]*".join(
            r"(?:inches|inch|in|[\"″])" if p in {"in", "inches", "inch"} else re.escape(p) for p in chunks
        )
        if need.isalpha() and len(need) >= 4 and not need.endswith("s"):
            pattern += "s?"
        candidate = re.compile(r"(?<!\w)" + pattern + r"(?!\w)", re.I)
        state, reason, quote = context.constraint(need, candidate, text, data.get("title", ""))
        if state in {"found", "conflict"} and data.get("ambiguous"):
            state, reason = "review", "Several offers are present. Check this variant."
        evidence = clean(reason + " " + quote)
        rows.append({"label": need, "state": state, "evidence": evidence, "quote": quote, "reason": reason})
    return rows
