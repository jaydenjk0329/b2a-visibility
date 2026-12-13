"""Perplexity Agent API. Search results and citations are not interchangeable."""

from __future__ import annotations

import os
import re

import httpx

from .answers import Question, SearchUnavailable, observe

ENDPOINT = "https://api.perplexity.ai/v1/agent"


def parse(response: dict, question: Question, site: str) -> dict:
    if response.get("status") != "completed":
        raise SearchUnavailable("The Perplexity request did not complete. No answer was saved.")
    results = {}
    messages = []
    queries = []
    for block in response["output"]:
        if block["type"] == "search_results":
            for item in block.get("results", []):
                if item.get("url") and item.get("id") is not None:
                    results[str(item["id"])] = item
        elif block["type"] == "message" and block.get("status", "completed") == "completed":
            messages.extend(c for c in block["content"] if c.get("type") == "output_text")
        elif block["type"] == "web_search_call" and isinstance(block.get("action"), dict):
            action = block["action"]
            queries.extend(action.get("queries") or ([action["query"]] if action.get("query") else []))
    text = ""
    annotations = []
    unresolved = False
    for m in messages:
        body = m["text"]
        if text:
            text += "\n"
        cite = []
        for a in m.get("annotations", []):
            if (
                a.get("type") == "url_citation"
                and a.get("url")
                and isinstance(a.get("start_index"), int)
                and isinstance(a.get("end_index"), int)
            ):
                cite.append(
                    {
                        "start_index": a["start_index"],
                        "end_index": a["end_index"],
                        "url": a["url"],
                        "title": a.get("title") or "",
                    }
                )
            elif a.get("type") == "url_citation":
                unresolved = True
        for match in re.finditer(r"\[(\d{1,5})\](?!\()", body):
            if any(a["start_index"] <= match.start() < a["end_index"] for a in cite):
                continue
            if match[1] in results:
                item = results[match[1]]
                cite.append(
                    {
                        "start_index": match.start(),
                        "end_index": match.end(),
                        "url": item["url"],
                        "title": item.get("title") or "",
                    }
                )
            else:
                unresolved = True
        for a in cite:
            annotations.append(
                {**a, "start_index": len(text) + a["start_index"], "end_index": len(text) + a["end_index"]}
            )
        text += body
    if not text.strip() or len(text) > 25000 or not (results or annotations):
        raise SearchUnavailable(
            "Perplexity returned no usable search-backed answer. No observation was saved."
        )
    engine = "Perplexity · " + str(response.get("model") or "Agent fast")[:82]
    result = observe(question, site, text, engine, annotations=annotations, queries=queries, live=True)
    result["provider"] = "perplexity"
    if unresolved:
        result["citation_incomplete"] = True
        result["exposure"] = None
        if not result["cited"]:
            result["cited"] = None
    return result


def live_answer(question: Question, site: str) -> dict:
    key = os.getenv("PERPLEXITY_API_KEY", "").strip()
    if not key:
        raise SearchUnavailable("Set PERPLEXITY_API_KEY to search with Perplexity.")
    try:
        response = httpx.post(
            ENDPOINT,
            headers={"Authorization": f"Bearer {key}"},
            json={"effort": "fast", "input": question.prompt},
            timeout=80,
            follow_redirects=False,
        )
        response.raise_for_status()
        return parse(response.json(), question, site)
    except (httpx.HTTPError, ValueError, TypeError, KeyError, AttributeError) as exc:
        raise SearchUnavailable(
            "Perplexity search failed. Check the key, access and usage limits. No answer was saved."
        ) from exc
