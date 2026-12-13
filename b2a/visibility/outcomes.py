"""Owner-supplied period totals. No account connection, telemetry or attribution inference."""

from __future__ import annotations

import csv
import io
import re
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    field_validator,
    model_validator,
)

from . import geo, network

LIMIT = 2_000_000
MAX_ROWS = 1_000
MAX_COUNT = 1_000_000_000_000
BANDS = ("0–20%", "20–40%", "40–60%", "60–80%", "80–100%")
Count = Annotated[int, Field(ge=0, le=MAX_COUNT, strict=True)]
MISSING = {"", "n/a", "~", "−", "—", "–", "-"}
COLUMNS = {
    "top pages": "page",
    "page": "page",
    "landing page": "page",
    "url": "page",
    "source": "source",
    "session source": "source",
    "sessions": "sessions",
    "converted sessions": "converted",
    "clicks": "clicks",
    "impressions": "impressions",
    "topic": "topic",
    "query group": "topic",
    "impression share": "band",
}
FIELDS = ("clicks", "impressions", "sessions", "converted", "band")


def _band(value: str) -> str:
    # Preserve the reported interval. A midpoint would imply unwarranted precision.
    if value.strip().casefold() in MISSING:
        return ""
    token = re.sub(r"\s|%", "", value).replace("-", "–")
    if token + "%" not in BANDS:
        raise ValueError("Use a reported 20-point range such as 20–40%, or leave it unknown.")
    return token + "%"


