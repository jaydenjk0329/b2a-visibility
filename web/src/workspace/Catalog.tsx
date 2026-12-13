import { useRef, useState, type FormEvent } from "react";
import { ArrowRight, Download, FileCheck2, LoaderCircle, Plus } from "lucide-react";
import { api, auditPath, download, message, type FeedRow, type Report } from "./model";
import { Notice, StatusPill } from "./UI";

interface Validation {
  format: "CSV" | "TSV" | "JSONL";
  checked: number;
  matched: number;
  groups: number;
  errors: number;
  warnings: number;
  issues: { row: number | null; field: string; level: "warning" | "error"; message: string }[];
  rows: FeedRow[];
}
const example = ["sage", "navy"]
  .map((color) =>
    JSON.stringify({
      item_id: "EXAMPLE-BAG-" + color.toUpperCase(),
      title: "Example day bag",
      description: "Small canvas carryall with a zip pocket.",
      url: "https://store.example/bag/" + color,
      image_url: "https://store.example/" + color + ".jpg",
      brand: "Example",
      seller_name: "Example store",
      availability: "in_stock",
      price: "50.00 USD",
      listing_has_variations: true,
      group_id: "EXAMPLE-BAG",
      variant_dict: { color },
      target_countries: ["US"],
      store_country: "US",
    })
  )
  .join("\n");

export default function Catalog({ report }: { report: Report }) {
  const [content, write] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [checked, setChecked] = useState<Validation>();
  const editor = useRef<HTMLTextAreaElement>(null);
  function edit(value: string) {
    setChecked(undefined);
    setError("");
    write(value.replace(/\r\n?/g, "\n"));
  }
  async function read(file?: File) {
    if (!file) return;
    setError("");
    setChecked(undefined);
    if (file.size > 2_000_000) return setError("Use a file of 2 MB or less.");
    setBusy(true);
    try {
      edit(new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer()));
    } catch {
      setError("Couldn’t read this file. Use UTF-8 or paste the rows below.");
    } finally {
      setBusy(false);
    }
  }
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setChecked(undefined);
    try {
      const data = await api<Validation>(auditPath(report.id) + "/catalog", {
        method: "POST",
        body: { content },
      });
      setChecked(data);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  function jump(n: number) {
    const input = editor.current;
    if (!input) return;
    const rows = content.split("\n");
    const start = rows.slice(0, n - 1).reduce((v, line) => v + line.length + 1, 0);
    input.focus();
    input.setSelectionRange(start, start + (rows[n - 1]?.length ?? 0));
    input.scrollTop = (n - 1) * (parseFloat(getComputedStyle(input).lineHeight) || 20);
  }
  const combined = checked?.rows.map((row) => JSON.stringify(row)).join("\n");
  return (
    <details className="sl-card catalog">
      <summary>Check a multi-item file</summary>
      <form className="sl-stack" onSubmit={submit}>
        <p className="sl-small">
          Check up to 500 US product rows. Use one JSON object per line or a CSV or TSV header row with field
          names. This preview won’t overwrite your saved item. The download uses JSONL.
        </p>
        <details>
          <summary>Which fields and formats work?</summary>
          <p className="sl-small">
            Use UTF-8, string identifiers and USD amounts. In CSV and TSV, use lowercase true or false. Enter
            option maps, dimensions and lists as JSON inside quoted cells. Use a separate row for each variant
            with a unique item ID and option combination. US market fields default to US.
          </p>
          <p className="sl-small">
            The checker recognizes all 53 named fields in the{" "}
            <a
              className="sl-link"
              href="https://developers.openai.com/commerce/specs/file-upload/products"
              target="_blank"
              rel="noreferrer"
            >
              product reference
            </a>
            . Shipping, marketplace, store, ads and checkout features can require additional setup. This check
            can’t confirm account permissions or whether a listing will appear.
          </p>
        </details>
        <fieldset className="sl-stack" disabled={busy}>
          <label>
            Choose a JSONL, CSV or TSV file <small>up to 2 MB</small>
            <input
              type="file"
              accept=".jsonl,.ndjson,.txt,.csv,.tsv"
              onChange={(e) => {
                void read(e.target.files?.[0]);
                e.target.value = "";
              }}
            />
          </label>
          <div>
            <div className="sl-between">
              <label htmlFor="catalog-preview">Catalog rows</label>
              <div className="sl-actions">
                {report.feed && (!content.trim() || content.trimStart().startsWith("{")) && (
                  <button
                    type="button"
                    className="sl-link"
                    onClick={() =>
                      edit((content.trim() ? content.trimEnd() + "\n" : "") + JSON.stringify(report.feed))
                    }
                  >
                    <Plus size={15} />
                    Add saved row
                  </button>
                )}
                {!content && (
                  <button type="button" className="sl-link" onClick={() => edit(example)}>
                    Load sample variants
                  </button>
                )}
              </div>
            </div>
            <textarea
              id="catalog-preview"
              className="code-area"
              rows={7}
              ref={editor}
              wrap="off"
              spellCheck={false}
              required
              maxLength={2000000}
              value={content}
              onChange={(e) => edit(e.target.value)}
              placeholder="Paste JSONL rows or a delimited file with headers"
            />
          </div>
          <div className="sl-between">
            <button className="sl-btn" type="submit" disabled={!content.trim()}>
              {busy ? <LoaderCircle className="spin" size={16} /> : <FileCheck2 size={16} />}Check catalog
            </button>
            <span className="sl-small">Field and consistency checks only</span>
          </div>
        </fieldset>
        {error && <Notice error>{error}</Notice>}
        {checked && (
          <div className="sl-stack catalog-result" role="status">
            <div className="sl-between">
              <strong>
                {checked.format} · {checked.checked} {checked.checked === 1 ? "row" : "rows"} ·{" "}
                {checked.groups} variant {checked.groups === 1 ? "group" : "groups"}
              </strong>
              <StatusPill
                status={checked.errors ? "gap" : checked.warnings ? "partial" : "pass"}
                text={`${checked.errors} errors · ${checked.warnings} warnings`}
              />
            </div>
            <p className="sl-small">
              {checked.matched
                ? `Compared ${checked.matched} matching row${checked.matched === 1 ? "" : "s"} with the saved page snapshot.`
                : "No row matched the public page URL or item ID in this audit."}{" "}
              Other items only receive file checks.
            </p>
            {!!checked.issues.length && (
              <div className="catalog-issues">
                {checked.issues.map((i, index) => (
                  <div key={index}>
                    <div className="sl-between">
                      <strong>
                        {i.level === "error" ? "Error" : "Review"} · {i.field}
                      </strong>
                      {i.row && (
                        <button type="button" className="sl-link" onClick={() => jump(i.row!)}>
                          Line {i.row} <ArrowRight size={14} />
                        </button>
                      )}
                    </div>
                    <p>{i.message}</p>
                  </div>
                ))}
                {checked.warnings + checked.errors > 100 && (
                  <p className="sl-small">
                    Showing the first 100 issues. Fix errors and run the check again.
                  </p>
                )}
              </div>
            )}
            {combined && (
              <div>
                <button
                  type="button"
                  className="sl-btn primary"
                  onClick={() => download("shortlist-catalog.jsonl", combined + "\n", "application/x-ndjson")}
                >
                  <Download size={16} />
                  Download checked file
                </button>
                <p className="sl-small">
                  Confirm current stock, price and identifiers before using this file. No listings have been
                  submitted.
                </p>
              </div>
            )}
          </div>
        )}
      </form>
    </details>
  );
}
