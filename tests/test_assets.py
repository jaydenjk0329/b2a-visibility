"""Cache hints use only the renderer's normal, permitted responses."""

import json

import pytest

from b2a.visibility import assets, network, storage
from b2a.visibility.audit import Brief, analyze

PAGE = "https://shop.example.org/bag"
FILE = "https://shop.example.org/app.js"


@pytest.mark.parametrize(
    "policy,warning,description",
    [
        ("", False, "max-age unknown"),
        ("public, MAX-AGE=604800", True, "max-age=604800"),
        ('Max-age = "31536000"', True, "max-age=31536000"),
        ("max-age=604799", False, "max-age=604799"),
        ("immutable", True, "immutable"),
        ("public, max-age=7200, immutable", True, "immutable"),
        ("max-age=0, immutable", False, "max-age=0"),
        ("no-cache, max-age=31536000", False, "no-cache"),
        ("no-store, immutable", False, "no-store"),
        ("s-maxage=31536000", False, "max-age unknown"),
        ('private="Cookie, immutable, Path", max-age=30', False, "max-age=30"),
        ("max-age=31536000, max-age=0", True, "ambiguous"),
        ("max-age=five", True, "ambiguous"),
    ],
)
def test_inspects_client_cache_policy_without_promising_a_crawler_copy(policy, warning, description):
    sample = assets.observe(FILE, "script", b"example", policy)
    assert sample["long"] == warning and description in sample["policy"]
    assert assets.evidence([sample])["state"] == ("review" if warning else "located")


@pytest.mark.parametrize(
    "filename,hint",
    [
        ("app.2bb85551.js", True),
        ("index-DFx82nPP.css", True),
        ("deadbeef.mjs", True),
        ("main.min.js", False),
        ("component-library.bundle.js", False),
        ("app.css?v=45abd935", False),
        ("a.js?token=Private", False),
    ],
)
def test_filename_is_only_a_hint(filename, hint):
    sample = assets.observe(PAGE + "/" + filename, "script", b"example", "max-age=604800")
    assert sample["fingerprint"] is hint and "Private" not in json.dumps(sample)
    assert assets.evidence([sample])["state"] == ("located" if hint else "review")


def test_replay_inspects_existing_assets_without_more_requests_or_stored_response_content(monkeypatch):
    seen = []
    js = FILE + "?key=SecretToken"
    css = "https://shop.example.org/app.2bb85551.css"
    price = "https://shop.example.org/price"
    original = network.Page(
        PAGE,
        200,
        b"""<link rel="stylesheet" href="/app.2bb85551.css"><h1>Bag</h1>
        <script src="/app.js?key=SecretToken"></script>
        <script>fetch('/price')</script><script src="https://other.example.org/x.js"></script>""",
    )

    def fetch(url, **options):
        seen.append(url)
        assert options.get("origin") == PAGE
        body, mime = {
            css: (b"h1 {color: blue}", "text/css"),
            js: (b"const fixtureText = 'keep this out';", "text/javascript"),
            price: (b"35", "application/json"),
        }[url]
        return network.Page(url, 200, body, mime, cache_control="max-age=31536000")

    monkeypatch.setattr(network, "fetch", fetch)
    render = network.render(original)
    assert sorted(seen) == sorted([js, css, price])
    assert len(render.assets) == 2
    report = analyze(Brief(url=PAGE), original, rendered=render)
    row = next(r for r in report["publisher"] if r["id"] == "assets")
    assert row["state"] == "review"
    assert "app.js" in row["excerpts"][1] and "query omitted" in row["excerpts"][1]
    assert "app.2bb85551.css" in row["excerpts"][2]
    assert all(
        x not in json.dumps([row, report["assets"]]) for x in ("SecretToken", "keep this out", "#price")
    )
    assert "app.js" not in json.dumps(report["checks"])


def test_changed_bytes_at_matching_url_survive_history_without_affecting_score(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATABASE", tmp_path / "reports.sqlite")
    html = b"<h1>Bag</h1><p>A simple commuter bag for work.</p>"

    def visit(content, filename=FILE, url=PAGE):
        sample = assets.observe(filename, "script", content, "max-age=3600")
        result = analyze(
            Brief(url=PAGE), network.Page(url, 200, html), rendered=network.Render(assets=(sample,))
        )
        return storage.save(result)

    first = visit(b"one")
    again = visit(b"one")
    last = visit(b"two")
    cue = lambda r: next(row for row in r["publisher"] if row["id"] == "assets")
    assert cue(first)["state"] == cue(again)["state"] == "located"
    updated = cue(storage.get(last["id"]))
    assert updated["state"] == "review" and "different bytes" in updated["excerpts"][1]
    assert "1 changed" in updated["excerpts"][0]
    assert last["summary"] == first["summary"] and first["checks"] == last["checks"]
    assert "Compared with" not in cue(storage.get(first["id"]))["excerpts"][0]
    assert cue(visit(b"three", FILE + "?v=2"))["state"] == "located"
    assert cue(visit(b"four", FILE + "?v=2", PAGE + "?size=2"))["state"] == "located"
    assert not analyze(Brief(url=PAGE), network.Page(PAGE, 200, html))["assets"]
