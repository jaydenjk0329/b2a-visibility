"""No test in this module contacts a public or loopback service."""

import socket

import pytest
from playwright.sync_api import sync_playwright

from b2a import outcome, product_page, shop_browser
from b2a.visibility import network
from b2a.visibility.network import InvalidURL, Page, ReadError, domain, normalize_url

HOME = "https://shop.example.org/bag"


@pytest.mark.parametrize(
    "value",
    [
        "ftp://example.com/",
        "file:///tmp/a",
        "about:blank",
        "http://localhost",
        "https://foo.local",
        "https://172.16.0.1",
        "http://192.168.1.1",
        "https://127.1",
        "https://0177.0.0.1",
        "http://169.254.169.254",
        "http://0.0.0.0",
        "http://[::]",
        "http://[::1]/",
        "https://[::ffff:127.0.0.1]",
        "http://[64:ff9b::7f00:1]",
        "https://example.org:444/",
        "http://user:secret@example.org",
        "https://example.org\\path",
        "http://example.org:bad",
        "http://example.org:",
        "localhost:8080",
        "mailto:foo@example.org",
        "not a domain",
    ],
)
def test_only_standard_public_addresses(value):
    with pytest.raises(InvalidURL):
        normalize_url(value)


def test_normalization_and_domain_boundaries():
    assert normalize_url("Example.org/foo?size=XL#frag") == "https://example.org/foo?size=XL"
    assert normalize_url("https://example.org:443") == "https://example.org/"
    assert (
        normalize_url("example.org/a?b=https://example.com") == "https://example.org/a?b=https://example.com"
    )
    assert normalize_url("example.org/é") == "https://example.org/%C3%A9"
    assert domain("https://shop.company.co.uk/") == "company.co.uk"
    assert domain("https://alice.github.io") != domain("https://bob.github.io")
    assert domain("") == ""


def test_mixed_dns_aborts_before_an_http_connection(monkeypatch):
    def lookup(*args, **kwargs):
        return [(0, 0, 0, "", (ip, 443)) for ip in ["1.1.1.1", "10.0.0.1"]]

    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    monkeypatch.setattr(network.urllib3, "HTTPSConnectionPool", lambda *a, **kw: pytest.fail("connection"))
    with pytest.raises(InvalidURL):
        network.fetch(HOME)


@pytest.mark.parametrize("target", ["http://127.0.0.1/private", "file:///read", "https://example.org:888/"])
def test_redirect_revalidated_before_each_hop(monkeypatch, target):
    seen = []

    def redirect(url, *args):
        seen.append(url)
        return Page(url, 302, b""), target

    monkeypatch.setattr(network, "_get", redirect)
    with pytest.raises(InvalidURL):
        network.fetch(HOME)
    assert seen == [HOME]


def test_redirect_loop_and_cross_origin_asset(monkeypatch):
    monkeypatch.setattr(network, "_get", lambda url, *args: (Page(url, 302, b""), "/other"))
    with pytest.raises(ReadError, match="redirects"):
        network.fetch(HOME)
    monkeypatch.setattr(
        network, "_get", lambda url, *args: (Page(url, 302, b""), "https://other.example.org/app.js")
    )
    with pytest.raises(InvalidURL, match="same-origin"):
        network.fetch(HOME, origin=HOME)


def test_reader_connects_to_checked_address_and_bounds_body(monkeypatch):
    seen = []

    class Pool:
        def __init__(self, host, port, **options):
            assert host == "1.1.1.1" and port == 443
            assert options["assert_hostname"] == options["server_hostname"] == "shop.example.org"

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def urlopen(self, method, path, **options):
            assert options["headers"]["Host"] == "shop.example.org"
            assert not options["redirect"] and not options["retries"]
            seen.append((method, path))
            return self

        status = 200
        headers = network.urllib3.HTTPHeaderDict({"Content-Type": "text/html"})

        def stream(self, *args, **kwargs):
            yield b"1234"
            yield b"5678"

    monkeypatch.setattr(network, "_addresses", lambda *args: ["1.1.1.1"])
    monkeypatch.setattr(network.urllib3, "HTTPSConnectionPool", Pool)
    with pytest.raises(ReadError, match="too large"):
        network.fetch(HOME, limit=7)
    assert network.fetch(HOME, limit=8).text == "12345678"
    assert seen == [("GET", "/bag"), ("GET", "/bag")]


