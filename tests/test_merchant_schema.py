"""Merchant data constraints, independent of seller or provider account access."""

from __future__ import annotations

import csv
import io
import json

import pytest
from pydantic import ValidationError

from b2a.visibility import catalog
from b2a.visibility.feed import FeedRow

SHOP = "https://store.example.com"
ROW = {
    "item_id": "0001",
    "title": "Carry bag",
    "description": "A reusable travel bag.",
    "brand": "Tide",
    "seller_name": "Carry Store",
    "image_url": SHOP + "/carry.jpg",
    "url": SHOP + "/carry",
    "price": "99.00 USD",
    "availability": "in_stock",
}
VARIANT = {"listing_has_variations": True, "group_id": "BAGS", "variant_dict": {"color": "Blue"}}
CHECKOUT = {
    "seller_privacy_policy": SHOP + "/privacy",
    "seller_tos": SHOP + "/terms",
    "is_eligible_checkout": True,
}
SAMPLES = {
    **ROW,
    **VARIANT,
    **CHECKOUT,
    "is_eligible_search": True,
    "target_countries": ["US"],
    "store_country": "US",
    "gtin": "036000291452",
    "offer_id": "0001-store",
    "mpn": "MS-01",
    "condition": "used",
    "product_category": "Bags > Travel",
    "material": "Canvas",
    "color": "Blue",
    "size": "M",
    "gender": "unisex",
    "age_group": "adult",
    "dimensions": {"length": "2", "width": "4", "unit": "in"},
    "weight": "0.5",
    "item_weight_unit": "kg",
    "additional_image_urls": [SHOP + "/extra.jpg"],
    "sale_price": "89.00 USD",
    "seller_url": SHOP + "/",
    "shipping_price": "0.00 USD",
    "accepts_returns": True,
    "return_deadline_in_days": 30,
    "return_policy": SHOP + "/returns",
    "review_count": 21,
    "star_rating": "4.75",
    "marketplace_seller": "Travel Market",
    "size_system": "US",
    "store_review_count": 120,
    "store_star_rating": "4.20",
    "accepts_exchanges": False,
    "is_digital": False,
    "is_ads_eligible": False,
    "ads_metadata": {"custom_label_0": "summer"},
}
ALTERNATES = {
    "shipping": "US::Parcel:4.00 USD",
    "length": "2",
    "width": "4",
    "height": "1",
    "dimensions_unit": "in",
}


def check(content, data=None):
    return catalog.check({"url": "", "data": data or {}}, catalog.CatalogInput(content=content))


def test_roundtrip_all_documented_names_and_preserve_opt_out():
    assert len(FeedRow.model_fields) == 53
    assert set(FeedRow.model_fields) == set(SAMPLES) | set(ALTERNATES)
    alternate = {k: v for k, v in SAMPLES.items() if k not in {"dimensions", "shipping_price"}}
    alternate.update(ALTERNATES)
    for item in (SAMPLES, alternate):
        result = check(json.dumps(item))
        assert result["rows"] == [item]
        assert "setup" in {x["field"] for x in result["issues"]}
        assert result["errors"] == 0
    denied = check(json.dumps(dict(ROW, is_eligible_search=False, is_ads_eligible=True)))
    assert denied["rows"][0]["is_eligible_search"] is False and denied["rows"][0]["is_ads_eligible"] is True
    assert {x["field"] for x in denied["issues"]} == {"setup", "is_eligible_search"}


@pytest.mark.parametrize(
    "bad",
    [
        {"title": "unknown"},
        {"description": "n/a"},
        {"mpn": "null"},
        {"seller_name": "-"},
        {"offer_id": "tbd"},
        {"condition": "unused"},
        {"gender": "unknown"},
        {"age_group": "teen"},
        {"size_system": "USA"},
        {"weight": 3, "item_weight_unit": "kg"},
        {"weight": "0", "item_weight_unit": "oz"},
        {"weight": "1.00"},
        {"item_weight_unit": "lb"},
        {"weight": "1", "item_weight_unit": "gram"},
        {"dimensions": {}},
        {"dimensions": {"length": "5", "unit": "in"}},
        {"dimensions": {"length": "-5", "width": "4", "unit": "in"}},
        {"dimensions": {"width": "3", "length": "7", "unit": "in", "other": "3"}},
        {"length": "1", "width": "2"},
        {"height": "1", "dimensions_unit": "ft"},
        {"dimensions_unit": "cm"},
        {"additional_image_urls": ["not a URL"]},
        {"seller_url": "javascript:invalid()"},
        {"sale_price": "99.00 USD"},
        {"sale_price": "101.01 USD"},
        {"sale_price": "0.00 USD"},
        {"sale_price": "1.00 GBP"},
        {"price": "3.001 USD"},
        {"shipping_price": "-1 USD"},
        {"shipping_price": "1 CAD"},
        {"shipping": "US:ground:1.00 USD"},
        {"shipping": "US::Ground:3.00 USD:2"},
        {"shipping": "US::Ground:3.00 USD", "shipping_price": "3.00 USD"},
        {"accepts_returns": False, "return_deadline_in_days": 2},
        {"return_deadline_in_days": 30},
        {"accepts_returns": True, "return_deadline_in_days": 0},
        {"accepts_returns": True, "return_deadline_in_days": "30"},
        {"return_policy": "https://localhost/internal"},
        {"review_count": -2},
        {"review_count": False},
        {"review_count": 0, "star_rating": "1.00"},
        {"review_count": 2, "star_rating": "5.01"},
        {"star_rating": "2.00"},
        {"store_star_rating": "4.60", "review_count": 55},
        {"store_review_count": 1, "store_star_rating": "6.00"},
        {"is_eligible_checkout": True},
        {"is_eligible_checkout": True, "seller_tos": SHOP + "/terms"},
        {**CHECKOUT, "is_eligible_search": False},
        {"is_eligible_search": "false"},
        {"is_ads_eligible": 1},
        {"ads_metadata": {"tag": 7}},
        {"ads_metadata": {"Name": "X", "name": "Y"}},
        {"is_digital": "true"},
        {"accepts_exchanges": 0},
        {"availability": "unknown-placeholder"},
        {**VARIANT, "color": "Green"},
        {**VARIANT, "variant_dict": {"Size": "13", "size": "12"}},
        {"availability_date": "2026-12-03"},
        {"unlisted_field": None},
    ],
)
def test_bad_data_never_makes_a_partial_export(bad):
    with pytest.raises(ValidationError):
        FeedRow.model_validate({**ROW, **bad})
    result = check(json.dumps(ROW) + "\n" + json.dumps({**ROW, "item_id": "0002", **bad}))
    assert not result["rows"] and result["errors"] > 0


