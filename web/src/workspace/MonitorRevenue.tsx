import { useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowRight, CircleDollarSign, Download, FileUp, Trash2 } from "lucide-react";
import { api, auditPath, message, reportLink } from "./model";
import { csv, type Amounts, type Batch, type ImportReview, type Period } from "./monitor";
import { Modal, Notice } from "./UI";
import type { GeoProps } from "./geo";

const fields = ["order_id", "date", "landing_page", "session_source", "gross", "refunds", "currency"];
const reasons: Record<string, string> = {
  outside: "outside the dates",
  source: "other or unknown source",
  page: "different landing page",
  currency: "other currency",
  duplicate: "duplicate order",
};
export const money = (n: number, currency: string) =>
  new Intl.NumberFormat("en-US", {
    style: "currency",
    currency,
    minimumFractionDigits: n % 100 ? 2 : 0,
    maximumFractionDigits: 2,
  }).format(n / 100);

export function dates(p: Period) {
  const date = (v: string, year: boolean) =>
    new Date(v + "T00:00:00Z").toLocaleDateString("en-US", {
      timeZone: "UTC",
      month: "short",
      day: "numeric",
      year: year ? "numeric" : undefined,
    });
  if (p.start === p.end) return date(p.end, true);
  return date(p.start, p.start.slice(0, 4) !== p.end.slice(0, 4)) + " – " + date(p.end, true);
}
export function previousPeriod(all: Batch[], row: Batch) {
  const start = Date.parse(row.start);
  return all.find(
    (p) =>
      p.currency === row.currency &&
      Date.parse(p.end) === start - 86400000 &&
      Date.parse(p.end) - Date.parse(p.start) === Date.parse(row.end) - start
  );
}
function Totals({ row }: { row: Period }) {
  return (
    <dl className="mo-totals">
      <div>
        <dt>Net revenue · {row.currency}</dt>
        <dd>{money(row.net, row.currency)}</dd>
      </div>
      <div>
        <dt>Orders</dt>
        <dd>{row.orders.toLocaleString()}</dd>
      </div>
      <div>
        <dt>Gross revenue</dt>
        <dd>{money(row.gross, row.currency)}</dd>
      </div>
      <div>
        <dt>Refunds</dt>
        <dd>{money(row.refunds, row.currency)}</dd>
      </div>
    </dl>
  );
}
const bySource = (batch: Period) => {
  const sources: Record<string, Amounts> = {};
  for (const r of batch.daily) {
    const sum = (sources[r.provider] ??= { orders: 0, gross: 0, refunds: 0, net: 0 });
    sum.orders += r.orders;
    sum.gross += r.gross;
    sum.refunds += r.refunds;
    sum.net += r.net;
  }
  return Object.entries(sources).sort((a, b) => b[1].net - a[1].net);
};

