"""Compare brand appearances against independent, owner-supplied search demand.

The observations remain conditional on the chosen brand list, questions and
model. This is a descriptive calculation, not a test for discrimination.
"""

from __future__ import annotations

import math
import random
import re
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from . import geo
from .answers import Name

Volume = Annotated[int, Field(strict=True, ge=0, le=10**12)]
DRAWS = 1000


class Reference(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    market: str = Field(min_length=1, max_length=100)
    sector: str = Field(min_length=1, max_length=100)
    source: str = Field(min_length=1, max_length=160)
    start: date
    end: date
    volumes: dict[Name, Volume | None] = Field(min_length=2, max_length=6)

    @field_validator("start", "end", mode="before")
    @classmethod
    def calendar_date(cls, value):
        if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            return value
        raise ValueError("Use dates in YYYY-MM-DD format.")

    @model_validator(mode="after")
    def validate_reference(self):
        if self.end < self.start or self.end > (datetime.now(UTC) + timedelta(hours=14)).date():
            raise ValueError("Use ordered dates ending today or earlier.")
        if len({n.casefold() for n in self.volumes}) != len(self.volumes):
            raise ValueError("Include each name once.")
        if sum(v is not None for v in self.volumes.values()) < 2:
            raise ValueError("Enter independent monthly search volumes for at least two tracked names.")
        return self


class Save(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prior: str = Field("", pattern=r"^(?:[0-9a-f]{24})?$")
    reference: Reference


def scope(brand: str, peers, context: str) -> str:
    """Reuse demand only for the same brand, competitors and collection context."""
    return geo.key([brand.casefold(), sorted(p.casefold() for p in peers), context])


def replace(report: dict, group: dict, body: Save) -> None:
    key = group["demand_scope"]
    existing = report.get("demand", {}).get(key)
    if (existing or {}).get("id", "") != body.prior:
        raise ValueError("Search demand has changed. Refresh before replacing these figures.")
    names = {b["name"].casefold() for b in group["names"]}
    if names != {k.casefold() for k in body.reference.volumes}:
        raise ValueError("Use this group's exact tracked names. Leave unavailable volumes empty.")
    record = body.reference.model_dump(mode="json")
    report.setdefault("demand", {})[key] = {**record, "id": geo.key(record)}


def remove(report: dict, key: str, record_id: str) -> None:
    if report.get("demand", {}).get(key, {}).get("id") != record_id:
        raise ValueError("The reference has changed. Refresh before removing it.")
    del report["demand"][key]


def _slope(xs: list[float], ys: list[float]) -> float | None:
    """Unweighted OLS on brand points. Rates already use percentage points."""
    if len(xs) < 3 or len(set(xs)) == 1:
        return None
    center = sum(xs) / len(xs)
    offset = sum(ys) / len(ys)
    numerator = sum((x - center) * (y - offset) for x, y in zip(xs, ys))
    return numerator / sum((x - center) ** 2 for x in xs)


def _round(value):
    return round(value, 2) if value is not None else None


def _range(values):
    if not values:
        return None
    spans = sorted(values)
    return [_round(spans[math.ceil(p * len(spans)) - 1]) for p in (0.025, 0.975)]


def _rates(matrix):
    return [100 * sum(column) / len(matrix) for column in zip(*matrix)]


def _summary(questions, names, demand):
    if not questions:
        return None
    # Repeats inform the per-question rate without letting heavily sampled
    # prompts dominate. Keep all the brands from a prompt together in a draw.
    matrix = [[row["hits"][name] / row["samples"] for name in names] for row in questions]
    rates = _rates(matrix)
    avg = sum(rates) / len(rates)
    hits = [sum(r["hits"][name] for r in questions) for name in names]
    xs = [math.log10(1 + demand[n]) for n in names if demand.get(n) is not None]
    complete = len(xs) == len(names)
    slope = _slope(xs, rates) if complete and avg else None
    frequent = [i for i, count in enumerate(hits) if count >= 5]
    alternate = _slope([xs[i] for i in frequent], [rates[i] for i in frequent]) if complete else None
    samples, slopes = [], []
    if 10 <= len(matrix) <= 1000:
        rng = random.Random(geo.key([q["prompt"] for q in questions]))
        for _ in range(DRAWS):
            sample = _rates(rng.choices(matrix, k=len(matrix)))
            samples.append(sample)
            if slope is not None:
                slopes.append(_slope(xs, sample))
    return {
        "questions": len(questions),
        "replies": sum(q["samples"] for q in questions),
        "draws": len(samples),
        "slope": _round(slope),
        "slope_range": _range(slopes),
        "frequent": len(frequent),
        "frequent_slope": _round(alternate),
        "brands": [
            {
                "hits": hits[i],
                "rate": _round(rates[i]),
                "index": _round(100 * rates[i] / avg) if avg else None,
                "range": _range([row[i] for row in samples]),
                "volume": demand.get(n),
            }
            for i, n in enumerate(names)
        ],
    }


def compare(group: dict, reference: dict | None) -> dict:
    """Merge repeated text across segment labels and flag inconsistent intent labels."""
    labels = [b["name"] for b in group["names"]]
    names = [n.casefold() for n in labels]
    demand = {n.casefold(): v for n, v in (reference or {}).get("volumes", {}).items()}
    prompts = {}
    for q in group["questions"]:
        row = prompts.setdefault(
            q["prompt"], {"hits": Counter(), "samples": 0, "intents": set(), "prompt": q["prompt"]}
        )
        row["samples"] += q["samples"]
        row["hits"][names[0]] += q["mentions"]
        row["hits"].update({r["name"].casefold(): r["hits"] for r in q["rivals"]})
        row["intents"].add(q["intent"])
    ordered = [prompts[k] for k in sorted(prompts)]
    return {
        "names": labels,
        "mixed": sum(len(r["intents"]) > 1 for r in ordered),
        "all": _summary(ordered, names, demand),
        **{
            intent: _summary([r for r in ordered if r["intents"] == {intent}], names, demand)
            for intent in ("broad", "specific")
        },
    }
