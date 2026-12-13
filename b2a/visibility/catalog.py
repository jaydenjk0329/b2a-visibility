"""Check the supported direct-merchant discovery fields across multiple variants.

A catalog preview is transient. It never replaces a saved row or writes to a merchant.
"""

from __future__ import annotations

import json
import re
from decimal import Decimal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .feed import FeedRow

LIMIT = 2_000_000
MAX_ITEMS = 500


class CatalogInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(min_length=1, max_length=LIMIT)

    @field_validator("content")
    @classmethod
    def bounded(cls, value):
        if len(value.encode()) > LIMIT:
            raise ValueError("Use a JSONL file up to 2 MB.")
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
    price = data.get("price", "")
    currency = data.get("currency", "").upper()
    if currency and currency != "USD":
        warn("price", f"The audited offer uses {currency}. Confirm the US listing separately.")
    elif (
        currency == "USD"
        and re.fullmatch(r"\d{1,40}(?:\.\d{1,15})?", price)
        and Decimal(price) != Decimal(row["price"].split()[0])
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
    return issues


def _distinct(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("Repeated JSON key. Keep a single value for each field.")
        result[k] = v
    return result


def check(report: dict, body: CatalogInput) -> dict:
    issues = []

    def issue(number, field, message, level="error"):
        issues.append({"row": number, "field": field, "message": message, "level": level})

    rows = []
    items = {}
    identifiers = {}
    groups = {}
    choices = {}
    sellers = set()
    checked = matched = 0
    for n, line in enumerate(body.content.lstrip("\ufeff").split("\n"), 1):
        if not line.strip():
            continue
        checked += 1
        if checked > MAX_ITEMS:
            raise ValueError("Check up to 500 items per file.")
        if len(line) > 60_000:
            issue(n, "row", "This line is too long. Use one item per line.")
            continue
        try:
            raw = json.loads(line, object_pairs_hook=_distinct)
            item = FeedRow.model_validate(raw)
        except ValidationError as e:
            for error in e.errors(include_input=False)[:6]:
                field = ".".join(map(str, error["loc"]))[:100] or "row"
                message = error["msg"].removeprefix("Value error, ")
                if error["type"] == "extra_forbidden":
                    message = (
                        "This field falls outside the supported direct-seller format. Check before exporting."
                    )
                issue(n, field, message[:350])
            continue
        except (ValueError, TypeError, RecursionError) as e:
            text = (
                "Repeated JSON key. Keep a single value for each field."
                if str(e).startswith("Repeated JSON")
                else "Use one complete JSON object per line."
            )
            issue(n, "row", text)
            continue
        row = item.row()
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
        if item.availability == "unknown":
            issue(n, "availability", "Check inventory before distributing this listing.", "warning")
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
            for note in discrepancies(report, row):
                issue(n, note["field"], note["message"], "warning")
    for group, (n, _, _) in groups.items():
        if group in items:
            issue(n, "group_id", f"Parent ID is also an item ID on line {items[group]}. Keep them distinct.")
    if len(sellers) > 1:
        issue(
            None,
            "seller_name",
            "Multiple sellers detected. Verify this is a single direct-merchant feed.",
            "warning",
        )
    errors = sum(i["level"] == "error" for i in issues)
    ordered = sorted(issues, key=lambda i: (i["level"] != "error", i["row"] or 0))
    return {
        "checked": checked,
        "matched": matched,
        "groups": len(groups),
        "errors": errors,
        "warnings": len(issues) - errors,
        "issues": ordered[:100],
        "rows": [] if errors else rows,
    }