function RevenueImport({
  report,
  settings,
  busy,
  update,
  close,
  saved,
}: GeoProps & { close: () => void; saved: (p: Period) => void }) {
  const [start, from] = useState("");
  const [end, to] = useState("");
  const [currency, choose] = useState(report.revenue?.[0]?.currency ?? "USD");
  const [table, change] = useState("");
  const [error, warn] = useState("");
  const [loading, load] = useState(false);
  const [review, show] = useState<ImportReview>();
  const target = useRef<HTMLDivElement>(null);
  const entry = { start, end, currency, table };
  const locked = busy || loading;
  useEffect(() => {
    if (review) target.current?.focus();
  }, [review]);
  async function read(file: File) {
    warn("");
    change("");
    load(true);
    try {
      if (file.size > 2000000) throw new Error("Choose a CSV or TSV up to 2 MB.");
      const text = await file.text();
      if (!text.trim()) throw new Error("This file is empty.");
      change(text);
    } catch (e) {
      warn(message(e));
    } finally {
      load(false);
    }
  }
  async function preview(e: FormEvent) {
    e.preventDefault();
    if (locked) return;
    warn("");
    load(true);
    try {
      show(
        await api<ImportReview>(auditPath(report.id) + "/revenue/preview", { method: "POST", body: entry })
      );
    } catch (e) {
      warn(message(e));
    } finally {
      load(false);
    }
  }
  async function save() {
    if (!review || locked) return;
    warn("");
    try {
      await update("revenue", { entry, preview: review.preview, replace: review.previous?.id ?? "" });
      saved(review.row);
    } catch (e) {
      warn(message(e));
    }
  }
  return (
    <Modal
      title={review ? "Review attributed orders" : "Import AI referral orders"}
      busy={locked}
      close={close}
      wide
    >
      {review ? (
        <div ref={target} tabIndex={-1} className="sl-stack mo-form">
          <div>
            <h3>{dates(review.row)}</h3>
            <p className="sl-small">{report.url}</p>
          </div>
          <Totals row={review.row} />
          {bySource(review.row).map(([source, amount]) => (
            <div className="sl-between" key={source}>
              <strong>{source}</strong>
              <span>
                {amount.orders} {amount.orders === 1 ? "order" : "orders"} · {money(amount.net, currency)} net
              </span>
            </div>
          ))}
          {Object.keys(review.skipped).length > 0 && (
            <Notice>
              Excluded rows ·{" "}
              {Object.entries(review.skipped)
                .map(([key, count]) => count + " " + reasons[key])
                .join(" · ")}
            </Notice>
          )}
          {review.previous && (
            <Notice>
              Saving replaces this period’s {review.previous.orders} orders and{" "}
              {money(review.previous.net, currency)} net. Include every order for these dates, including
              refunded orders.
            </Notice>
          )}
          <p className="sl-small">
            Shortlist saves daily totals per source and one-way order fingerprints for deduplication. The raw
            file and order IDs are discarded.
          </p>
          {error && <Notice error>{error}</Notice>}
          <div className="sl-actions end">
            <button
              className="sl-btn"
              onClick={() => {
                show(undefined);
                warn("");
              }}
              disabled={locked}
            >
              Edit import
            </button>
            <button className="sl-btn primary" disabled={locked} onClick={save}>
              {review.previous ? "Replace period" : "Save revenue"} <ArrowRight size={16} />
            </button>
          </div>
        </div>
      ) : (
        <form className="sl-stack mo-form" onSubmit={preview}>
          <div>
            <p>Use paid orders with a recorded AI session source that landed on this page.</p>
            <p className="sl-small">{report.url}</p>
          </div>
          <fieldset className="sl-grid3" disabled={locked}>
            <label>
              Start date
              <input type="date" required value={start} onChange={(e) => from(e.target.value)} />
            </label>
            <label>
              End date
              <input type="date" required min={start} value={end} onChange={(e) => to(e.target.value)} />
            </label>
            <label>
              Currency
              <select value={currency} onChange={(e) => choose(e.target.value)}>
                {settings.revenue_currencies.map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </select>
            </label>
          </fieldset>
          <div className="mo-callout">
            <button
              type="button"
              className="sl-link"
              onClick={() => csv("shortlist-orders-template", [fields])}
            >
              <Download size={15} /> Download CSV template
            </button>
            <p className="sl-small">
              One row per order. Use YYYY-MM-DD and decimal amounts, such as 89.50 or 0 for refunds. For
              session source, use ChatGPT, Perplexity, Claude, Gemini or their referring domains.
            </p>
            <p className="sl-small">
              Use opaque order keys. Remove names, emails, customer details and private URL parameters. Send
              only the seven template columns.
            </p>
          </div>
          <label>
            Upload CSV or TSV · 5,000 rows, 2 MB maximum
            <input
              type="file"
              accept=".csv,.tsv,text/csv,text/tab-separated-values"
              disabled={locked}
              onChange={(e) => {
                const file = e.currentTarget.files?.[0];
                if (file) void read(file);
                e.currentTarget.value = "";
              }}
            />
          </label>
          <label>
            Order data
            <textarea
              placeholder={fields.join(",")}
              rows={5}
              spellCheck={false}
              required
              maxLength={2000000}
              value={table}
              onChange={(e) => change(e.target.value)}
              disabled={locked}
            />
          </label>
          {error && <Notice error>{error}</Notice>}
          <div className="sl-actions end">
            <button className="sl-btn primary" disabled={locked || !table.trim()}>
              Preview orders <ArrowRight size={16} />
            </button>
          </div>
        </form>
      )}
    </Modal>
  );
}

export function RevenuePanel(props: GeoProps) {
  const { report, busy, update } = props;
  const [importing, show] = useState(false);
  const [key, select] = useState("");
  const [target, confirm] = useState<Batch>();
  const [error, warn] = useState("");
  const rows = report.revenue ?? [];
  const id = (p: Period) => [p.start, p.end, p.currency].join("/");
  const row = rows.find((p) => key === id(p)) ?? rows[0];
  const prior = row && previousPeriod(rows, row);
  async function remove() {
    if (!target || busy) return;
    try {
      await update("revenue/" + target.id, undefined, "DELETE");
      select("");
      confirm(undefined);
    } catch (e) {
      warn(message(e));
    }
  }
  function exportRows() {
    csv("shortlist-revenue-" + row.start + "-" + row.end + "-" + row.currency, [
      ["Record", "Page", "Date", "Session source", "Orders", "Gross", "Refunds", "Net", "Currency"],
      ...row.daily.map((r) => [
        report.demo ? "Fictional" : "Imported",
        report.url,
        r.date,
        r.provider,
        r.orders,
        (r.gross / 100).toFixed(2),
        (r.refunds / 100).toFixed(2),
        (r.net / 100).toFixed(2),
        row.currency,
      ]),
    ]);
  }
  return (
    <div className="mo-panel sl-stack">
      <div className="sl-between">
        <h3 className="sl-inline">
          <CircleDollarSign size={19} /> AI referral revenue
        </h3>
        <div className="sl-actions">
          {row && (
            <button className="sl-link" onClick={exportRows}>
              <Download size={15} /> Export revenue
            </button>
          )}
          {!report.demo && report.url && (
            <button className="sl-btn" disabled={busy} onClick={() => show(true)}>
              <FileUp size={16} /> Import orders
            </button>
          )}
        </div>
      </div>
      {row ? (
        <div className="sl-stack">
          <div className="sl-between">
            <label className="mo-filter">
              Period
              <select value={id(row)} onChange={(e) => select(e.target.value)}>
                {rows.map((p) => (
                  <option key={p.id} value={id(p)}>
                    {dates(p)} · {p.currency}
                  </option>
                ))}
              </select>
            </label>
            <span className="sl-small">
              {report.demo ? "Fictional orders" : "Imported orders"} · {report.url}
            </span>
          </div>
          <Totals row={row} />
          {prior && (
            <p className="sl-small">
              {money(Math.abs(row.net - prior.net), row.currency)}{" "}
              {row.net === prior.net ? "change" : row.net > prior.net ? "more" : "less"} than {dates(prior)} ·{" "}
              {money(prior.net, prior.currency)} prior net
            </p>
          )}
          <div className="mo-receipts">
            {bySource(row).map(([source, amount]) => (
              <div key={source}>
                <strong>{source}</strong>
                <span>
                  {amount.orders} {amount.orders === 1 ? "order" : "orders"}
                </span>
                <span aria-hidden className="mo-fill">
                  <i style={{ width: row.net ? (amount.net * 100) / row.net + "%" : "0%" }} />
                </span>
                <strong>{money(amount.net, row.currency)}</strong>
              </div>
            ))}
          </div>
          <details>
            <summary>Daily totals by session source</summary>
            {row.daily.map((r) => (
              <div key={r.date + r.provider} className="sl-between mo-line">
                <span>
                  {r.date} · {r.provider}
                </span>
                <span>
                  {r.orders} {r.orders === 1 ? "order" : "orders"} · {money(r.refunds, row.currency)} refunded
                  · <strong>{money(r.net, row.currency)} net</strong>
                </span>
              </div>
            ))}
          </details>
        </div>
      ) : (
        <p>
          {report.url
            ? "Import a CSV or TSV with the original landing page, recorded AI session source and order totals. Revenue will appear here after you review and save the matches."
            : "Revenue matching needs a published landing page. Create a website project for the live URL."}
        </p>
      )}
      <p className="sl-small">
        Net revenue is gross sales less refunds on orders attributed to this landing page. The figures cover
        all recorded AI referrals for the selected dates, independent of the model filter. They can’t
        establish which answer led to a purchase. Only a separate revenue export includes these totals.
      </p>
      <div className="sl-between">
        {report.url && !report.demo && (
          <a className="sl-link" href={reportLink(report.id, "geo")}>
            See site outcomes in GEO <ArrowRight size={15} />
          </a>
        )}
        {row && !report.demo && (
          <button
            className="sl-link muted"
            disabled={busy}
            onClick={() => {
              warn("");
              confirm(row);
            }}
          >
            <Trash2 size={15} /> Delete period
          </button>
        )}
      </div>
      {importing && (
        <RevenueImport
          {...props}
          close={() => show(false)}
          saved={(p) => {
            select(id(p));
            show(false);
          }}
        />
      )}
      {target && (
        <Modal title="Delete this revenue period?" busy={busy} close={() => confirm(undefined)}>
          <p>
            Remove {dates(target)} · {target.currency} and its saved order fingerprints. To restore these
            totals you’ll need to import the file again.
          </p>
          {error && <Notice error>{error}</Notice>}
          <div className="sl-actions end">
            <button className="sl-btn" disabled={busy} onClick={() => confirm(undefined)}>
              Cancel
            </button>
            <button className="sl-btn danger" disabled={busy} onClick={remove}>
              Delete revenue
            </button>
          </div>
        </Modal>
      )}
    </div>
  );
}
