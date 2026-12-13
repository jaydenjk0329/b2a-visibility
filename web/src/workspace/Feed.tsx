import { useState, type FormEvent } from "react";
import { CheckCheck, Download, FileJson, Plus, Trash2 } from "lucide-react";
import {
  download,
  message,
  type FeedRow,
  type Report,
  type Settings,
  type Stock,
  type Update,
} from "./model";
import Catalog from "./Catalog";
import { Notice, SourceLinks } from "./UI";

const stocks: Record<Stock, string> = {
  in_stock: "In stock",
  out_of_stock: "Out of stock",
  pre_order: "Preorder",
  backorder: "Backorder",
  unknown: "Unknown",
};
function detected(report: Report): FeedRow {
  const d = report.data;
  const raw = d.availability?.toLowerCase().replace(/[\s_-]/g, "");
  const stock = (Object.keys(stocks) as Stock[]).find((x) => x.replace(/_/g, "") === raw);
  return {
    title: d.title || report.title,
    description: d.description || "",
    item_id: d.item_id || "",
    brand: d.brand || report.brand,
    seller_name: d.seller_name || "",
    price: d.currency === "USD" && d.price ? `${d.price} USD` : "",
    availability: stock || "unknown",
    url: report.url || d.url || "",
    image_url: d.image_url || "",
    gtin: d.gtin,
    mpn: d.mpn,
    store_country: "US",
    target_countries: ["US"],
    listing_has_variations: false,
  };
}
export function Feed({
  report,
  settings,
  update,
  busy,
}: {
  report: Report;
  settings: Settings;
  update: Update;
  busy: boolean;
}) {
  const [row, setRow] = useState(() => report.feed || detected(report));
  const [options, setOptions] = useState<[string, string][]>(() =>
    Object.entries(row.variant_dict || { color: "" })
  );
  const [error, setError] = useState("");
  const [edited, setEdited] = useState(!report.feed);
  function patch(changes: Partial<FeedRow>) {
    setRow((r) => ({ ...r, ...changes }));
    setEdited(true);
    setError("");
  }
  const field = (key: keyof FeedRow) => ({
    value: String(row[key] ?? ""),
    onChange: (e: { target: { value: string } }) => patch({ [key]: e.target.value }),
  });
  const optional = (key: keyof FeedRow) => ({
    value: String(row[key] ?? ""),
    onChange: (e: { target: { value: string } }) => patch({ [key]: e.target.value || undefined }),
  });
  const numberField = (key: "return_deadline_in_days" | "review_count") => ({
    value: row[key] ?? "",
    type: "number",
    step: 1,
    min: key === "review_count" ? 0 : 1,
    max: Number.MAX_SAFE_INTEGER,
    onChange: (e: { target: { value: string } }) =>
      patch({ [key]: e.target.value === "" ? undefined : Number(e.target.value) }),
  });
  async function save(e: FormEvent) {
    e.preventDefault();
    if (report.demo || busy) return;
    const attrs = Object.fromEntries(options.map(([k, v]) => [k.trim(), v.trim()]));
    if (row.listing_has_variations && Object.keys(attrs).length !== options.length) {
      setError("Give each variant option a distinct name.");
      return;
    }
    try {
      await update(
        "feed",
        {
          ...row,
          gtin: row.gtin?.trim() || undefined,
          mpn: row.mpn?.trim() || undefined,
          group_id: row.listing_has_variations ? row.group_id : undefined,
          variant_dict: row.listing_has_variations ? attrs : undefined,
        },
        "PUT"
      );
      setEdited(false);
      setError("");
    } catch (e) {
      setError(message(e));
    }
  }
  return (
    <div className="sl-stack">
      <div>
        <div className="sl-between">
          <h2>Product feed</h2>
          <span className="sl-small">US store · US delivery · USD</span>
        </div>
        <p className="sl-sub">
          Prepare a product row or check a JSONL, CSV or TSV file for OpenAI product discovery. Confirm the
          live offer before downloading. Nothing gets submitted.
        </p>
      </div>
      {report.demo && (
        <Notice>This example uses fictional data. Run a product audit to save and download a row.</Notice>
      )}
      {report.data.currency && report.data.currency !== "USD" && (
        <Notice>
          We found {report.data.currency} on the page. This editor supports US dollar offers only. Leave the
          price empty unless you have a US listing.
        </Notice>
      )}
      {!report.demo && <Catalog report={report} />}
      <form className="sl-card sl-stack feed-form" onSubmit={save}>
        <fieldset className="sl-stack" disabled={busy || report.demo}>
          <div>
            <h3>Item and seller</h3>
            <p className="sl-small">One saved row per report. Saving again replaces that row.</p>
          </div>
          <div className="sl-grid2">
            <label>
              Stable item ID
              <input required maxLength={250} {...field("item_id")} placeholder="DRIFT-22-SAGE" />
            </label>
            <label>
              Title
              <input required maxLength={250} {...field("title")} />
              {row.title.length > 150 && <span>Aim for 150 characters or fewer.</span>}
            </label>
            <label>
              Brand
              <input required maxLength={250} {...field("brand")} />
            </label>
            <label>
              Seller name
              <input required maxLength={250} {...field("seller_name")} />
            </label>
          </div>
          <label>
            Description
            <textarea required maxLength={5000} rows={4} {...field("description")} />
            <span>Plain text · {row.description.length.toLocaleString()} / 5,000</span>
          </label>
          <label>
            Product page URL
            <input required type="url" maxLength={2500} {...field("url")} />
          </label>
          <label>
            Main image URL
            <input required type="url" maxLength={2500} {...field("image_url")} />
          </label>
          <div className="sl-grid2">
            <label>
              Regular price
              <input required maxLength={32} placeholder="98.00 USD" {...field("price")} />
            </label>
            <label>
              Availability
              <select {...field("availability")}>
                {Object.entries(stocks).map(([id, name]) => (
                  <option key={id} value={id}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              GTIN <small>if assigned</small>
              <input inputMode="numeric" maxLength={14} {...field("gtin")} />
            </label>
            <label>
              MPN <small>if assigned</small>
              <input maxLength={250} {...field("mpn")} />
            </label>
          </div>
          <details className="feed-options">
            <summary>Search eligibility, pricing and returns</summary>
            <div className="sl-grid2">
              <label>
                Search eligibility
                <select
                  value={String(row.is_eligible_search ?? "")}
                  onChange={(e) =>
                    patch({
                      is_eligible_search: e.target.value === "" ? undefined : e.target.value === "true",
                    })
                  }
                >
                  <option value="">Use default (eligible)</option>
                  <option value="true">Eligible</option>
                  <option value="false">Exclude from search</option>
                </select>
                <span>Excluding this offer also disables checkout.</span>
              </label>
              <label>
                Offer ID
                <input {...optional("offer_id")} maxLength={250} placeholder="Stable seller offer ID" />
              </label>
              <label>
                Current sale price
                <input {...optional("sale_price")} placeholder="75.00 USD" maxLength={32} />
              </label>
              <label>
                Shipping charge
                <input {...optional("shipping_price")} placeholder="5.00 USD" maxLength={32} />
                <span>Use 0.00 USD only for confirmed free shipping.</span>
              </label>
              <label>
                Accepts returns
                <select
                  value={String(row.accepts_returns ?? "")}
                  onChange={(e) =>
                    patch({
                      accepts_returns: e.target.value === "" ? undefined : e.target.value === "true",
                      ...(e.target.value === "true" ? {} : { return_deadline_in_days: undefined }),
                    })
                  }
                >
                  <option value="">Unspecified</option>
                  <option value="true">Yes</option>
                  <option value="false">No, final sale</option>
                </select>
              </label>
              <label>
                Return window in days
                <input
                  {...numberField("return_deadline_in_days")}
                  disabled={row.accepts_returns !== true}
                  placeholder="30"
                />
              </label>
              <label>
                Return policy URL
                <input {...optional("return_policy")} type="url" maxLength={2500} />
              </label>
              <label>
                Seller URL
                <input {...optional("seller_url")} type="url" maxLength={2500} />
              </label>
            </div>
          </details>
          <details className="feed-options">
            <summary>Product details and reviews</summary>
            <div className="sl-grid2">
              <label>
                Condition
                <select {...optional("condition")}>
                  <option value="">Unspecified</option>
                  <option value="new">New</option>
                  <option value="refurbished">Refurbished</option>
                  <option value="used">Used</option>
                </select>
              </label>
              <label>
                Product category
                <input {...optional("product_category")} placeholder="Accessories > Bags" maxLength={1000} />
              </label>
              <label>
                Color
                <input {...optional("color")} maxLength={250} />
              </label>
              <label>
                Size
                <input {...optional("size")} maxLength={250} />
              </label>
              <label>
                Material
                <input {...optional("material")} maxLength={250} />
              </label>
              <label>
                Product review count
                <input {...numberField("review_count")} />
              </label>
              <label>
                Product star rating
                <input {...optional("star_rating")} inputMode="decimal" placeholder="4.50" />
                <span>Use two decimals and the same set of product reviews.</span>
              </label>
            </div>
          </details>
          <label className="sl-checkbox">
            <input
              type="checkbox"
              checked={row.listing_has_variations}
              onChange={(e) => patch({ listing_has_variations: e.target.checked })}
            />
            This listing has variants
          </label>
          {row.listing_has_variations && (
            <div className="sl-stack sl-tip">
              <label>
                Parent group ID
                <input required maxLength={250} placeholder="DRIFT-22" {...field("group_id")} />
                <span>
                  Use the same group ID and different item IDs for each variant. Include one row per selection
                  in your final file.
                </span>
              </label>
              {options.map(([k, v], i) => (
                <div key={i} className="variant-fields">
                  <label>
                    Option
                    <input
                      required
                      value={k}
                      maxLength={250}
                      placeholder="color"
                      onChange={(e) => {
                        setOptions(options.map((o, j) => (j === i ? [e.target.value, v] : o)));
                        setEdited(true);
                      }}
                    />
                  </label>
                  <label>
                    Value
                    <input
                      required
                      value={v}
                      maxLength={250}
                      placeholder="Sage"
                      onChange={(e) => {
                        setOptions(options.map((o, j) => (j === i ? [k, e.target.value] : o)));
                        setEdited(true);
                      }}
                    />
                  </label>
                  <button
                    type="button"
                    className="sl-icon"
                    aria-label="Remove option"
                    disabled={options.length <= 1}
                    onClick={() => {
                      setOptions(options.filter((_, j) => j !== i));
                      setEdited(true);
                    }}
                  >
                    <Trash2 size={16} />
                  </button>
                </div>
              ))}
              <button
                type="button"
                className="sl-link"
                disabled={options.length >= 20}
                onClick={() => {
                  setOptions([...options, ["", ""]]);
                  setEdited(true);
                }}
              >
                <Plus size={15} />
                Add option
              </button>
            </div>
          )}
          {!edited && !!report.feed_warnings?.length && (
            <Notice>
              <strong>Check against this audit</strong>
              {report.feed_warnings.map((note, i) => (
                <p key={i}>{note.message}</p>
              ))}
            </Notice>
          )}
          {!!error && <Notice error>{error}</Notice>}
          {!report.demo && (
            <div className="sl-between">
              <button className="sl-btn primary" type="submit" disabled={!edited}>
                <CheckCheck size={17} />
                {edited ? "Validate & save row" : "Row saved"}
              </button>
              {report.feed && !edited && (
                <button
                  type="button"
                  className="sl-btn"
                  onClick={() =>
                    download(
                      `${report.feed!.item_id}.jsonl`,
                      JSON.stringify(report.feed) + "\n",
                      "application/x-ndjson"
                    )
                  }
                >
                  <Download size={16} />
                  Download JSONL
                </button>
              )}
            </div>
          )}
        </fieldset>
        {report.feed && !edited && (
          <details>
            <summary>
              <FileJson size={15} />
              View saved fields
            </summary>
            <pre>{JSON.stringify(report.feed, null, 2)}</pre>
          </details>
        )}
        <p className="sl-small">
          Field checks can’t confirm an assigned identifier, image accessibility, feed acceptance or
          eligibility. The file checker accepts additional fields for measurements, media and supported
          integrations. Ads, checkout and marketplace data still require account setup.
        </p>
        <SourceLinks settings={settings} ids={["feed"]} />
      </form>
    </div>
  );
}
