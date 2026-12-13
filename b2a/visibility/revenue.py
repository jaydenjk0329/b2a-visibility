"""First-party export of orders with a recorded AI session source and landing page.

Only save aggregated integer amounts and audit-scoped digests for deduplication.
Neither an answer citation nor a campaign parameter is evidence of an order.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta
from urllib.parse import urlsplit
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from . import geo, network

LIMIT = 2_000_000
MAX_ROWS = 5000
# Support currencies with two minor decimal places. Never convert between them.
CURRENCIES = (
    "USD",
    "CAD",
    "EUR",
    "GBP",
    "AUD",
    "NZD",
    "CHF",
    "INR",
    "BRL",
    "MXN",
    "SGD",
    "HKD",
    "SEK",
    "NOK",
    "DKK",
)
SOURCES = {
    "chatgpt.com": "ChatGPT",
    "chat.openai.com": "ChatGPT",
    "perplexity.ai": "Perplexity",
    "gemini.google.com": "Gemini",
    "claude.ai": "Claude",
}
HEADERS = {
    "order id": "id",
    "order key": "id",
    "transaction id": "id",
    "date": "date",
    "order date": "date",
    "landing page": "page",
    "landing url": "page",
    "session source": "source",
    "referrer": "source",
    "source": "source",
    "gross": "gross",
    "gross revenue": "gross",
    "revenue": "gross",
    "refunds": "refunds",
    "refund": "refunds",
    "currency": "currency",
}


class File(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: date
    end: date
    currency: str
    table: str = Field(min_length=1, max_length=LIMIT)

    @field_validator("start", "end", mode="before")
    @classmethod
    def date_input(cls, value):
        if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError("Use dates in YYYY-MM-DD format.")
        return value

    @model_validator(mode="after")
    def valid(self):
        if (
            not 0 <= (self.end - self.start).days <= 365
            or self.end > (datetime.now(UTC) + timedelta(hours=14)).date()
        ):
            raise ValueError("Choose up to 366 days ending today or earlier.")
        if self.currency not in CURRENCIES:
            raise ValueError("Select one supported currency for this import.")
        if len(self.table.encode("utf-8")) > LIMIT or "\x00" in self.table:
            raise ValueError("Choose a CSV or TSV up to 2 MB.")
        return self


class Save(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entry: File
    preview: str = Field(pattern=r"^[a-f0-9]{24}$")
    replace: str = ""


def source(value: str) -> str | None:
    if not value.isascii():
        return None
    raw = value.strip().lower()
    for label in set(SOURCES.values()):
        if raw == label.lower():
            return label
    try:
        host = urlsplit(network.normalize_url(raw)).hostname
    except network.InvalidURL:
        return None
    return SOURCES.get((host or "").removeprefix("www."))


def _money(value: str, line: int) -> int:
    if not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,2})?", value):
        raise ValueError(f"Check the amount on line {line}. Use a nonnegative decimal such as 89.50.")
    whole, _, fraction = value.partition(".")
    return 100 * int(whole) + int(fraction.ljust(2, "0"))


def _parse(entry: File, report: dict) -> tuple[dict, dict]:
    table = entry.table.removeprefix("\ufeff")
    reader = csv.reader(
        io.StringIO(table, newline=""),
        delimiter="\t" if "\t" in table.split("\n", 1)[0] else ",",
        strict=True,
    )
    columns = [HEADERS.get(" ".join(k.replace("_", " ").lower().split())) for k in next(reader, [])]
    if len(columns) != len(set(HEADERS.values())) or set(columns) != set(HEADERS.values()):
        raise ValueError(
            "Use only the seven template columns. Remove names, emails and other customer details."
        )
    target = geo.document_key(report["url"])
    orders = {}
    skipped = Counter()
    total = 0
    for row in reader:
        if not any(v.strip() for v in row):
            continue
        total += 1
        if total > MAX_ROWS:
            raise ValueError("Import up to 5,000 rows per period.")
        if len(row) != len(columns):
            raise ValueError(f"Check the number of fields near line {reader.line_num}.")
        values = dict(zip(columns, (x.strip() for x in row)))
        try:
            paid = date.fromisoformat(values["date"])
            if paid.isoformat() != values["date"]:
                raise ValueError
        except ValueError as exc:
            raise ValueError(f"Use YYYY-MM-DD for the order date on line {reader.line_num}.") from exc
        if not entry.start <= paid <= entry.end:
            skipped["outside"] += 1
            continue
        provider = source(values["source"])
        if not provider:
            skipped["source"] += 1
            continue
        try:
            landing = network.normalize_url(values["page"], auto_scheme=False)
        except network.InvalidURL:
            skipped["page"] += 1
            continue
        if geo.document_key(landing) != target:
            skipped["page"] += 1
            continue
        if values["currency"].upper() != entry.currency:
            skipped["currency"] += 1
            continue
        if not re.fullmatch(r"[A-Za-z0-9#_.:-]{1,128}", values["id"]):
            raise ValueError(f"Use an opaque order key without customer details on line {reader.line_num}.")
        token = hashlib.sha256((report["id"] + "\0" + values["id"]).encode()).hexdigest()
        gross = _money(values["gross"], reader.line_num)
        refunded = _money(values["refunds"], reader.line_num)
        if refunded > gross:
            raise ValueError(f"Refunds exceed the order amount on line {reader.line_num}. Check the export.")
        item = (paid.isoformat(), provider, gross, refunded)
        if token in orders:
            if orders[token] != item:
                raise ValueError(
                    f"The same order has conflicting totals, dates or sources near line {reader.line_num}."
                )
            skipped["duplicate"] += 1
            continue
        orders[token] = item
    if not orders:
        raise ValueError(
            "No matching AI referrals. Check the date, currency, landing page and session source. No zero revenue was assumed."
        )
    return orders, dict(skipped)


def _prepare(report: dict, entry: File) -> tuple[dict, list[str]]:
    if not report.get("url"):
        raise ValueError("Choose a published page to attribute order revenue.")
    try:
        orders, skipped = _parse(entry, report)
    except csv.Error as exc:
        raise ValueError("Check the file’s separators and quotation marks.") from exc
    start, end = entry.start.isoformat(), entry.end.isoformat()
    previous = None
    for row in report.get("revenue", []):
        if row["currency"] != entry.currency or row["end"] < start or row["start"] > end:
            continue
        if row["start"] == start and row["end"] == end:
            previous = row
        else:
            raise ValueError(
                "Use a non-overlapping period or replace an existing period with exactly the same dates."
            )
    ids = sorted(orders)
    for batch, existing in report.get("_order_keys", {}).items():
        if previous and previous["id"] == batch:
            continue
        if set(existing).intersection(ids):
            raise ValueError(
                "An order is already included in another saved period. Check the dates and currency."
            )
    by_day = defaultdict(Counter)
    totals = Counter()
    for day, provider, gross, refunds in orders.values():
        for item in (by_day[day, provider], totals):
            item.update(orders=1, gross=gross, refunds=refunds, net=gross - refunds)
    daily = [
        {"date": day, "provider": provider, **counts} for (day, provider), counts in sorted(by_day.items())
    ]
    row = {"start": start, "end": end, "currency": entry.currency, "daily": daily, **totals}
    proof = geo.key([report["id"], row, skipped, ids, previous and previous["id"]])
    return {"row": row, "skipped": skipped, "previous": previous, "preview": proof}, ids


def preview(report: dict, entry: File) -> dict:
    return _prepare(report, entry)[0]


def save(report: dict, body: Save):
    preview, keys = _prepare(report, body.entry)
    previous = preview["previous"]
    if body.preview != preview["preview"] or body.replace != (previous["id"] if previous else ""):
        raise ValueError("The order selection changed. Preview this import again before saving.")
    if previous:
        remove(report, previous["id"])
    uid = uuid4().hex
    report.setdefault("_order_keys", {})[uid] = keys
    report.setdefault("revenue", []).append(
        {**preview["row"], "id": uid, "created_at": datetime.now(UTC).isoformat()}
    )
    report["revenue"].sort(key=lambda r: (r["end"], r["currency"]), reverse=True)


def remove(report: dict, batch: str):
    report["revenue"] = [r for r in report.get("revenue", []) if r["id"] != batch]
    report.get("_order_keys", {}).pop(batch, None)
