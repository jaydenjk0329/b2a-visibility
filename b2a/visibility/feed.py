"""Prepare one US direct-merchant discovery row, without submitting a feed."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from .network import normalize_url

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=250)]


class FeedRow(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    item_id: Name
    title: Name
    description: str = Field(min_length=1, max_length=5000)
    url: str
    image_url: str
    brand: Name
    seller_name: Name
    availability: Literal["in_stock", "out_of_stock", "pre_order", "backorder", "unknown"]
    price: str = Field(max_length=32)
    target_countries: tuple[Literal["US"]] = ("US",)
    store_country: Literal["US"] = "US"
    gtin: str | None = None
    mpn: Name | None = None
    listing_has_variations: bool = Field(False, strict=True)
    group_id: Name | None = None
    variant_dict: dict[Name, Name] | None = Field(None, max_length=20)

    @field_validator("url", "image_url")
    @classmethod
    def link(cls, value: str):
        return normalize_url(value, auto_scheme=False)

    @field_validator("brand", "seller_name", "item_id")
    @classmethod
    def known(cls, value: str):
        if value.casefold() in {"none", "n/a", "unknown", "tbd", "null", "-", "placeholder"}:
            raise ValueError("Replace the placeholder with the actual value.")
        return value

    @field_validator("description", "title")
    @classmethod
    def plain(cls, value: str):
        if re.search(r"</?[a-zA-Z][^>]*>", value):
            raise ValueError("Remove HTML and enter plain text.")
        return value

    @field_validator("price")
    @classmethod
    def money(cls, value: str):
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})? USD", value):
            raise ValueError("Use a US dollar amount like 79.99 USD.")
        if Decimal(value.split()[0]) <= 0:
            raise ValueError("The regular price must be positive.")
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

    @field_validator("variant_dict", mode="before")
    @classmethod
    def distinct_keys(cls, value):
        if isinstance(value, dict) and len({str(k).strip().casefold() for k in value}) != len(value):
            raise ValueError("Use each variant option name once.")
        return value

    @model_validator(mode="after")
    def variant(self):
        if self.listing_has_variations:
            if not self.group_id or self.group_id == self.item_id or not self.variant_dict:
                raise ValueError("Use a distinct parent ID and at least one option for a variant.")
        elif self.group_id is not None or self.variant_dict is not None:
            raise ValueError("Enable variants before adding option fields.")
        return self

    def row(self) -> dict:
        return self.model_dump(mode="json", exclude_none=True)
