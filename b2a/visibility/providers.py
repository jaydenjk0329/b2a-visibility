"""One provider request per explicit test or authorized monitor slot. No implicit retries."""

from __future__ import annotations

import os
import re

import httpx

from . import answers, perplexity
from .answers import SearchQuestion, SearchUnavailable, observe

KEYS = {
    "openai": "OPENAI_API_KEY",
    "perplexity": "PERPLEXITY_API_KEY",
    "claude": "ANTHROPIC_API_KEY",
    "gemini": "GOOGLE_API_KEY",
}


def connected() -> list[str]:
    return [name for name, key in KEYS.items() if os.getenv(key, "").strip()]


def models() -> dict[str, str]:
    return {
        "openai": os.getenv("VISIBILITY_MODEL") or "gpt-5.4-mini",
        "perplexity": "Agent · fast",
        "claude": os.getenv("VISIBILITY_CLAUDE_MODEL") or "claude-haiku-5-5",
        "gemini": os.getenv("VISIBILITY_GEMINI_MODEL") or "gemini-3.5-flash-lite",
    }


def parse_claude(data: dict, question: SearchQuestion, site: str) -> dict:
    """Preserve citations on final text blocks, never the list of retrieved pages."""
    if data.get("stop_reason") != "end_turn" or not data.get("model"):
        raise SearchUnavailable("Claude did not finish the answer. No reply was saved.")
    parts = data["content"]
    queries = []
    results = []
    for i, part in enumerate(parts):
        if part["type"] == "server_tool_use" and part.get("name") == "web_search":
            queries.append(part["input"].get("query", ""))
        elif part["type"] == "web_search_tool_result":
            if not isinstance(part.get("content"), list):
                raise SearchUnavailable("Claude returned a search error. Check web search access and limits.")
            results.append(i)
    if not results:
        raise SearchUnavailable("Claude did not use web search. No reply was saved.")
    text = ""
    citations = []
    for block in parts[results[-1] + 1 :]:
        if block["type"] != "text":
            continue
        text += block["text"]
        for ref in block.get("citations") or []:
            if ref.get("type") == "web_search_result_location":
                citations.append(
                    dict(
                        start_index=len(text),
                        end_index=len(text),
                        url=ref.get("url") or "",
                        title=ref.get("title") or "",
                    )
                )
    if not text.strip() or len(text) > 25000:
        raise SearchUnavailable("Claude returned no usable answer. No reply was saved.")
    row = observe(question, site, text, data["model"], annotations=citations, queries=queries, live=True)
    row["provider"] = "claude"
    return row


def parse_gemini(data: dict, question: SearchQuestion, site: str) -> dict:
    """A direct, search-off comparison. Never collect or analyze Google Search grounding data."""
    candidate = data["candidates"][0]
    if candidate.get("finishReason") != "STOP" or candidate.get("groundingMetadata") is not None:
        raise SearchUnavailable("Gemini did not return a complete search-off answer. No reply was saved.")
    text = "".join(p.get("text", "") for p in candidate["content"]["parts"] if not p.get("thought"))
    if not text.strip() or len(text) > 25000:
        raise SearchUnavailable("Gemini returned no usable answer. No reply was saved.")
    row = observe(
        question, site, text, data.get("modelVersion") or models()["gemini"], annotations=[], live=True
    )
    # A URL generated without a search is not a verified citation. It stays in the original text.
    row.update(provider="gemini", search_setting="off", cited=None, exposure=None)
    return row


def _send(question: SearchQuestion, site: str) -> dict:
    name = question.provider
    key = os.getenv(KEYS[name], "").strip()
    if not key:
        raise SearchUnavailable(f"Set {KEYS[name]} on the server or import an answer.")
    model = models()[name]
    if not re.fullmatch(r"[a-zA-Z0-9._-]{1,90}", model):
        raise SearchUnavailable("Check the server’s model ID.")
    if name == "claude":
        url = "https://api.anthropic.com/v1/messages"
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
        body = {
            "model": model,
            "messages": [{"role": "user", "content": question.prompt}],
            "max_tokens": 3200,
            "tools": [{"type": "web_search_20250305", "name": "web_search", "max_uses": 3}],
            "tool_choice": {"type": "tool", "name": "web_search"},
        }
        parse = parse_claude
    else:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        headers = {"x-goog-api-key": key}
        body = {
            "contents": [{"role": "user", "parts": [{"text": question.prompt}]}],
            "generationConfig": {"maxOutputTokens": 3200},
        }
        parse = parse_gemini
    response = httpx.post(url, headers=headers, json=body, timeout=75, follow_redirects=False)
    response.raise_for_status()
    return parse(response.json(), question, site)


def collect(question: SearchQuestion, site: str) -> dict:
    try:
        if question.provider == "openai":
            return answers.live_answer(question, site)
        if question.provider == "perplexity":
            return perplexity.live_answer(question, site)
        return _send(question, site)
    except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
        raise SearchUnavailable(
            "Provider request failed. Check API access, model, limits and connection."
        ) from exc
