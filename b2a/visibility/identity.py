"""Reversible brand and site matching over the original recorded replies."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from . import answers, geo, network

# A path on a social or marketplace domain does not establish control over the site.
_SHARED = answers.COMMUNITY | {
    "amazon.com",
    "amazon.ca",
    "amazon.co.uk",
    "etsy.com",
    "ebay.com",
    "walmart.com",
    "linkedin.com",
    "pinterest.com",
    "medium.com",
    "google.com",
    "twitter.com",
    "linktr.ee",
    "shop.app",
    "github.com",
    "news.ycombinator.com",
}


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    brand: answers.Name
    aliases: list[answers.Name] = Field(default_factory=list, max_length=10)
    domains: list[str] = Field(default_factory=list, max_length=5)

    @field_validator("aliases")
    @classmethod
    def names(cls, values):
        if any(not re.search(r"\w", v) or re.search(r"[\x00-\x1f]|://|www\.", v, re.I) for v in values):
            raise ValueError("Use a brand spelling on each line. Enter official sites separately.")
        return values

    @field_validator("domains")
    @classmethod
    def sites(cls, values):
        result = []
        for raw in values:
            parts = urlsplit(network.normalize_url(raw))
            host = parts.hostname
            site = network.registered_site(host)
            if parts.path != "/" or "#" in raw or "?" in raw or not site or host not in {site, "www." + site}:
                raise ValueError("Use a registered site like brand.co.uk, without a page path or subdomain.")
            if site in _SHARED or re.match(r"^(?:amazon|ebay|google|walmart|pinterest)\.", site):
                raise ValueError("Use only sites you control. Exclude social, shared and marketplace sites.")
            if site in result:
                raise ValueError("Each additional site should appear once.")
            result.append(site)
        return result

    @model_validator(mode="after")
    def distinct(self):
        names = [n.casefold() for n in (self.brand, *self.aliases)]
        if len(names) != len(set(names)):
            raise ValueError("Use each spelling once, excluding the main brand name.")
        return self


class Apply(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile: Profile
    preview: str = Field(pattern=r"^[a-f0-9]{24}$")


def question_flags(report: dict) -> list[str]:
    """Preview the same exclusions used by discovery metrics, in saved question order."""
    plan = report.get("benchmark")
    if not plan:
        return []
    profile = report.get("identity") or {}
    names = [plan["brand"], *plan.get("competitors", [])]
    if plan["brand"].casefold() == profile.get("brand", "").casefold():
        names.extend(profile.get("aliases", []))
    sites = [report["domain"], *profile.get("domains", [])]
    reasons = []
    for question in plan["questions"]:
        prompt = question["prompt"]
        supplied = [name for name in names if answers.in_prompt(name, prompt)]
        supplied.extend(site for site in sites if answers.site_in_prompt(site, prompt))
        if question["intent"] == "other":
            reasons.append("Question type is Other")
        elif supplied:
            reasons.append("Names " + ", ".join(supplied))
        else:
            reasons.append("")
    return reasons


def validate_names(profile: dict | None, questions: list[dict]):
    if not profile:
        return
    aliases = {n.casefold() for n in profile["aliases"]}
    for row in questions:
        if row["brand"].casefold() != profile["brand"].casefold():
            continue
        for peer in row.get("competitors", []):
            if peer.casefold() in aliases:
                raise ValueError(
                    f"{peer} is also a competitor. Use a distinct alias or change the competitor list."
                )


def _validated(report: dict, body: Profile) -> dict | None:
    if not body.aliases and not body.domains:
        return None
    if body.domains and not report["domain"]:
        raise ValueError("A draft can track names. Start with a public URL to measure site citations.")
    if report["domain"] in body.domains:
        raise ValueError("The audited site is already included.")
    if any(network.domain(url) in body.domains for url in report.get("source_notes", {})):
        raise ValueError(
            "An outside source on this site has a saved label or note. Review it before adding this site."
        )
    data = body.model_dump()
    validate_names(data, report["answers"] + ([report["benchmark"]] if report.get("benchmark") else []))
    return data


def _project(a: dict, brand: str, aliases: list[str], domains: set[str], version: str) -> dict:
    # Additional sites belong to the audited property, just like the original
    # domain. Alternate names only apply when measuring the selected brand.
    names = aliases if a["brand"].casefold() == brand else []
    if not names and not domains:
        return a
    refs = [{**s, "group": "site", "declared": True} if s["domain"] in domains else s for s in a["sources"]]
    text, exposure = answers._prose_and_exposure(a["parts"], refs)
    text = answers.name_prose(text)
    hits = [n for n in names if answers.mentioned(n, text)]
    supplied = [n for n in names if answers.in_prompt(n, a["prompt"])]
    supplied.extend(site for site in sorted(domains) if answers.site_in_prompt(site, a["prompt"]))
    promoted = any(s.get("declared") for s in refs)
    # Unresolved provider annotations may have affected the positions. For
    # records created before this flag, preserve the conservative unknown.
    uncertain = a.get("citation_incomplete", a["cited"] is None)
    return {
        **a,
        "identity_key": version,
        "matched_aliases": hits,
        "prompted_by": supplied,
        "prompted": a["prompted"] or bool(supplied),
        "mentioned": a["mentioned"] or bool(hits),
        "sources": refs,
        "cited": True if promoted else a["cited"],
        "exposure": (None if uncertain else exposure) if promoted else a.get("exposure"),
    }


def project(rows: list[dict], profile: dict | None) -> list[dict]:
    if not profile:
        return rows
    brand = profile["brand"].casefold()
    aliases = profile["aliases"]
    domains = set(profile["domains"])
    version = geo.key([brand, sorted(n.casefold() for n in aliases), sorted(domains)])
    return [_project(a, brand, aliases, domains, version) for a in rows]


def preview(report: dict, body: Profile) -> dict:
    profile = _validated(report, body)
    previous = report.get("identity")
    old = project(report["answers"], previous)
    new = project(report["answers"], profile)
    response = {"changed": 0, "mentions": 0, "cited": 0, "prompted": 0, "examples": []}
    for a, b in zip(old, new):
        details = []
        for prop, label in (
            ("mentioned", "Mention"),
            ("cited", "Site link"),
            ("prompted", "Prompt names the brand or site"),
        ):
            if a[prop] != b[prop]:
                response["mentions" if prop == "mentioned" else prop] += 1 if b[prop] else -1
                details.append(f"{label} · {'yes' if b[prop] else 'no'}")
        if a.get("exposure") != b.get("exposure"):
            details.append("Citation placement changed")
        if not details:
            continue
        response["changed"] += 1
        if len(response["examples"]) < 5:
            response["examples"].append(
                {"id": a["id"], "prompt": a["prompt"], "engine": a["engine"], "changes": details}
            )
    return {
        **response,
        "profile": profile,
        "preview": geo.key([report["id"], previous, profile, [a["id"] for a in old]]),
    }


def apply(report: dict, body: Apply) -> None:
    result = preview(report, body.profile)
    if body.preview != result["preview"]:
        raise ValueError("The answers or identity rules changed. Check the preview again.")
    if result["profile"]:
        report["identity"] = result["profile"]
    else:
        report.pop("identity", None)
