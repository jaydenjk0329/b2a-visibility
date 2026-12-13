"""Check product rows and cross-item constraints before a merchant exports a file.

A catalog preview is transient. It never replaces a saved row or writes to a merchant.
"""

from __future__ import annotations

import re
from decimal import Decimal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .feed import SETUP_FIELDS, FeedRow
from .feed_files import conversion_notes, file_format, records

LIMIT = 2_000_000
MAX_ITEMS = 500


class CatalogInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(min_length=1, max_length=LIMIT)

    @field_validator("content")
    @classmethod
    def bounded(cls, value):
        if len(value.encode()) > LIMIT:
            raise ValueError("Use a JSONL, CSV or TSV file up to 2 MB.")
        if not value.strip():
            raise ValueError("Add at least one row.")
        return value


def _listing(url):
    parsed = urlsplit(url)
    return parsed.netloc.lower().removeprefix("www."), parsed.path.rstrip("/"), parsed.query


def discrepancies(report: dict, row: dict) -> list[dict]:
    """Warn, never autocorrect, when the saved observation may refer to another offer."""
    data = report["data"]
    issues = []

    def warn(field, text):
        issues.append({"field": field, "message": text})

    if report["url"] and _listing(report["url"]) != _listing(row["url"]):
        warn("url", "The public URL differs from this audit. Confirm it opens the selected variant.")
    for field, label in (
        ("item_id", "Item ID"),
        ("gtin", "GTIN"),
        ("mpn", "Part number"),
        ("brand", "Brand"),
        ("seller_name", "Seller"),
    ):
        value = data.get(field)
        if value and row.get(field):
            match = (
                value.casefold() == row[field].casefold()
                if field in ("brand", "seller_name")
                else value == row[field]
            )
            if not match:
                warn(
                    field,
                    f"{label} differs from the page value “{value[:200]}”. Check the selected seller and variant.",
                )
    current = row.get("sale_price") or row["price"]
    price = data.get("price", "")
    currency = data.get("currency", "").upper()
    if currency and currency != "USD":
        warn("price", f"The audited offer uses {currency}. Confirm the US listing separately.")
    elif (
        currency == "USD"
        and re.fullmatch(r"\d{1,40}(?:\.\d{1,15})?", price)
        and Decimal(price) != Decimal(current.split()[0])
    ):
        warn("price", f"The audit found {price} USD. Confirm any changes, discounts and variant pricing.")

    def stock(raw):
        return re.sub("[ _-]", "", raw.rsplit("/", 1)[-1].lower())

    availability = stock(data.get("availability", ""))
    if availability and availability != stock(row["availability"]):
        warn(
            "availability",
            f"Availability differs from the page value “{data['availability'][:140]}”. Confirm stock.",
        )
    if row.get("is_eligible_search") is False:
        warn(
            "is_eligible_search",
            "Search is explicitly disabled on this item. It is also ineligible for checkout.",
        )
    if len(row.get("title", "")) > 150:
        warn("title", "The title exceeds the suggested 150 characters. Keep the selected variant clear.")
    if configured := sorted(SETUP_FIELDS.intersection(row)):
        warn(
            "setup",
            "Confirm account support before using these fields. "
            + ", ".join(configured)
            + ". Validation does not activate any integration.",
        )
    if row.get("shipping_price") is not None:
        warn(
            "shipping_price",
            "Confirm that your feed is configured to display this charge. A charge alone cannot establish delivery time or checkout total.",
        )
    if row.get("availability") == "unknown":
        warn("availability", "Check inventory before distributing this listing.")
    return issues


def check(report: dict, body: CatalogInput) -> dict:
    issues = []

    def issue(number, field, message, level="error"):
        issues.append({"row": number, "field": field, "message": message, "level": level})

    rows = []
    items = {}
    offers = {}
    identifiers = {}
    groups = {}
    choices = {}
    sellers = set()
    checked = matched = 0
    kind = file_format(body.content)
    for n, raw, parse_error in records(body.content, kind):
        checked += 1
        if checked > MAX_ITEMS:
            raise ValueError("Check up to 500 items per file.")
        if parse_error:
            issue(n, "row", parse_error)
            continue
        try:
            item = FeedRow.model_validate(raw)
        except ValidationError as e:
            for error in e.errors(include_input=False)[:6]:
                field = ".".join(map(str, error["loc"]))[:100] or "row"
                message = error["msg"].removeprefix("Value error, ")
                if error["type"] == "extra_forbidden":
                    message = "This field isn’t recognized in the supported product schema. Check its spelling and format."
                issue(n, field, message[:350])
            continue
        row = item.row()
        for name, message in conversion_notes(raw):
            issue(n, name, message, "warning")
        if item.offer_id:
            if item.offer_id in offers:
                issue(
                    n,
                    "offer_id",
                    f"Offer ID was used on line {offers[item.offer_id]}. Use a stable unique ID.",
                )
            else:
                offers[item.offer_id] = n
        rows.append(row)
        if item.item_id in items:
            issue(
                n,
                "item_id",
                f"Already used on line {items[item.item_id]}. Give each item or variant a unique stable ID.",
            )
        else:
            items[item.item_id] = n
        sellers.add(item.seller_name.casefold())
        for field, marker in (
            ("gtin", item.gtin and item.gtin.zfill(14)),
            ("mpn", item.mpn and (item.brand.casefold(), item.mpn)),
        ):
            if not marker:
                continue
            key = field, marker
            if key in identifiers:
                issue(
                    n,
                    field,
                    f"Also used on line {identifiers[key]}. Confirm these are the same trade item.",
                    "warning",
                )
            else:
                identifiers[key] = n
        if group := item.group_id:
            keys = tuple(sorted(item.variant_dict))
            if group not in groups:
                groups[group] = (n, keys, item.brand.casefold())
            first, expected, brand = groups[group]
            if keys != expected:
                issue(n, "variant_dict", f"Use the same option names as line {first} for this group.")
            if brand != item.brand.casefold():
                issue(n, "brand", f"The parent listing on line {first} uses another brand.", "warning")
            choice = group, tuple(sorted(item.variant_dict.items()))
            if choice in choices:
                issue(
                    n,
                    "variant_dict",
                    f"Same option selection as line {choices[choice]}. Use one row per variant.",
                )
            else:
                choices[choice] = n
        if (report["url"] and _listing(report["url"]) == _listing(item.url)) or (
            report["data"].get("item_id") and report["data"]["item_id"] == item.item_id
        ):
            matched += 1
            snapshot = report
        else:
            snapshot = {"url": "", "data": {}}
        for note in discrepancies(snapshot, row):
            issue(n, note["field"], note["message"], "warning")
    if not checked:
        raise ValueError("Include at least one item after the header.")
    for group, (n, _, _) in groups.items():
        if group in items:
            issue(n, "group_id", f"Parent ID is also an item ID on line {items[group]}. Keep them distinct.")
    if len(sellers) > 1:
        issue(
            None,
            "seller_name",
            "Multiple sellers detected. Verify marketplace details and the seller attached to each offer.",
            "warning",
        )
    errors = sum(i["level"] == "error" for i in issues)
    ordered = sorted(issues, key=lambda i: (i["level"] != "error", i["row"] or 0))
    return {
        "format": kind,
        "checked": checked,
        "matched": matched,
        "groups": len(groups),
        "errors": errors,
        "warnings": len(issues) - errors,
        "issues": ordered[:100],
        "rows": [] if errors else rows,
    }