@pytest.mark.parametrize("delimiter", [",", "\t"])
def test_delimited_record_matches_jsonl_with_embedded_newlines(delimiter):
    item = {**SAMPLES, "description": 'Two pockets, one zipper.\nLabeled "carry".'}
    stream = io.StringIO()
    writer = csv.writer(stream, delimiter=delimiter)
    writer.writerow(item)
    writer.writerow([v if isinstance(v, str) else json.dumps(v) for v in item.values()])
    writer.writerow(["too", "short"])
    result = check("\ufeff" + stream.getvalue())
    assert result["checked"] == 2 and result["issues"][0]["row"] == 4 and result["errors"] == 1
    assert not result["rows"]
    valid = check(stream.getvalue().rsplit("too", 1)[0])
    assert valid["rows"] == [item]
    assert valid["format"] == ("CSV" if delimiter == "," else "TSV")


@pytest.mark.parametrize(
    "key,value",
    [
        ("is_eligible_search", "False"),
        ("review_count", "ten"),
        ("variant_dict", "{a}"),
        ("dimensions", '{"unit":"in","unit":"ft"}'),
    ],
)
def test_invalid_csv_cell_reports_line(key, value):
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow([*ROW, key])
    writer.writerow([*ROW.values(), value])
    result = check(stream.getvalue())
    assert result["issues"][0]["row"] == 2 and not result["rows"]


@pytest.mark.parametrize("content", ["title,title\na,b", "item_id,title\n", 'id,description\n1,"unclosed'])
def test_reject_duplicate_headers_empty_and_unterminated_files(content):
    with pytest.raises(ValueError):
        check(content)


def test_cross_row_offers_price_and_aliases():
    rows = [
        {**ROW, "offer_id": "seller-item", "sale_price": "89.00 USD"},
        {**ROW, "item_id": "0002", "offer_id": "seller-item"},
    ]
    result = check(
        "\n".join(map(json.dumps, rows)), data={"item_id": "0001", "price": "89", "currency": "USD"}
    )
    assert [x["field"] for x in result["issues"]] == ["offer_id"]
    mix = dict(
        ROW,
        id="overridden",
        sku="other",
        enable_search=False,
        is_eligible_search=True,
        is_ads_eligible=False,
        is_eligible_ads=True,
        enable_checkout=False,
        is_eligible_checkout=True,
        accepts_returns=True,
        return_window=10,
        return_deadline_in_days=2,
    )
    result = check(json.dumps(mix))
    row = result["rows"][0]
    assert row["item_id"] == "0001" and row["return_deadline_in_days"] == 10
    assert not any(row[k] for k in ("is_eligible_search", "is_eligible_checkout", "is_ads_eligible"))
    assert result["warnings"] >= 5
    mixed = dict(
        ROW,
        **VARIANT,
        custom_variant1_category="color",
        custom_variant1_option="Red",
        dimensions=SAMPLES["dimensions"],
        **ALTERNATES,
    )
    assert FeedRow(**mixed).row()["variant_dict"] == {"color": "Blue"}
    assert "length" not in FeedRow(**mixed).row()
    with pytest.raises(ValidationError):
        FeedRow(**{**mixed, "variant_dict": {}})


def test_legacy_groups_and_explicit_defaults():
    item = {k: v for k, v in ROW.items() if k != "item_id"}
    legacy = dict(
        item,
        sku="0001",
        item_group_id="BAGS",
        listing_has_variations=True,
        Custom_variant1_category="color",
        Custom_variant1_option="Blue",
        custom_variant2_category="size",
        custom_variant2_option="M",
    )
    row = FeedRow(**legacy).row()
    assert row["variant_dict"] == {"color": "Blue", "size": "M"} and row["group_id"] == "BAGS"
    assert row["target_countries"] == ["US"] and row["store_country"] == "US"
    assert "shipping_price" not in row and "accepts_returns" not in row
    assert FeedRow(**dict(ROW, shipping_price="0 USD", price="9.1 USD")).row()["shipping_price"] == "0.00 USD"
    assert FeedRow(**dict(ROW, price="9.1 USD")).row()["price"] == "9.10 USD"
