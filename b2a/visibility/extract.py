"""Extract readable facts without running the site's markup in the app."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .network import InvalidURL, normalize_url


def clean(s: str) -> str:
    return " ".join(s.split())


def link(base: str, href: str) -> str:
    try:
        return normalize_url(urljoin(base, href), auto_scheme=False) if href.strip() else ""
    except (InvalidURL, ValueError):
        return ""


def value(x) -> str:
    if isinstance(x, list):
        return value(x[0]) if x else ""
    if isinstance(x, dict):
        return value(x.get("name") or x.get("contentUrl") or x.get("url"))
    if isinstance(x, (str, int, float)) and not isinstance(x, bool):
        return clean(str(x))[:5000]
    return ""


def _types(node: dict) -> set[str]:
    types = node.get("@type", [])
    return {
        s.split("/")[-1].lower()
        for s in (types if isinstance(types, list) else [types])
        if isinstance(s, str)
    }


def _objects(node, depth=0):
    if depth > 10:
        return
    if isinstance(node, dict):
        yield node
        node = list(node.values())
    if isinstance(node, list):
        for obj in node:
            yield from _objects(obj, depth + 1)


@dataclass
class Content:
    title: str = ""
    heading: str = ""
    description: str = ""
    text: str = ""
    lang: str = ""
    canonical: list[str] = field(default_factory=list)
    directives: list[str] = field(default_factory=list)
    links: list[tuple[str, str]] = field(default_factory=list)
    data: dict[str, str] = field(default_factory=dict)
    entities: list[str] = field(default_factory=list)
    product_count: int = 0
    bad_schema: int = 0
    offer_count: int = 0
    fragment_links: int = 0
    scripted_links: int = 0
    nofollow_links: int = 0
    nosnippet_sections: int = 0
    editorial: dict[str, str] = field(default_factory=dict)
    media: dict[str, int] = field(default_factory=dict)


def _metadata(soup, url, out):
    meta = {}
    for tag in soup.find_all("meta", limit=400):
        key = (tag.get("name") or tag.get("property") or "").lower()
        val = clean(tag.get("content", ""))[:1500]
        if key in {"robots", "googlebot"} and val:
            out.directives.append(f"{key} · {val}")
        meta[key] = val
    out.description = meta.get("description") or meta.get("og:description", "")
    out.title = (clean(soup.title.get_text()) if soup.title else "") or meta.get("og:title", "")
    out.title = out.title[:240]
    out.lang = str(soup.html.get("lang", ""))[:15] if soup.html else ""
    out.canonical = [link(url, t.get("href", "")) for t in soup.select('link[rel~="canonical" i]', limit=6)]
    nodes = []
    for tag in soup.find_all("script", type=re.compile(r"^application/ld\+json\b", re.I), limit=60):
        try:
            parsed = json.loads(tag.string or "")
            nodes.extend(_objects(parsed))
        except (ValueError, RecursionError):
            out.bad_schema += 1
    refs = {n["@id"]: n for n in nodes if isinstance(n.get("@id"), str) and len(n) > 1}

    def as_obj(obj):
        if isinstance(obj, list):
            obj = obj[0] if obj else None
        if isinstance(obj, dict):
            return {**refs.get(value(obj.get("@id")), {}), **obj}
        return {}

    def named(obj):
        return value(as_obj(obj)) or value(obj)

    out.entities = sorted({t[:60] for n in nodes for t in _types(n)})[:40]
    # Keep editorial metadata separate from the merchant and seller. Product
    # reviews nested inside a Product object are not bylines for the page.
    article = next(
        (
            n
            for n in nodes
            if _types(n)
            & {
                "article",
                "newsarticle",
                "blogposting",
                "techarticle",
                "report",
                "scholarlyarticle",
                "webpage",
            }
        ),
        {},
    )
    author = as_obj(article.get("author"))
    editorial = {
        "author": named(article.get("author")) or meta.get("author", ""),
        "profile": link(url, value(author.get("url"))),
        "reviewer": named(article.get("reviewedBy")),
        "published": value(article.get("datePublished")) or meta.get("article:published_time", ""),
        "updated": value(article.get("dateModified")) or meta.get("article:modified_time", ""),
    }
    out.editorial = {
        key: s[: 1500 if key == "profile" else 140]
        for key, s in editorial.items()
        if s and (key != "profile" or len(s) <= 1500)
    }
    products = [
        p for p in nodes if _types(p) & {"product", "productmodel", "productgroup", "individualproduct"}
    ]
    out.product_count = len(products)
    org = next(
        (
            o
            for o in nodes
            if _types(o) & {"organization", "store", "localbusiness", "corporation", "onlinestore"}
        ),
        {},
    )
    app = next(
        (
            n
            for n in nodes
            if _types(n) & {"softwareapplication", "webapplication", "service", "mobileapplication"}
        ),
        {},
    )
    # A collection of product cards isn't an offer for the first product.
    matching = [
        p
        for p in products
        if link(url, value(p.get("url"))) == url
        or (out.heading and value(p.get("name")).casefold() == out.heading.casefold())
    ]
    p = products[0] if len(products) == 1 else matching[0] if len(matching) == 1 else app
    offers = p.get("offers", [])
    out.offer_count = len(offers) if isinstance(offers, list) else int(bool(offers))
    offer = as_obj(offers) if out.offer_count == 1 else {}
    price_spec = as_obj(offer.get("priceSpecification"))
    image = value(p.get("image")) or meta.get("og:image", "")
    raw = {
        "item_id": value(p.get("sku") or p.get("productID")),
        "title": value(p.get("name")) or out.heading or out.title,
        "description": value(p.get("description")) or out.description,
        "brand": named(p.get("brand")) or meta.get("product:brand", ""),
        "seller_name": named(offer.get("seller")) or named(p.get("seller")),
        "organization": value(org.get("name")) or meta.get("og:site_name", ""),
        "url": url,
        "image_url": link(url, image),
        "price": value(offer.get("price"))
        or value(price_spec.get("price"))
        or meta.get("product:price:amount", ""),
        "currency": value(offer.get("priceCurrency") or price_spec.get("priceCurrency"))
        or meta.get("product:price:currency", ""),
        "availability": (value(offer.get("availability")) or meta.get("product:availability", "")).split("/")[
            -1
        ],
        "gtin": next(
            (value(p.get(k)) for k in ("gtin", "gtin8", "gtin12", "gtin13", "gtin14") if p.get(k)), ""
        ),
        "mpn": value(p.get("mpn")),
        "category": value(p.get("category")),
        "rating": value(as_obj(p.get("aggregateRating")).get("ratingValue")),
        "reviews": value(as_obj(p.get("aggregateRating")).get("reviewCount")),
        "condition": value(offer.get("itemCondition")).split("/")[-1],
    }
    out.data = {
        k: v[: 5000 if k == "description" else 2000 if k in ("url", "image_url") else 200]
        for k, v in raw.items()
        if v
    }


def extract(html: str, url: str) -> Content:
    soup = BeautifulSoup(html, "html.parser")
    out = Content()
    if heading := soup.find("h1"):
        out.heading = clean(heading.get_text(" ", strip=True))[:200]
    _metadata(soup, url, out)
    for node in soup.select("head,script,style,noscript,svg,template,[hidden],iframe"):
        node.decompose()
    if byline := soup.select_one('a[rel~="author" i], [itemprop="author"], .byline, .article-author'):
        if visible := clean(byline.get_text(" ", strip=True))[:140]:
            out.editorial["byline"] = visible
        anchor = byline if byline.name == "a" else byline.find("a", href=True)
        if anchor and (profile := link(url, anchor.get("href", ""))) and len(profile) <= 1500:
            out.editorial["profile"] = profile
    if editor := soup.select_one('[itemprop="reviewedBy"], .reviewed-by'):
        if visible := clean(editor.get_text(" ", strip=True))[:140]:
            out.editorial["reviewer"] = visible
    images = soup.find_all("img", limit=200)
    out.media = {
        "images": len(images),
        "described": sum(bool(clean(img.get("alt", ""))) for img in images),
        "missing_alt": sum(not img.has_attr("alt") for img in images),
        "deferred": sum(
            bool(
                (img.get("data-src") or img.get("data-srcset")) and not (img.get("src") or img.get("srcset"))
            )
            for img in images
        ),
        "video": len(soup.find_all("video", limit=50)),
    }
    out.nosnippet_sections = len(
        soup.select(
            "span[data-nosnippet], section[data-nosnippet], div[data-nosnippet]",
            limit=600,
        )
    )
    out.scripted_links = len(
        soup.select(
            "a[onclick]:not([href]), [role=link][onclick]:not([href]), a[href^='javascript:' i]",
            limit=600,
        )
    )
    for action in soup.select("button[onclick]", limit=600):
        if re.search(
            r"\b(?:location(?:\.href)?\s*=|location\.(?:assign|replace)\s*\(|window\.open\s*\()",
            action["onclick"],
        ):
            out.scripted_links += 1
    for tag in soup.find_all("a", href=True, limit=600):
        href = tag["href"].strip()
        if href.startswith(("#/", "#!/")):
            out.fragment_links += 1
        if href.startswith("#"):
            continue
        if target := link(url, href):
            if any(str(rel).casefold() == "nofollow" for rel in tag.get("rel", [])):
                out.nofollow_links += 1
            out.links.append((clean(tag.get_text(" ", strip=True))[:130], target))
    body = soup.body or soup
    out.text = clean(body.get_text(" ", strip=True))[:150_000]
    return out


def google_directives(headers: tuple[str, ...]) -> list[str]:
    """X-Robots-Tag may include separate instructions for other user agents."""
    out = []
    for h in headers:
        applies = True
        for directive in h.split(","):
            if scope := re.match(r"^\s*([\w-]+):\s*(.*)$", directive):
                if scope[1].lower() not in {
                    "max-image-preview",
                    "max-video-preview",
                    "max-snippet",
                    "unavailable_after",
                }:
                    applies = scope[1].lower() in ("googlebot", "*")
                    directive = scope[2]
            if applies and directive.strip():
                out.append("X-Robots-Tag · " + directive.strip()[:140])
    return out
