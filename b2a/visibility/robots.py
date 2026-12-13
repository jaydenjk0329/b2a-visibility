"""Path-specific crawl decisions shared by the audit, site reader and rules tester."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from urllib.parse import urljoin, urlsplit, urlunsplit

from protego import Protego
from protego._utils import _quote_path, _quote_pattern
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from . import network
from .network import Page, ReadError, normalize_url

LIMIT = 500 * 1024
AGENTS = {
    "OAI-SearchBot": "ChatGPT search",
    "Googlebot": "Google Search",
    "PerplexityBot": "Perplexity search",
    "GPTBot": "OpenAI model training",
}
SCORED = ("OAI-SearchBot", "Googlebot")
KNOWN = {a.casefold() for a in (*AGENTS, "ShortlistAudit", "*")}
HTML = re.compile(r"<(?:!doctype|html|body|head|title|script|form)\b", re.I)


class RobotsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field("", max_length=2500)
    path: str = Field("", max_length=2200)
    rules: str | None = Field(None, max_length=LIMIT)

    @field_validator("url")
    @classmethod
    def public_url(cls, value):
        return normalize_url(value) if value.strip() else ""

    @model_validator(mode="after")
    def target(self):
        if self.rules is not None and len(self.rules.encode()) > LIMIT:
            raise ValueError("Use a robots.txt file up to 500 KiB.")
        if self.path and (not self.path.startswith("/") or self.path.startswith("//") or "#" in self.path):
            raise ValueError("Use a path starting with one /, such as /products/bag.")
        if not self.url:
            if self.rules is None:
                raise ValueError("Enter a public URL to load a live robots.txt file.")
            # Encode the preview path with the same URL rules. No origin is requested.
            self.url = path_of(normalize_url("https://preview.invalid" + (self.path or "/")))
            return self
        parts = urlsplit(self.url)
        if self.path or parts.path == "/robots.txt":
            self.url = normalize_url(urljoin(self.url, self.path or "/"))
        return self


def path_of(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit(("", "", parts.path or "/", parts.query, ""))


class Policy:
    """Keep source lines for explanations while delegating the decision to Protego."""

    def __init__(self, text: str):
        self.rules = text.lstrip("\ufeff")
        self.warnings = []
        self.locations = {}
        self.maps = []
        groups = set()
        has_rules = False
        valid = False
        compact = []
        # Bound the number of active groups even for huge unrelated bot lists.
        for line, original in enumerate(self.rules.splitlines(), 1):
            raw = original.partition("#")[0].strip()
            if not raw:
                continue
            name, sep, value = raw.partition(":")
            field = name.strip().casefold()
            value = value.strip()
            if not sep:
                self.warn(f"Line {line} is missing a colon and was ignored.")
                continue
            if field == "user-agent":
                if has_rules:
                    groups.clear()
                    has_rules = False
                agent = value.casefold()
                if agent not in KNOWN:
                    agent = "other"
                groups.add(agent)
                compact.append(f"User-agent: {agent}")
                if not value:
                    self.warn(f"Line {line} has an empty user agent.")
            elif field in {"allow", "disallow"}:
                if not groups:
                    self.warn(f"Line {line} has no user-agent group and was ignored.")
                    continue
                has_rules = True
                if value and not value.startswith(("/", "*")):
                    self.warn(f"Line {line} has a path without a leading slash. Verify this directive.")
                compact.append(f"{field}: {value}")
                valid = True
                if value:
                    pattern = _quote_pattern(value)
                    for agent in groups:
                        self.locations.setdefault((agent, field, pattern), (line, raw[:400]))
            elif field == "sitemap":
                if len(self.maps) < 25 and value and value not in self.maps:
                    self.maps.append(value[:800])
                valid |= bool(value)
            elif field == "noindex":
                self.warn(
                    f"Line {line} uses noindex in robots.txt. Check the page’s robots meta tag or X-Robots-Tag instead."
                )
        if not valid and any(line.partition("#")[0].strip() for line in self.rules.splitlines()):
            raise ReadError(
                "No usable crawl rules or sitemap found. Check the file and its user-agent groups."
            )
        self.parser = Protego.parse("\n".join(compact))

    def warn(self, message):
        if len(self.warnings) < 6:
            self.warnings.append(message)

    def can_fetch(self, url, agent):
        return self.parser.can_fetch(url, agent)

    def explain(self, url: str, agent: str):
        allowed = self.can_fetch(url, agent)
        # Protego 0.7.0 exposes only the boolean publicly. Read the same ordered
        # patterns for the trace. Never infer a line from an unrelated group.
        group = self.parser._get_matching_rule_set(agent)
        token = group.user_agent if group else ""
        line, rule = None, ""
        if urlsplit(url).path == "/robots.txt":
            why = "The rules file itself is implicitly allowed."
        elif not group:
            why = "No matching user-agent group."
        else:
            why = "No path rule matched in this group."
            path = _quote_path(url)
            for candidate in group._rules:
                if candidate.value.match(path):
                    key = (token, candidate.field, candidate.value._pattern)
                    line, rule = self.locations.get(key, (None, ""))
                    why = "Most specific matching rule." if line else "Matched a normalized path rule."
                    if not rule:
                        rule = f"{candidate.field.title()}: {candidate.value._pattern[:400]}"
                    break
        return {
            "agent": agent,
            "purpose": AGENTS[agent],
            "allowed": allowed,
            "group": token,
            "line": line,
            "rule": rule,
            "reason": why,
            "scored": agent in SCORED,
        }


def policy(file: Page | None) -> Policy:
    if not file:
        raise ReadError("The rules file was unreachable.")
    if file.status in {404, 410}:
        return Policy("")
    if file.status != 200:
        raise ReadError(f"HTTP {file.status}. This response doesn’t establish which crawlers are allowed.")
    if len(file.body) > LIMIT:
        raise ReadError("This file exceeds the 500 KiB inspection limit.")
    try:
        text = file.body.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ReadError("The file does not contain valid UTF-8.") from None
    if HTML.search(text[:3000]) or "\x00" in text:
        raise ReadError("The server returned a web page or binary file instead of robots.txt.")
    return Policy(text)


def inspect(body: RobotsInput) -> dict:
    location = urljoin(body.url, "/robots.txt")
    live = body.rules is None
    result = {
        "target": body.url,
        "path": path_of(body.url),
        "location": location,
        "resolved": location,
        "mode": "live" if live else "preview",
        "status": None,
        "checked_at": datetime.now(UTC).isoformat(),
        "warnings": [],
        "sitemaps": [],
        "rules": "",
        "decisions": [],
        "error": "",
    }
    try:
        file = network.fetch(location, limit=LIMIT) if live else Page(location, 200, body.rules.encode())
        result["resolved"] = file.url
        if live:
            result["status"] = file.status
        parsed = policy(file)
    except ReadError as exc:
        result["error"] = str(exc)
        return result
    result.update(
        rules=parsed.rules,
        sitemaps=parsed.maps,
        warnings=parsed.warnings,
        decisions=[parsed.explain(body.url, agent) for agent in AGENTS],
    )
    return result
