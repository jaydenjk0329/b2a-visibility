"""Read-only shopper navigation. Local checkout is an in-memory simulation.

No browser request goes straight to a site or the server's loopback interface.
The public path only replays bounded, anonymous GET responses. The local path
renders one saved draft or dataset listing in process.
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from urllib.parse import unquote, urlsplit

from . import outcome, product_page
from .visibility import network

_DATASET = re.compile(
    r"http://(?:127\.0\.0\.1|localhost):4620/api/product/([a-zA-Z0-9_]+)(?:-cart|-checkout)?\.html"
)
_ACTION = re.compile(
    r"(?:^|[/_?&=-])(?:buy[-_]?now|checkout|place[-_]?order|submit|subscribe|register|sign[-_]?up|payment|purchase|book[-_]?now|delete|remove|confirm|add[-_]?(?:to[-_]?)?(?:cart|basket|bag)|cart/add|order/complete|add_to_wishlist)(?=$|[/_?&=.-])",
    re.I,
)
_STATIC = {"image", "stylesheet", "script", "font"}
_READER = """() => {
  const stop = e => { e.preventDefault(); e.stopImmediatePropagation(); };
  addEventListener("submit", e => {
    const form = e.target;
    if (form.method !== "get" || !form.querySelector('input[type="search"],input[name="q"]')) stop(e);
  }, true);
  addEventListener("click", e => {
    const el = e.target.closest("button, a, [role=button], input[type=submit]");
    if (!el) return;
    const name = [el.innerText, el.ariaLabel, el.title, el.value].join(" ");
    if (/add to (cart|bag|basket)|place (an? )?order|check ?out|buy (it )?now|book now|reserve|subscribe|sign up|pay now|register|submit|confirm order/i.test(name)) stop(e);
  }, true);
}"""


def public_link(url: str) -> bool:
    parsed = urlsplit(url)
    return not _ACTION.search(unquote(parsed.path + "?" + parsed.query))


def rules(url: str) -> str:
    if outcome.order_possible(url):
        return "This is a fictional store. You may finish its simulated checkout if you choose to buy."
    return (
        "This visit is read-only. Inspect products and decide whether you would buy. Stop before adding to "
        "a cart, booking, signing up, submitting forms or making any commitment. Never enter private details."
    )


class Replay:
    """Keep the browser tied to its starting store, including redirects."""

    def __init__(self, home: str):
        self.home = home
        self.store = urlsplit(home).path.split("/")[3] if outcome.order_possible(home) else ""
        self.listing = _DATASET.fullmatch(home)
        self.site = "" if self.store or self.listing else network.domain(network.normalize_url(home))
        self.cart = False
        self.remaining = 110
        self.bytes = 24_000_000
        self.network_time = 28.0
        self.cache: dict[str, network.Page] = {}

    def local(self, url: str) -> str | None:
        """The simulation never connects to an arbitrary local address."""
        if self.store and outcome.order_possible(url):
            path = urlsplit(url)
            pid, view = path.path.split("/")[3:]
            if pid != self.store:
                return None
            product = product_page.load(pid)
            if view == "cart":
                self.cart = self.cart or path.query == "add=1"
                return product_page.render_cart(product, pid, self.cart)
            if view in ("checkout", "order") and not self.cart:
                return None
            render = {
                "": product_page.render_index,
                "details": product_page.render_details,
                "checkout": product_page.render_checkout,
                "order": product_page.render_order,
            }
            return render[view](product, pid)
        if self.listing and (listing := _DATASET.fullmatch(url)) and listing[1] == self.listing[1]:
            root = Path(__file__).resolve().parents[1]
            name = Path(urlsplit(url).path).name
            for folder in (root / "runs/amazon/pages", root / "data/amazon_pages"):
                page = folder / name
                if page.is_file():
                    return page.read_text()
        return None

    def public(self, url: str, kind: str) -> network.Page | None:
        if not self.site or kind not in _STATIC | {"document", "xhr", "fetch"}:
            return None

        def allowed(link: str):
            return public_link(link) and (kind in _STATIC or network.domain(link) == self.site)

        if not allowed(url):
            return None
        if url in self.cache:
            return self.cache[url]
        if self.remaining <= 0 or self.bytes < 1 or self.network_time <= 0:
            return None
        self.remaining -= 1
        started = time.monotonic()
        try:
            page = network.fetch(
                url,
                timeout=min(self.network_time, 8 if kind == "document" else 2),
                limit=min(self.bytes, 3_000_000),
                allowed=allowed,
            )
            self.bytes -= len(page.body)
            if page.status == 200:
                self.cache[url] = page
                self.cache[page.url] = page
            return page
        finally:
            self.network_time -= time.monotonic() - started

    def route(self, route):
        req = route.request
        if req.method != "GET":
            return route.abort()
        try:
            if not self.site:
                html = self.local(req.url)
                if html is not None:
                    return route.fulfill(body=html, content_type="text/html; charset=utf-8")
            elif page := self.public(req.url, req.resource_type):
                if page.url != network.normalize_url(req.url) and req.resource_type == "document":
                    return route.fulfill(status=302, headers={"location": page.url})
                return route.fulfill(
                    status=page.status,
                    body=page.body,
                    content_type=page.content_type or "application/octet-stream",
                )
        except (ValueError, OSError, network.ReadError):
            pass
        return route.abort()


def open_shop(pw, home: str):
    replay = Replay(home)
    browser, ctx = network.isolated_browser(pw)
    if replay.site:
        ctx.add_init_script(f"({_READER})()")
    ctx.route("**/*", replay.route)
    return browser, ctx
