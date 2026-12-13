"""Validate a US/USD product record locally. Eligibility and onboarding stay with the merchant."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StringConstraints,
    field_validator,
    model_validator,
)

from .network import normalize_url


def _known(value: str) -> str:
    if value.casefold() in {"none", "n/a", "unknown", "tbd", "null", "-", "placeholder"}:
        raise ValueError("Replace the placeholder with the actual value or omit an optional field.")
    return value


def _link(value: str) -> str:
    return normalize_url(value, auto_scheme=False)


def _money(value: str, *, allow_zero: bool = False) -> str:
    if not re.fullmatch(r"[0-9]{1,25}(?:\.[0-9]{1,2})? USD", value):
        raise ValueError("Use a US dollar amount like 79.99 USD.")
    amount = Decimal(value.split()[0])
    if amount == 0 and not allow_zero:
        raise ValueError("The item price must be positive.")
    return f"{amount:.2f} USD"


def _positive(value: str) -> str:
    if not re.fullmatch(r"\d+(?:\.\d+)?", value, re.ASCII) or Decimal(value) <= 0:
        raise ValueError("Use a positive decimal string without units.")
    return value


Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=250), AfterValidator(_known)
]
WebLink = Annotated[str, AfterValidator(_link)]
Measure = Annotated[str, StringConstraints(max_length=35), AfterValidator(_positive)]
Unit = Literal["in", "cm", "ft", "m", "mm"]
Count = Annotated[int, Field(ge=0, strict=True)]
Rating = Annotated[str, StringConstraints(pattern=r"^(?:[0-4]\.[0-9]{2}|5\.00)$")]
Price = Annotated[str, AfterValidator(_money)]


class Dimensions(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    unit: Unit
    length: Measure | None = None
    width: Measure | None = None
    height: Measure | None = None

    @model_validator(mode="after")
    def validate_axes(self):
        if sum(v is not None for v in (self.length, self.width, self.height)) < 2:
            raise ValueError("Provide at least two positive product dimensions and a unit.")
        return self


# Order follows the compatibility table, including the two enable_* exceptions.
ALIASES = {
    "item_id": ("item_id", "id", "sku"),
    "group_id": ("group_id", "item_group_id"),
    "is_eligible_search": ("enable_search", "is_eligible_search"),
    "is_eligible_checkout": ("enable_checkout", "is_eligible_checkout"),
    "is_ads_eligible": ("is_ads_eligible", "is_eligible_ads"),
    "return_deadline_in_days": ("return_window", "return_deadline_in_days"),
}
AXES = ("length", "width", "height", "dimensions_unit")
SETUP_FIELDS = {
    "shipping",
    "marketplace_seller",
    "size_system",
    "store_review_count",
    "store_star_rating",
    "accepts_exchanges",
    "is_digital",
    "is_ads_eligible",
    "ads_metadata",
    "is_eligible_checkout",
    "seller_privacy_policy",
    "seller_tos",
}


def _normalize(raw):
    if not isinstance(raw, dict):
        return raw
    values = raw.copy()
    for target, order in ALIASES.items():
        supplied = [v for k in order if (v := values.pop(k, None)) is not None]
        if supplied:
            values[target] = supplied[0]
    legacy = {}
    for i in range(1, 4):
        pair = []
        for suffix in ("category", "option"):
            key = f"Custom_variant{i}_{suffix}"
            pair.append(values.pop(key, values.pop(key.lower(), None)))
        if "variant_dict" in values or pair == [None, None]:
            continue
        key, value = pair
        if not isinstance(key, str) or not isinstance(value, str) or key in legacy:
            raise ValueError("Use distinct names and a value for each legacy variant option.")
        legacy[key] = value
    if legacy:
        values["variant_dict"] = legacy
    if values.get("dimensions") is not None:
        for key in AXES:
            values.pop(key, None)
    if values.get("listing_has_variations") is None:
        values.pop("listing_has_variations", None)
    return values


class FeedRow(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    item_id: Name
    title: Name
    description: Annotated[str, Field(min_length=1, max_length=5000), AfterValidator(_known)]
    url: WebLink
    image_url: WebLink
    brand: Name
    seller_name: Name
    availability: Literal["in_stock", "out_of_stock", "pre_order", "backorder", "unknown"]
    price: Price
    target_countries: tuple[Literal["US"]] = ("US",)
    store_country: Literal["US"] = "US"
    gtin: str | None = None
    mpn: Name | None = None
    listing_has_variations: bool = Field(False, strict=True)
    group_id: Name | None = None
    variant_dict: dict[Name, Name] | None = Field(None, max_length=20)

    offer_id: Name | None = None
    is_eligible_search: StrictBool | None = None
    condition: Literal["new", "refurbished", "used"] | None = None
    product_category: Annotated[str, Field(min_length=1, max_length=1000), AfterValidator(_known)] | None = (
        None
    )
    material: Name | None = None
    color: Name | None = None
    size: Name | None = None
    gender: Literal["male", "female", "unisex"] | None = None
    age_group: Literal["newborn", "infant", "toddler", "kids", "adult"] | None = None
    dimensions: Dimensions | None = None
    length: Measure | None = None
    width: Measure | None = None
    height: Measure | None = None
    dimensions_unit: Unit | None = None
    weight: Measure | None = None
    item_weight_unit: Literal["g", "kg", "oz", "lb"] | None = None
    additional_image_urls: list[WebLink] | None = Field(None, max_length=50)
    sale_price: Price | None = None
    seller_url: WebLink | None = None
    shipping_price: str | None = None
    shipping: Name | None = None
    accepts_returns: StrictBool | None = None
    return_deadline_in_days: Annotated[int, Field(strict=True, gt=0)] | None = None
    return_policy: WebLink | None = None
    review_count: Count | None = None
    star_rating: Rating | None = None

    marketplace_seller: Name | None = None
    size_system: Literal["US", "UK", "EU", "DE", "FR", "JP", "CN", "IT", "BR", "MEX", "AU"] | None = None
    store_review_count: Count | None = None
    store_star_rating: Rating | None = None
    accepts_exchanges: StrictBool | None = None
    is_digital: StrictBool | None = None
    is_ads_eligible: StrictBool | None = None
    ads_metadata: dict[Name, Name] | None = Field(None, max_length=50)
    is_eligible_checkout: StrictBool | None = None
    seller_privacy_policy: WebLink | None = None
    seller_tos: WebLink | None = None

    @model_validator(mode="before")
    @classmethod
    def compatibility(cls, raw):
        return _normalize(raw)

    @field_validator("description", "title")
    @classmethod
    def plain(cls, value: str):
        if re.search(r"</?[a-zA-Z][^>]*>", value):
            raise ValueError("Remove HTML and enter plain text.")
        return value

    @field_validator("shipping_price")
    @classmethod
    def charge(cls, value):
        return _money(value, allow_zero=True) if value is not None else value

    @field_validator("shipping")
    @classmethod
    def shipping_tuple(cls, value):
        if value is None:
            return value
        parts = value.split(":")
        if len(parts) != 4 or parts[0] != "US" or not parts[2].strip():
            raise ValueError("Use US:region:service:price, with an empty region if needed.")
        parts[3] = _money(parts[3], allow_zero=True)
        return ":".join(parts)

    @field_validator("additional_image_urls", mode="before")
    @classmethod
    def image_list(cls, value):
        if isinstance(value, str):
            return [part.strip() for part in value.split(",")]
        return value

    @field_validator("gtin")
    @classmethod
    def check_digit(cls, value: str | None):
        if value is None:
            return value
        if (
            len(value) not in {8, 12, 13, 14}
            or not re.fullmatch("[0-9]+", value)
            or sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(reversed(value))) % 10
        ):
            raise ValueError("Check the GTIN length and check digit, or omit it if unassigned.")
        return value

    @field_validator("variant_dict", "ads_metadata", mode="before")
    @classmethod
    def distinct_keys(cls, value):
        if isinstance(value, dict) and len({str(k).strip().casefold() for k in value}) != len(value):
            raise ValueError("Use each attribute name once.")
        return value

    @model_validator(mode="after")
    def relationships(self):
        if self.listing_has_variations:
            if not self.group_id or self.group_id == self.item_id or not self.variant_dict:
                raise ValueError("Use a distinct parent ID and at least one option for a variant.")
            for key, value in self.variant_dict.items():
                name = key.casefold()
                if name in {"color", "size", "material", "gender", "age_group", "condition"}:
                    direct = getattr(self, name)
                    if direct and direct.casefold() != value.casefold():
                        raise ValueError(f"Match {name} to the same option in variant_dict.")
        elif self.group_id is not None or self.variant_dict is not None:
            raise ValueError("Enable variants before adding option fields.")
        axes = sum(v is not None for v in (self.length, self.width, self.height))
        if (axes or self.dimensions_unit) and (axes < 2 or not self.dimensions_unit):
            raise ValueError("Use at least two dimensions with dimensions_unit.")
        if bool(self.weight) != bool(self.item_weight_unit):
            raise ValueError("Supply weight and item_weight_unit together.")
        if self.sale_price and Decimal(self.sale_price.split()[0]) >= Decimal(self.price.split()[0]):
            raise ValueError("Use a sale_price lower than the regular price.")
        if self.shipping is not None and self.shipping_price is not None:
            raise ValueError("Choose either shipping_price or a configured shipping tuple.")
        if self.return_deadline_in_days is not None and self.accepts_returns is not True:
            raise ValueError("A return window requires accepts_returns to be true.")
        if self.star_rating is not None and not self.review_count:
            raise ValueError("A product rating needs a positive review_count.")
        if self.store_star_rating is not None and not self.store_review_count:
            raise ValueError("A store rating needs a positive store_review_count.")
        if self.is_eligible_checkout:
            if self.is_eligible_search is False:
                raise ValueError("Search is disabled. Remove the checkout opt-in or set it to false.")
            if not self.seller_privacy_policy or not self.seller_tos:
                raise ValueError("Checkout needs both seller_privacy_policy and seller_tos.")
        return self

    def row(self) -> dict:
        return self.model_dump(mode="json", exclude_none=True)
