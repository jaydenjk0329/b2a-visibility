# Checking a merchant file

Open **Product feed** on a product audit. The editor saves one row in the report. **Check a multi-item file** runs a temporary validation and leaves that saved row unchanged. The checker accepts the 53 named fields in the [OpenAI product file reference](https://developers.openai.com/commerce/specs/file-upload/products) reviewed on December 13, 2026. It uses the standard US market and USD. Only the file checker and the row API accept every field. The visual editor focuses on common fields.

Shortlist sends nothing to a merchant platform. A format check cannot verify account setup, indexing, seller approval, image reachability, live prices or the outcome of an order. Resolve errors before export. Read warnings before using the output.

## Input and download

- Use UTF-8 JSONL, CSV or TSV up to 2 MB and 500 items. Each JSONL line must contain one object. For delimited files use a header, unique column names, standard quoting and one product per record. Put option maps, nested dimensions and arrays in JSON inside quoted cells.
- Keep identifiers as strings. A spreadsheet can lose leading zeros before export. Use JSON booleans or lowercase `true` and `false` in delimited cells. Leave optional cells empty when the value is unknown. A zero shipping charge explicitly means free shipping.
- Correct errors at the reported lines. One invalid item blocks download of the whole file. The checker shows up to 100 issues. The normalized download is JSONL. Missing US market fields are filled in, prices are padded to cents and compatibility names are normalized. Preserve the source file.
- Shortlist compares the saved page’s information only for rows matching its URL or item ID. A matching sale amount takes precedence for that comparison. No other catalog pages or images are fetched.

## Field coverage

| Purpose | Named fields | Checks and limits |
| --- | --- | --- |
| Item | `item_id`, `title`, `description`, `url`, `brand`, `seller_name`, `image_url`, `price`, `availability` | Supply all nine. Use factual plain text. Prices must be positive USD amounts. Use the defined stock states. A missing status fails and explicit `unknown` raises a warning. |
| Market | `target_countries`, `store_country` | Both appear on export. Shortlist supports `["US"]` and `US` only. |
| Search | `is_eligible_search` | The provider default is eligible when omitted. An explicit false survives export. Resolve a simultaneous checkout opt-in before downloading. |
| Variants | `group_id`, `listing_has_variations`, `variant_dict` | Submit a distinct child ID per option set, one stable parent and consistent option keys across siblings. Make top-level attributes agree with the selected options. |
| Trade identifiers | `offer_id`, `gtin`, `mpn` | Unique offer ID, GTIN length and check digit, duplicate trade identifiers and branded part numbers. Confirm actual assignments and stability across uploads separately. |
| Attributes | `condition`, `product_category`, `material`, `color`, `size`, `gender`, `age_group` | Use current item values and the applicable enumerations. A category path should describe this item. |
| Measurements | `dimensions`, `length`, `width`, `height`, `dimensions_unit`, `weight`, `item_weight_unit` | Give at least two positive axes with one unit. A structured dimensions object takes priority over separate axes. Weight needs a unit. Use decimal strings. |
| Media and promotion | `additional_image_urls`, `sale_price`, `seller_url` | Use absolute links. A sale must be positive and below the regular price. Refresh the file when a promotion changes. |
| Fulfillment | `shipping_price`, `shipping` | Use one representation per charge. The configured tuple includes country, region, service and price. Preserve the region position if blank. Confirm support with the provider. |
| Returns | `accepts_returns`, `return_deadline_in_days`, `return_policy` | Only an explicitly returnable item can have a positive return window. A policy link alone leaves acceptance unspecified. |
| Reviews | `review_count`, `star_rating` | Use a nonnegative integer count and a two-decimal rating from 0 to 5 with a positive count from the same population. |
| Configured options | `marketplace_seller`, `size_system`, `store_review_count`, `store_star_rating`, `accepts_exchanges`, `is_digital` | Confirm account support. Distinguish the marketplace from the seller, and store reviews from product reviews. |
| Ads | `is_ads_eligible`, `ads_metadata` | Independent of search. Confirm filter keys and account defaults. |
| Checkout | `is_eligible_checkout`, `seller_privacy_policy`, `seller_tos` | An opt-in requires search eligibility and both public policy links. The merchant must complete provider onboarding separately. |

## Compatibility and local limits

Use one name for each value. The checker imports older item, group, return and eligibility names, plus up to three legacy option pairs. The [normalization order](../b2a/visibility/feed.py) follows the reference. Catalog warnings identify competing names and the value that took precedence. Use a single explicit variant map when possible.

Shortlist deliberately rejects inconsistent rows that a provider might instead ignore or default. Local bounds include 60,000 characters per row, 120 header columns, 20 option entries, 50 additional images and 50 ad metadata entries. Item titles above 150 characters receive a review note and the editor caps them at 250. Descriptions are capped at 5,000. Dates, raw reviews and arbitrary fields cannot schedule updates, enforce restrictions or expand the contract.

The [schema tests](../tests/test_merchant_schema.py) exercise round trips, incorrect combinations, aliases, quoting and group consistency. The [browser tests](../tests/test_workspace.py) cover saving, reloading, correcting and downloading.
