"""Bounded catalog readers. Keep physical line numbers for correcting a file in the editor."""

from __future__ import annotations

import csv
import io
import json
import re

from .feed import ALIASES, AXES

BOOLEANS = {
    "is_eligible_search",
    "enable_search",
    "listing_has_variations",
    "accepts_returns",
    "accepts_exchanges",
    "is_digital",
    "is_ads_eligible",
    "is_eligible_ads",
    "is_eligible_checkout",
    "enable_checkout",
}
INTEGERS = {"review_count", "store_review_count", "return_deadline_in_days", "return_window"}
MAX_ROW = 60_000


def _distinct(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Repeated JSON key. Keep a single value for each field.")
        result[key] = value
    return result


def _cell(key, raw):
    value = raw.strip()
    if key in BOOLEANS:
        if value not in {"true", "false"}:
            raise ValueError(f"Use lowercase true or false for {key}.")
        return value == "true"
    if key in INTEGERS:
        if not re.fullmatch("[0-9]{1,16}", value):
            raise ValueError(f"Use a whole number for {key}.")
        return int(value)
    if key in {"dimensions", "variant_dict", "ads_metadata"} or (
        key in {"additional_image_urls", "target_countries"} and value.startswith("[")
    ):
        return json.loads(value, object_pairs_hook=_distinct)
    if key == "target_countries":
        return [part.strip() for part in value.split(",")]
    return value


def file_format(content):
    start = content.lstrip("\ufeff \r\n\t").split("\n", 1)[0]
    if start.startswith(("{", "[")):
        return "JSONL"
    if "\t" in start:
        return "TSV"
    if "," in start:
        return "CSV"
    return "JSONL"


def _delimited(content, kind):
    reader = csv.reader(
        io.StringIO(content, newline=""), delimiter="," if kind == "CSV" else "\t", strict=True
    )
    header = None
    try:
        while True:
            number = reader.line_num + 1
            values = next(reader, None)
            if values is None:
                break
            if not values or (len(values) == 1 and not values[0].strip()):
                continue
            if header is None:
                header = [s.strip() for s in values]
                if (
                    len(header) > 120
                    or any(not h or len(h) > 100 for h in header)
                    or len(set(header)) != len(header)
                ):
                    raise ValueError("Use one header row with distinct field names, up to 120 columns.")
                continue
            if len(values) != len(header):
                yield (
                    number,
                    None,
                    "The number of cells does not match the header. Check delimiters and quotes.",
                )
                continue
            if sum(map(len, values)) > MAX_ROW:
                yield number, None, "This record exceeds the local row size limit."
                continue
            try:
                raw = {
                    key: _cell(key, value) for key, value in zip(header, values, strict=True) if value.strip()
                }
            except (ValueError, RecursionError) as exc:
                yield (
                    number,
                    None,
                    str(exc)[:150]
                    if isinstance(exc, ValueError) and not isinstance(exc, json.JSONDecodeError)
                    else "Check the JSON inside the quoted cell.",
                )
                continue
            yield number, raw, ""
    except csv.Error as exc:
        raise ValueError(f"Check {kind} quoting and field length near line {reader.line_num}.") from exc


def records(content, kind):
    content = content.removeprefix("\ufeff")
    if kind != "JSONL":
        yield from _delimited(content, kind)
        return
    for number, line in enumerate(content.split("\n"), 1):
        if not line.strip():
            continue
        if len(line) > MAX_ROW:
            yield number, None, "This line is too long. Use one item per line."
            continue
        try:
            yield number, json.loads(line, object_pairs_hook=_distinct), ""
        except (ValueError, TypeError, RecursionError) as exc:
            yield (
                number,
                None,
                (
                    str(exc)
                    if str(exc).startswith("Repeated JSON")
                    else "Use one complete JSON object per line."
                ),
            )


def conversion_notes(raw):
    for target, names in ALIASES.items():
        used = [name for name in names if raw.get(name) is not None]
        if len(used) > 1:
            yield target, f"Multiple field names supplied. Used {used[0]} for {target}. Confirm this value."
    if raw.get("dimensions") is not None and any(raw.get(k) is not None for k in AXES):
        yield "dimensions", "Structured dimensions take priority. Separate axes were omitted."
    if "variant_dict" in raw and any(k.lower().startswith("custom_variant") for k in raw):
        yield "variant_dict", "Kept the explicit variant map in preference to legacy option pairs."