def test_chromium_replays_scripts_without_cross_site_data_or_writes(monkeypatch):
    seen = []

    def fake(url, **options):
        seen.append(url)
        return Page(
            url, 200, b"document.querySelector('p').textContent='Now in stock for $50';", "text/javascript"
        )

    monkeypatch.setattr(network, "fetch", fake)
    rendered = network.render(
        Page(
            HOME,
            200,
            b"""<body><p>Please wait</p>
      <script src="/prices.js"></script>
      <script>
        fetch('/write', {method:'POST'}).catch(()=>{});
        fetch('https://other.example.org/private').catch(()=>{});
        fetch('http://127.0.0.1:4620/private').catch(()=>{});
      </script></body>""",
        )
    )
    assert "$50" in rendered.text and "Now in stock" in rendered.html
    assert seen == ["https://shop.example.org/prices.js"]
    assert "skipped" in rendered.note


def test_only_the_local_draft_can_complete_checkout(tmp_path, monkeypatch):
    monkeypatch.setattr(product_page, "PRODUCTS", tmp_path)
    item = product_page.create(
        product_page.Product(name="Example", description="A test pack for users.", price="$40"),
        base_url="http://127.0.0.1:4620",
    )
    start = item["url"]
    assert outcome.order_possible(start)
    assert not outcome.order_possible(start.replace("127.0.0.1:4620", "other.example.org"))
    assert not outcome.order_possible("https://shop.example.org/?redirect=/api/products/demo/")
    assert not outcome.order_possible("http://localhost:3000/api/products/demo/")
    local = shop_browser.Replay(start)
    assert local.local(start + "order") is None
    assert local.local(start.replace(item["id"], "another")) is None
    assert local.local("http://127.0.0.1:4620/api/visibility/audits") is None
    monkeypatch.setattr(network, "fetch", lambda *a, **k: pytest.fail("outside request"))
    with sync_playwright() as pw:
        browser, context = shop_browser.open_shop(pw, start)
        pg = context.new_page()
        pg.goto(start)
        for target in ("Add to cart", "Checkout", "Place order"):
            pg.get_by_text(target, exact=True).first.click(timeout=2000)
        assert "Order placed" in pg.locator("body").inner_text()
        browser.close()


def test_public_shopper_replay_limits_navigation_and_blocks_submissions(monkeypatch):
    seen = []

    def fake(url, **options):
        seen.append(url)
        return Page(
            url,
            200,
            b"""<html><body><p>Item</p>
        <a href="/details">Details</a>
        <button onclick="window.active=true">Buy now</button>
        <script>fetch('/write',{method:'POST'}).catch(()=>{});</script></body></html>""",
        )

    monkeypatch.setattr(network, "fetch", fake)
    replay = shop_browser.Replay(HOME)
    for url in (
        "https://other.example.net/page",
        "http://127.0.0.1:4620/api/products/item/",
        HOME + "/checkout",
        HOME + "?add-to-cart=1",
        HOME + "/%70urchase",
    ):
        assert replay.public(url, "document") is None
    with sync_playwright() as pw:
        browser, context = shop_browser.open_shop(pw, HOME)
        pg = context.new_page()
        pg.goto(HOME)
        pg.get_by_text("Buy now").click(timeout=2000)
        assert not pg.evaluate("window.active")
        pg.get_by_text("Details").click(timeout=2000)
        assert pg.url == "https://shop.example.org/details"
        browser.close()
    assert seen == [HOME, "https://shop.example.org/details"]
