"""A site hit and a citation of the specific audited document are different signals."""

from __future__ import annotations

import json

import pytest

from b2a.visibility import answers, benchmark, geo, identity, perplexity

URL = "https://shop.example.org/bag?size=22&color=red"
POLICY = "https://shop.example.org/returns"
QUESTION = dict(brand="Cypress", engine="Study A", prompt="Which bags suit a short commute?")


def answer(*refs, text="A Cypress pack suits a short trip."):
    return answers.import_answer(answers.ImportAnswer(**QUESTION, sources=list(refs), text=text), URL)


@pytest.mark.parametrize(
    "url,category",
    [
        (URL, "target"),
        (URL + "#materials", "target"),
        (URL + "&UtM_Source=chatgpt&gclid=click&fbclid=post&msclkid=ad", "target"),
        (URL.replace("size=22", "size=23"), "elsewhere"),
        (URL.replace("color=red", "color=black"), "elsewhere"),
        (URL.replace("size=22&color=red", "color=red&size=22"), "elsewhere"),
        (URL + "&merchant=outlet", "elsewhere"),
        (URL.replace("/bag?", "/bag/?"), "elsewhere"),
        (URL.replace("/bag?", "/Bag?"), "elsewhere"),
        (URL.replace("https:", "http:"), "elsewhere"),
        (URL.replace("shop.", "news."), "elsewhere"),
        ("https://other.example.com/bag", "absent"),
        (POLICY, "elsewhere"),
    ],
)
def test_match_keeps_distinct_deliveries(url, category):
    a = answer(url)
    original = json.dumps(a)
    item = geo.destinations([a], URL)[0]
    assert item["destination"] == category
    assert bool(item["page_links"]) == (category == "target")
    assert json.dumps(a) == original


def test_known_links_take_precedence_and_unknown_imports_are_never_misses():
    samples = [
        answer(URL, POLICY, URL + "&utm_source=social"),
        answer(POLICY),
        answer("https://other.example.com/test"),
        answer(),
        answer(POLICY) | {"citation_incomplete": True},
        answer(URL) | {"citation_incomplete": True},
    ]
    result = benchmark.metrics(geo.destinations(samples, URL))["groups"][0]
    d = result["destinations"]
    assert d["known"] == 4 and result["totals"]["known"] == 5 and result["totals"]["cited"] == 4
    assert d["target"] == [samples[0]["id"], samples[-1]["id"]]
    assert d["elsewhere"] == [samples[1]["id"]]
    assert d["other_pages"] == [{"url": POLICY, "answers": [samples[1]["id"]]}]
    assert d["unknown"] == [samples[3]["id"], samples[4]["id"]]
    assert d["absent"] == [samples[2]["id"]]
    assert benchmark.metrics(geo.destinations(samples, ""))["groups"][0]["destinations"] is None


def test_official_second_site_never_becomes_a_page_match():
    a = answer("https://shop.cypress.ca/bag?size=22&color=red")
    profile = {"brand": "Cypress", "aliases": [], "domains": ["cypress.ca"]}
    result = geo.destinations(identity.project([a], profile), URL)[0]
    assert result["cited"] and result["destination"] == "elsewhere" and not result["page_links"]
    assert geo.destinations([a], URL)[0]["destination"] == "absent"


def test_unresolved_perplexity_annotation_preserves_observed_hit_without_assuming_the_rest():
    fixture = {
        "status": "completed",
        "output": [
            {"type": "search_results", "results": [{"id": 1, "url": POLICY}]},
            {
                "type": "message",
                "content": [{"type": "output_text", "text": "Cypress offers free returns [1] [2]."}],
            },
        ],
    }
    question = answers.Question(brand=QUESTION["brand"], prompt=QUESTION["prompt"])
    row = perplexity.parse(fixture, question, URL)
    assert row["cited"] is True and row["exposure"] is None and row["citation_incomplete"]
    assert geo.destinations([row], URL)[0]["destination"] == "unknown"
    fixture["output"][0]["results"][0]["url"] = URL
    row = perplexity.parse(fixture, question, URL)
    assert geo.destinations([row], URL)[0]["destination"] == "target"