class Entry(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: Literal["google_ai", "google_web", "referral", "topic"]
    start: date
    end: date
    context: str = Field("", max_length=120)
    source: str = Field("", max_length=100)
    goal: str = Field("", max_length=110)
    topic: str = Field("", max_length=180)
    clicks: Count | None = None
    impressions: Count | None = None
    sessions: Count | None = None
    converted: Count | None = None
    band: str = ""
    table: Annotated[str, StringConstraints(strip_whitespace=False, max_length=LIMIT)] = ""

    @field_validator("start", "end", mode="before")
    @classmethod
    def calendar_date(cls, value):
        if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            return value
        raise ValueError("Use dates in YYYY-MM-DD format.")

    @field_validator("band")
    @classmethod
    def validate_band(cls, value):
        return _band(value)

    @model_validator(mode="after")
    def validate_entry(self):
        if self.end < self.start or self.end > (datetime.now(UTC) + timedelta(hours=14)).date():
            raise ValueError("Use an ordered date range ending today or earlier.")
        if self.kind == "topic" and not self.topic:
            raise ValueError("Enter the reported query group.")
        if self.kind != "topic" and (self.topic or self.band):
            raise ValueError("Use a property topic for query groups or impression share.")
        if self.kind == "referral" and not self.source:
            raise ValueError("Specify the referring source or channel.")
        if self.kind != "referral" and (self.source or self.goal):
            raise ValueError("Only referral results have a referring source and a conversion goal.")
        if self.table:
            if len(self.table.encode("utf-8")) > LIMIT or "\x00" in self.table:
                raise ValueError("Use a UTF-8 CSV or TSV up to 2 MB.")
            if self.band or any(getattr(self, k) is not None for k in FIELDS[:-1]):
                raise ValueError("Choose either file input or manual counts for this observation.")
            return self
        if self.kind == "referral":
            if self.sessions is None or self.impressions is not None or self.clicks is not None:
                raise ValueError("Record sessions for referrals. Keep search totals separate.")
            if self.converted is not None:
                if not self.goal:
                    raise ValueError("Name the goal used to count converted sessions.")
                if self.converted > self.sessions:
                    raise ValueError("Count each converting session once. The count cannot exceed sessions.")
        else:
            if self.sessions is not None or self.converted is not None:
                raise ValueError("Sessions belong to a separate referral record.")
            if self.kind == "topic":
                if self.clicks is not None or (self.impressions is None and not self.band):
                    raise ValueError("Record impressions, a share range or both for this query group.")
            elif self.clicks is None or self.impressions is None:
                raise ValueError("Enter both clicks and impressions for this page.")
            elif self.clicks and not self.impressions:
                raise ValueError("Verify the source. Clicks were reported without impressions.")
        return self


class Save(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entry: Entry
    preview: str = Field(pattern=r"^[a-f0-9]{24}$")


def _number(raw: str, column: str):
    value = raw.strip()
    if value.casefold() in MISSING:
        return None
    if len(value) > 22 or not re.fullmatch(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)", value):
        raise ValueError(f"Check {column}. Use nonnegative whole counts.")
    return int(value.replace(",", ""))


def _read_table(item: Entry, url: str) -> tuple[Entry, int]:
    data = item.table.removeprefix("\ufeff")
    first = data.split("\n", 1)[0]
    reader = csv.reader(io.StringIO(data, newline=""), delimiter="\t" if "\t" in first else ",", strict=True)
    wanted = {"topic"} if item.kind == "topic" else {"page"}
    if item.kind == "referral":
        wanted.update(("sessions", "source"))
    elif item.kind != "topic":
        wanted.update(("clicks", "impressions"))
    match = None
    rows = 0
    try:
        header = next(reader, [])
        labels = [" ".join(name.replace("_", " ").casefold().split()) for name in header]
        fields = [COLUMNS.get(k) for k in labels]
        if not header or len(header) > 40 or any(f and fields.count(f) > 1 for f in fields):
            raise ValueError("Use one header row and a single column for each measure.")
        missing = sorted(wanted - set(fields))
        if missing:
            raise ValueError(
                "Missing columns · " + ", ".join(missing) + ". Use one aggregate row per page or query group."
            )
        if any("date" in k.split() for k in labels):
            raise ValueError("Select a single reporting period and use a totals table without dates.")
        # A row broken out by device, page, source or query could be only a
        # fraction of the intended total even when it is the sole match.
        accepted = wanted | ({"impressions", "band"} if item.kind == "topic" else set())
        if item.kind == "referral":
            accepted.add("converted")
        if any(f and f not in accepted for f in fields) or set(labels) & {
            "device",
            "devices",
            "country",
            "countries",
            "search appearance",
            "query",
            "top queries",
            "queries",
        }:
            raise ValueError("Use period totals without extra breakdowns. Record filters in the form.")
        for row in reader:
            if not any(v.strip() for v in row):
                continue
            rows += 1
            if rows > MAX_ROWS:
                raise ValueError("Select at most 1,000 rows for the chosen period.")
            if len(row) != len(header):
                raise ValueError(f"Check the number of columns near line {reader.line_num}.")
            values = {f: v.strip() for f, v in zip(fields, row) if f}
            if item.kind == "topic":
                if values["topic"].casefold() != item.topic.casefold():
                    continue
            else:
                try:
                    page = network.normalize_url(values["page"], auto_scheme=False)
                except network.InvalidURL:
                    continue
                if "#" in values["page"] or page != url:
                    continue
                if item.kind == "referral" and values["source"].casefold() != item.source.casefold():
                    continue
            if match is not None:
                raise ValueError("Multiple rows match. Use one total for the exact page, source and segment.")
            match = values
    except csv.Error as exc:
        raise ValueError("The file has malformed fields. Check quotes and separators.") from exc

    if match is None:
        raise ValueError(
            "No matching row. Check the exact query group, or the complete audited URL and source."
        )
    attrs = item.model_dump(mode="json", exclude={"table"})
    if item.kind == "referral":
        keys = ("sessions", "converted")
    elif item.kind == "topic":
        keys = ("impressions",)
        attrs["band"] = _band(match.get("band", ""))
    else:
        keys = ("impressions", "clicks")
    for k in keys:
        attrs[k] = _number(match.get(k, ""), k)
    try:
        return Entry(**attrs), rows - 1
    except ValidationError as exc:
        raise ValueError(
            "Verify the selected counts. " + str(exc.errors()[0]["msg"]).removeprefix("Value error, ")
        ) from exc


def preview(report: dict, entry: Entry) -> dict:
    if not report.get("url") or not report.get("domain"):
        raise ValueError("Use a public URL to record outcomes for a page or its property.")
    values, skipped = _read_table(entry, report["url"]) if entry.table else (entry, 0)
    # Do not retain unrelated rows, file contents, filenames, visitor IDs or credentials.
    row = values.model_dump(mode="json", exclude={"table"})
    target = report["domain"] if entry.kind == "topic" else report["url"]
    dimensions = [getattr(values, f).casefold() for f in ("kind", "context", "source", "goal", "topic")]
    series = geo.key([target, *dimensions])
    row.update(
        series=series,
        target=target,
        days=(values.end - values.start).days + 1,
        method="table" if entry.table else "manual",
    )
    for old in report.get("outcomes", []):
        if (old["series"], old["start"], old["end"]) == (series, row["start"], row["end"]):
            raise ValueError(
                "This period is already saved for these filters. Check the existing result before replacing it."
            )
    notes = []
    if values.kind in ("google_ai", "google_web"):
        if not values.impressions:
            notes.append("Click-through rate is unknown when no impressions are reported.")
        elif values.clicks > values.impressions:
            notes.append("There are more clicks than impressions. Recheck the filters and definitions.")
        if entry.table and (not values.impressions or not values.clicks):
            notes.append(
                "A Search Console export may represent unavailable data as zero. Check the original report."
            )
    if values.kind == "referral" and values.converted is None:
        notes.append("No converted-session count was supplied. The conversion rate stays unknown.")
    if values.kind == "topic":
        notes.append(
            "This is a property-level query group. It cannot establish that the audited page was cited."
        )
    return {"row": row, "skipped": skipped, "notes": notes, "preview": geo.key((report["id"], row, skipped))}


def save(report: dict, body: Save) -> dict:
    item = preview(report, body.entry)
    if item["preview"] != body.preview:
        raise ValueError("The reviewed row changed. Preview this period again.")
    stamp = datetime.now(UTC).isoformat()
    row = {
        **item["row"],
        "created_at": stamp,
        "id": geo.key([item["preview"], stamp]),
        "notes": item["notes"],
    }
    observations = report.setdefault("outcomes", [])
    observations.append(row)
    observations.sort(key=lambda x: (x["end"], x["start"], x["created_at"]), reverse=True)
    return row


def remove(report: dict, observation_id: str):
    report["outcomes"] = [r for r in report.get("outcomes", []) if r["id"] != observation_id]
