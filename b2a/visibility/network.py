"""Small, bounded public-page reader shared by all visibility checks.

Resolve once per hop, connect to the selected IP and keep the hostname for
TLS verification and HTTP. Chromium only receives replayed responses.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

import certifi
import tldextract
import urllib3

from . import assets

_extract = tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None, include_psl_private_domains=True)
USER_AGENT = "ShortlistAudit/1.0 (+https://github.com/jaydenjk0329/b2a-visibility)"
MAX_PAGE = 3_000_000
REDIRECTS = {301, 302, 303, 307, 308}


class InvalidURL(ValueError):
    """The request is outside the public web."""


class ReadError(Exception):
    """An expected problem reading an otherwise valid target."""


def registered_site(host: str) -> str:
    """The registrable domain with public and privately hosted suffixes recognized."""
    return _extract(host).top_domain_under_public_suffix


def domain(url: str) -> str:
    """Group subdomains, keeping separate hosted tenants and country suffixes."""
    try:
        host = urlsplit(url).hostname or ""
    except ValueError:
        return ""
    return registered_site(host) or host.removeprefix("www.")


def _global(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    if ip.version == 6:
        if ip.ipv4_mapped:
            return _global(str(ip.ipv4_mapped))
        # Exclude IPv4 tunnels, NAT64 and local scope IDs.
        if ip.sixtofour or ip.teredo or ip.scope_id or ip in ipaddress.ip_network("64:ff9b::/96"):
            return False
    return ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.is_loopback or ip.is_link_local)


def normalize_url(value: str, *, auto_scheme: bool = True) -> str:
    raw = value.strip()
    if auto_scheme and not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", raw):
        raw = "https://" + raw
    if not raw or len(raw) > 2500 or re.search(r"[\s\\\x00-\x1f\x7f]", raw):
        raise InvalidURL("Check the address for spaces, line breaks or other invalid characters.")
    try:
        parts = urlsplit(raw)
        host = (parts.hostname or "").rstrip(".").encode("idna").decode("ascii").lower()
        port = parts.port
    except (ValueError, UnicodeError):
        raise InvalidURL("Enter a valid public web address.") from None
    if (
        parts.scheme not in ("http", "https")
        or not host
        or "@" in parts.netloc
        or "%" in host
        or parts.netloc.endswith(":")
    ):
        raise InvalidURL("Use an HTTP or HTTPS address without sign-in details.")
    if port is not None and port != (443 if parts.scheme == "https" else 80):
        raise InvalidURL("Only standard public HTTP and HTTPS ports are supported.")
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        labels = host.split(".")
        if (
            len(labels) < 2
            or len(host) > 253
            or re.fullmatch(r"(?:[0-9]+|0x[0-9a-f]+)", labels[-1])
            or labels[-1] in {"internal", "localhost", "local", "lan", "home", "arpa", "onion"}
            or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels)
        ):
            raise InvalidURL("Use a public website with a domain like example.com.")
    else:
        if not _global(host):
            raise InvalidURL("This address is private or reserved. Try a public page or paste your copy.")
        if addr.version == 6:
            host = f"[{host}]"
    path = quote(parts.path or "/", safe="/:@-._~!$&'()*+,;=%")
    query = quote(parts.query, safe="/?:@-._~!$&'()*+,;=%")
    addr = urlunsplit((parts.scheme, host, path, query, ""))
    if len(addr) > 2500:
        raise InvalidURL("This address is too long. Use a shorter page URL.")
    return addr


def _addresses(host: str, port: int) -> list[str]:
    try:
        results = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError:
        raise ReadError(
            "We couldn’t find that domain. Check the spelling or paste your product copy."
        ) from None
    addresses = list(dict.fromkeys(row[4][0] for row in results))
    if not addresses or not all(_global(ip) for ip in addresses):
        raise InvalidURL(
            "This domain points to a private or reserved address. Try a public page or paste your copy."
        )
    return sorted(addresses, key=lambda ip: ":" in ip)


@dataclass(frozen=True)
class Page:
    url: str
    status: int
    body: bytes
    content_type: str = "text/html"
    robots_headers: tuple[str, ...] = ()
    cache_control: str = ""

    @property
    def text(self) -> str:
        charset = re.search(r"charset=['\"]?([\w-]+)", self.content_type, re.I)
        try:
            return self.body.decode(charset[1] if charset else "utf-8-sig", errors="replace")
        except (LookupError, UnicodeError):
            return self.body.decode("utf-8", errors="replace")


def _get(url: str, deadline: float, limit: int) -> tuple[Page, str]:
    parts = urlsplit(url)
    host = parts.hostname
    secure = parts.scheme == "https"
    port = 443 if secure else 80
    addresses = _addresses(host, port)
    for ip in addresses[:2]:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        pool = (
            urllib3.HTTPSConnectionPool(
                ip,
                port,
                server_hostname=host,
                assert_hostname=host,
                cert_reqs="CERT_REQUIRED",
                ca_certs=certifi.where(),
            )
            if secure
            else urllib3.HTTPConnectionPool(ip, port)
        )
        try:
            with pool:
                path = urlunsplit(("", "", parts.path, parts.query, ""))
                with pool.urlopen(
                    "GET",
                    path,
                    headers={
                        "Host": parts.netloc,
                        "User-Agent": USER_AGENT,
                        "Accept": "*/*",
                        "Accept-Encoding": "identity",
                        "Connection": "close",
                    },
                    timeout=urllib3.Timeout(
                        total=remaining, connect=min(remaining, 4), read=min(remaining, 4)
                    ),
                    retries=False,
                    redirect=False,
                    preload_content=False,
                ) as response:
                    headers = response.headers
                    data = bytearray()
                    if response.status == 200:
                        for part in response.stream(64_000, decode_content=True):
                            if time.monotonic() > deadline:
                                raise ReadError(
                                    "The site took too long to respond. Try again or paste your copy."
                                )
                            if len(data) + len(part) > limit:
                                raise ReadError(
                                    "The page is too large to inspect in one pass. Try a product page or paste the copy."
                                )
                            data.extend(part)
                    return Page(
                        url,
                        response.status,
                        bytes(data),
                        headers.get("Content-Type", ""),
                        tuple(headers.getlist("X-Robots-Tag")),
                        headers.get("Cache-Control", ""),
                    ), headers.get("Location", "")
        except (OSError, urllib3.exceptions.HTTPError):
            continue
    raise ReadError("Couldn’t load this page. Check that it opens publicly, or paste your product copy.")


def fetch(
    url: str,
    *,
    timeout: float = 9,
    limit: int = MAX_PAGE,
    origin: str = "",
    allowed: Callable[[str], bool] | None = None,
) -> Page:
    deadline = time.monotonic() + timeout
    url = normalize_url(url)
    for _ in range(6):
        if origin and urlsplit(url)[:2] != urlsplit(origin)[:2]:
            raise InvalidURL("Only same-origin resources can be replayed.")
        if allowed and not allowed(url):
            raise InvalidURL("Navigation is outside the permitted site.")
        response, location = _get(url, deadline, limit)
        if response.status not in REDIRECTS or not location:
            return response
        try:
            next_url = urljoin(url, location)
        except ValueError:
            raise ReadError("This page redirected to an invalid address.") from None
        url = normalize_url(next_url, auto_scheme=False)
    raise ReadError("Too many redirects. Try the final product URL.")


@dataclass
class Render:
    html: str = ""
    text: str = ""
    note: str = ""
    restrictions: tuple[str, ...] = ()
    shadow_links: tuple[tuple[str, str], ...] = ()
    observation_ms: int | None = None
    late_text: bool = False
    script_errors: int = 0
    narrow_overflow: int | None = None
    responsive_meta: bool | None = None
    assets: tuple[dict, ...] = ()


def isolated_browser(pw):
    """Route all HTTP through explicit handlers. Disable direct browser network access."""
    browser = pw.chromium.launch(
        args=[
            "--disable-dev-shm-usage",
            "--disable-background-networking",
            "--host-resolver-rules=MAP * ~NOTFOUND",
            "--disable-quic",
            "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
        ],
        proxy={"server": "http://127.0.0.1:1", "bypass": "<-loopback>"},
        timeout=7000,
    )
    context = browser.new_context(
        service_workers="block",
        accept_downloads=False,
        user_agent=USER_AGENT,
        viewport={"width": 1280, "height": 800},
    )
    context.route_web_socket("**/*", lambda route: route.close())
    return browser, context


# Keep immediate pages quick. Pages that import scripts, schedule work, or
# fetch data get a second real-time observation inside the same resource cap.
_ASYNC = re.compile(
    rb"\b(?:setTimeout|setInterval|requestAnimationFrame|requestIdleCallback|fetch|import)\s*\("
    rb"|<script\b[^>]{0,500}?\b(?:src\s*=|type\s*=\s*['\"]?module)",
    re.I,
)


def render(page: Page, *, allowed: Callable[[str], bool] | None = None) -> Render:
    """Replay the original response in a fresh, network-isolated context.

    A bounded number of same-origin, read-only resources are fulfilled through
    fetch(). No remote page drives an unrestricted browser in an audit.
    """
    from playwright.sync_api import sync_playwright

    try:
        with sync_playwright() as pw:
            browser, context = isolated_browser(pw)
            tab = context.new_page()
            deadline = time.monotonic() + 6
            resources, served, skipped = 0, False, 0
            observed_assets = {}
            frozen = False
            errors = 0

            def count_error(_error):
                nonlocal errors
                errors += 1

            tab.on("pageerror", count_error)

            def replay(route):
                nonlocal resources, served, skipped
                request = route.request
                if frozen:
                    route.abort()
                    return
                if not served and request.resource_type == "document" and request.frame == tab.main_frame:
                    served = True
                    route.fulfill(body=page.body, content_type=page.content_type or "text/html")
                    return
                if request.resource_type not in {"script", "stylesheet", "xhr", "fetch"}:
                    route.abort()
                    return
                remaining = deadline - time.monotonic()
                if (
                    request.method == "GET"
                    and remaining > 0
                    and resources < 18
                    and urlsplit(request.url)[:2] == urlsplit(page.url)[:2]
                ):
                    resources += 1
                    try:
                        asset = fetch(
                            request.url,
                            origin=page.url,
                            timeout=min(remaining, 2),
                            limit=1_000_000,
                            allowed=allowed,
                        )
                        if asset.status == 200:
                            if request.resource_type in {"script", "stylesheet"}:
                                observed_assets[request.url] = assets.observe(
                                    request.url, request.resource_type, asset.body, asset.cache_control
                                )
                            route.fulfill(
                                body=asset.body, content_type=asset.content_type or "application/octet-stream"
                            )
                            return
                    except (ReadError, ValueError):
                        pass
                skipped += 1
                route.abort()

            context.route("**/*", replay)
            tab.goto(page.url, wait_until="domcontentloaded", timeout=8500)
            started = time.monotonic()
            tab.wait_for_timeout(600)
            early = tab.locator("body").inner_text(timeout=1700)[:150_000]
            if _ASYNC.search(page.body):
                wait = min(deadline, started + 3.35) - time.monotonic()
                if wait > 0:
                    tab.wait_for_timeout(wait * 1000)
            observed = round((time.monotonic() - started) * 1000)
            text = tab.locator("body").inner_text(timeout=1700)[:150_000]
            html = tab.locator("html").evaluate("(el) => el.outerHTML.slice(0, 3000000)", timeout=1700)
            # outerHTML omits open shadow trees. Playwright's CSS locator
            # reaches them without following links or triggering interaction.
            shadow_links = tab.locator("a[href]").evaluate_all("""
                nodes => nodes.filter(node => node.getRootNode() instanceof ShadowRoot)
                    .slice(0, 100).map(node => [node.textContent.slice(0,130), (node.getAttribute("href") || "").slice(0,2501)])
            """)
            # Capture the publication snapshot first. The narrow layout check
            # must neither request additional URLs nor change the offer under test.
            frozen = True
            page_errors = errors
            overflow = viewport = None
            try:
                tab.set_viewport_size({"width": 390, "height": 844})
                tab.wait_for_timeout(85)
                layout = tab.locator("html").evaluate(
                    """el => ({
                    extra: Math.max(0, el.scrollWidth - el.clientWidth),
                    viewport: !!document.querySelector('meta[name="viewport" i]')
                })""",
                    timeout=1100,
                )
                if (
                    isinstance(layout, dict)
                    and type(layout.get("extra")) is int
                    and type(layout.get("viewport")) is bool
                ):
                    overflow = max(0, min(layout["extra"], 100000))
                    viewport = layout["viewport"]
            except Exception:
                # A failed optional resize must not discard the original snapshot.
                pass
            browser.close()
            note = f"Limited render skipped {skipped} script, style or data requests." if skipped else ""
            return Render(
                html,
                text,
                note,
                shadow_links=tuple((label, href) for label, href in shadow_links),
                observation_ms=observed,
                late_text=early != text,
                script_errors=page_errors,
                narrow_overflow=overflow,
                responsive_meta=viewport,
                assets=tuple(observed_assets.values()),
            )
    except Exception:
        return Render(note="Browser comparison unavailable. The audit used the initial HTML.")
