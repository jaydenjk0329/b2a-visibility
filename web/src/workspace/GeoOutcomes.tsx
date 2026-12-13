import { useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowRight, ChartColumn, Download, Plus, Trash2 } from "lucide-react";
import { Modal, Notice } from "./UI";
import { api, auditPath, download, message, type Report } from "./model";
import type { GeoProps } from "./geo";
import type { Seed } from "./Benchmark";
import { TopicEvidence } from "./GeoCoverage";
import {
  bands,
  caption,
  columns,
  exportSheet,
  formatMeasure,
  kinds,
  measures,
  movement,
  period,
  rollups,
  type Entry,
  type Kind,
  type Outcome,
  type Preview,
} from "./outcomes";

type Props = GeoProps & { close: () => void; test: (a: Seed) => void; active: boolean };
type Value = Preview["row"];

function Metrics({ row, prior }: { row: Value; prior?: Outcome }) {
  const before = prior ? measures(prior) : [];
  return (
    <div className="outcome-stats">
      {measures(row).map((m, i) => {
        const b = before[i];
        const scale =
          typeof b?.value === "number" && typeof m.value === "number" ? Math.max(b.value, m.value) : 0;
        return (
          <div key={m.name} className="outcome-stat">
            <span>{m.name}</span>
            <div>
              <strong>{formatMeasure(m)}</strong>
              {b && <span>{movement(m, b)}</span>}
            </div>
            {b && (
              <>
                {scale > 0 && (
                  <div className="outcome-bars" aria-hidden="true">
                    <i style={{ width: (Number(m.value) / scale) * 100 + "%" }} />
                    <i style={{ width: (Number(b.value) / scale) * 100 + "%" }} />
                  </div>
                )}
                <small>Earlier · {formatMeasure(b)}</small>
              </>
            )}
          </div>
        );
      })}
    </div>
  );
}

function Guidance({ kind }: { kind: Kind }) {
  if (kind === "topic")
    return (
      <p className="sl-small">
        Use the query group and share range from{" "}
        <a
          className="sl-link"
          target="_blank"
          rel="noopener noreferrer"
          href="https://support.google.com/webmasters/answer/16308503"
        >
          Search Console Insights
        </a>
        . This describes the domain property. Leave unavailable measures empty.
      </p>
    );
  if (kind === "referral")
    return (
      <p className="sl-small">
        Use analytics totals for sessions landing on this page from one referring source. Count each session
        reaching your goal once. Leave converted sessions blank if tracking was unavailable.
      </p>
    );
  return kind === "google_ai" ? (
    <p className="sl-small">
      Use the page’s totals from the{" "}
      <a
        className="sl-link"
        target="_blank"
        rel="noopener noreferrer"
        href="https://support.google.com/webmasters/answer/16984139"
      >
        Generative AI performance report
      </a>{" "}
      in Search Console. Use the same device, market and filters for both periods. Verify any exported zeros
      against the original report.
    </p>
  ) : (
    <p className="sl-small">
      Use the Web search performance report for this page. Its totals may overlap other reports. Keep them
      separate from Google’s AI features.
    </p>
  );
}
function Count({ name, label, optional = false }: { name: string; label: string; optional?: boolean }) {
  return (
    <label>
      {label} {optional && <small>optional</small>}
      <input
        type="number"
        min={0}
        max={1000000000000}
        inputMode="numeric"
        step={1}
        name={name}
        required={!optional}
      />
    </label>
  );
}

function RecordPeriod({
  report,
  busy,
  update,
  initial,
  done,
}: GeoProps & { initial?: Outcome; done: (key?: string) => void }) {
  const [kind, select] = useState<Kind>(initial?.kind ?? "google_ai");
  const [table, importing] = useState(false);
  const [pending, work] = useState(false);
  const [error, fail] = useState("");
  const [review, preview] = useState<{ entry: Entry; data: Preview }>();
  const top = useRef<HTMLDivElement>(null);
  const locked = busy || pending;
  const previous = initial?.kind === kind ? initial : undefined;
  useEffect(() => {
    const modal = top.current?.closest("dialog");
    if (modal) modal.scrollTop = 0;
  }, [!!review]);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (locked) return;
    fail("");
    if (review) {
      try {
        await update("outcomes", { entry: review.entry, preview: review.data.preview });
        done(recordKey(review.data.row));
      } catch (e) {
        fail(message(e));
      }
      return;
    }
    const form = new FormData(e.currentTarget);
    const read = (key: string) => String(form.get(key) ?? "").trim();
    const number = (key: string) => (read(key) === "" ? null : Number(read(key)));
    const entry: Entry = { kind, start: read("start"), end: read("end"), context: read("context") };
    if (kind === "topic") entry.topic = read("topic");
    if (kind === "referral") {
      entry.source = read("source");
      entry.goal = read("goal");
    }
    work(true);
    try {
      if (table) {
        const file = form.get("file");
        if (!(file instanceof File) || !file.size || file.size > 2000000)
          throw new Error("Choose a nonempty CSV or TSV up to 2 MB.");
        try {
          entry.table = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
        } catch {
          throw new Error("Save the file as UTF-8 before importing it.");
        }
      } else if (kind === "referral") {
        entry.sessions = number("sessions");
        entry.converted = number("converted");
      } else {
        entry.impressions = number("impressions");
        if (kind === "topic") entry.band = read("band");
        else entry.clicks = number("clicks");
      }
      const data = await api<Preview>(auditPath(report.id) + "/outcomes/preview", {
        method: "POST",
        body: entry,
      });
      preview({ entry, data });
    } catch (e) {
      fail(message(e));
    } finally {
      work(false);
    }
  }
  return (
    <form onSubmit={submit} className="sl-stack">
      <div ref={top} className={review ? "outcome-hidden" : ""}>
        <fieldset className="sl-stack" disabled={locked || !!review}>
          <div className="sl-between">
            <label>
              Report
              <select
                value={kind}
                onChange={(e) => {
                  select(e.target.value as Kind);
                  fail("");
                }}
              >
                {(Object.keys(kinds) as Kind[]).map((k) => (
                  <option key={k} value={k}>
                    {kinds[k]}
                  </option>
                ))}
              </select>
            </label>
            <div className="sl-switch" role="group" aria-label="Entry method">
              <button
                type="button"
                aria-pressed={!table}
                onClick={() => {
                  importing(false);
                  fail("");
                }}
              >
                Enter totals
              </button>
              <button
                type="button"
                aria-pressed={table}
                onClick={() => {
                  importing(true);
                  fail("");
                }}
              >
                CSV or TSV
              </button>
            </div>
          </div>
          <Guidance kind={kind} />
          <div className="outcome-scope">
            <strong>{kind === "topic" ? "Domain property" : "Audited page"}</strong>
            <span>{kind === "topic" ? report.domain : report.url}</span>
          </div>
          <div className="sl-grid2">
            <label>
              Start date
              <input type="date" name="start" required />
            </label>
            <label>
              End date
              <input type="date" name="end" required />
            </label>
          </div>
          <label>
            Filters and market <small>optional</small>
            <input
              name="context"
              defaultValue={initial?.context}
              maxLength={120}
              placeholder="US · Mobile · All search types"
            />
          </label>
          <div key={kind} className="sl-stack">
            {kind === "referral" && (
              <div className="sl-grid2">
                <label>
                  Referring source
                  <input
                    name="source"
                    required
                    defaultValue={previous?.source}
                    maxLength={100}
                    placeholder="chatgpt.com"
                  />
                </label>
                <label>
                  Conversion goal
                  <input
                    name="goal"
                    defaultValue={previous?.goal}
                    maxLength={110}
                    placeholder="If tracked, e.g. Checkout"
                  />
                </label>
              </div>
            )}
            {kind === "topic" && (
              <label>
                Query group
                <input
                  name="topic"
                  required
                  defaultValue={previous?.topic}
                  maxLength={180}
                  placeholder="Commuter laptop bags"
                />
              </label>
            )}
            {table ? (
              <div className="outcome-upload">
                <label>
                  Choose a totals file
                  <input name="file" type="file" accept=".csv,.tsv,.txt" required />
                </label>
                <p className="sl-small">
                  UTF-8 · 2 MB · 1,000 rows. Use English headers for a single period. Use these columns.
                </p>
                <code>{columns[kind].join(", ")}</code>
                <p className="sl-small">
                  {kind === "topic"
                    ? "Only the named query group is kept."
                    : "Use the complete audited URL" +
                      (kind === "referral" ? " and referring source" : "") +
                      ". Only the matching totals are saved."}{" "}
                  The local workspace reads the file. Exclude personal data.
                </p>
                <button
                  type="button"
                  className="sl-link"
                  onClick={() =>
                    download(
                      kind + "-template.csv",
                      columns[kind].join(",") + "\r\n",
                      "text/csv;charset=utf-8"
                    )
                  }
                >
                  <Download size={14} />
                  Download headers
                </button>
              </div>
            ) : (
              <div className="sl-grid2">
                {kind === "referral" ? (
                  <>
                    <Count name="sessions" label="Sessions" />
                    <Count name="converted" label="Converted sessions" optional />
                  </>
                ) : (
                  <>
                    <Count name="impressions" label="Impressions" optional={kind === "topic"} />
                    {kind === "topic" ? (
                      <label>
                        Impression share
                        <select name="band">
                          <option value="">Unknown</option>
                          {bands.map((b) => (
                            <option key={b}>{b}</option>
                          ))}
                        </select>
                      </label>
                    ) : (
                      <Count name="clicks" label="Clicks" />
                    )}
                  </>
                )}
              </div>
            )}
          </div>
        </fieldset>
      </div>
      {review && (
        <div className="sl-stack">
          <h3>Check this period</h3>
          <p>
            {caption(review.data.row)}
            <br />
            {period(review.data.row)} · {review.data.row.days} {review.data.row.days === 1 ? "day" : "days"}
          </p>
          <p className="outcome-scope">{review.data.row.target}</p>
          <Metrics row={review.data.row} />
          {table && (
            <p>
              One matching row. {review.data.skipped} additional {review.data.skipped === 1 ? "row" : "rows"}{" "}
              will be discarded.
            </p>
          )}
          {review.data.notes.map((n) => (
            <Notice key={n}>{n}</Notice>
          ))}
          <p className="sl-small">
            Confirm the date range, filters and report type against the source. Only these totals and labels
            are saved. They will remain separate from model results.
          </p>
        </div>
      )}
      {error && <Notice error>{error}</Notice>}
      <div className="sl-actions">
        <button type="submit" className="sl-btn primary" disabled={locked}>
          {pending ? "Checking…" : review ? "Save period" : "Preview period"}
          <ArrowRight size={15} />
        </button>
        <button
          type="button"
          className="sl-btn"
          disabled={locked}
          onClick={() => {
            fail("");
            if (review) preview(undefined);
            else done();
          }}
        >
          {review ? "Edit values" : "Cancel"}
        </button>
      </div>
    </form>
  );
}

function Results({
  report,
  previous,
  busy,
  row,
  compare,
  choose,
  test,
  active,
  remove,
  onCancel,
  cancel,
}: {
  report: Report;
  previous?: Report;
  busy: boolean;
  row: Outcome;
  compare: Outcome[];
  choose: (id: string) => void;
  test: (a: Seed) => void;
  active: boolean;
  remove: () => void;
  onCancel: () => void;
  cancel: boolean;
}) {
  const [priorId, pick] = useState("");
  const baseline = compare.find((r) => r.id === priorId) ?? compare[0];
  return (
    <div className="sl-stack">
      <div className="outcome-scope">
        <strong>{row.kind === "topic" ? "Domain property" : "Audited page"}</strong>
        <span>{row.target}</span>
      </div>
      <label>
        Result and period
        <select value={row.id} onChange={(e) => choose(e.target.value)}>
          {report.outcomes?.map((r) => (
            <option key={r.id} value={r.id}>
              {caption(r)} · {period(r)}
            </option>
          ))}
        </select>
      </label>
      {!!compare.length && (
        <label>
          Earlier period
          <select value={baseline.id} onChange={(e) => pick(e.target.value)}>
            {compare.map((b) => (
              <option key={b.id} value={b.id}>
                {period(b)}
                {previous?.outcomes?.some((r) => r.id === b.id) ? " · Previous audit" : ""}
              </option>
            ))}
          </select>
        </label>
      )}
      <div>
        <h3>{caption(row)}</h3>
        <p className="sl-small">
          {period(row)} · {row.days} {row.days === 1 ? "day" : "days"} ·{" "}
          {report.demo ? "Fictional figures" : row.method === "table" ? "Uploaded table" : "Entered by hand"}
        </p>
      </div>
      <Metrics row={row} prior={baseline} />
      <p className="sl-small">
        {baseline ? (
          <>
            Earlier values cover {period(baseline)}. Each bar is scaled to the larger value for that measure.{" "}
            {row.kind !== "topic" && "Rate changes are in percentage points (pp). "}
            The periods have equal lengths and matching sources and filters. A change cannot establish cause.
          </>
        ) : (
          "No earlier non-overlapping period with the same duration, report, goal and filters is available. Add a matching period to compare."
        )}
      </p>
      {row.notes.map((n) => (
        <Notice key={n}>{n}</Notice>
      ))}
      {baseline?.notes
        .filter((n) => !row.notes.includes(n))
        .map((n) => (
          <Notice key={n}>Earlier period · {n}</Notice>
        ))}
      {row.kind === "topic" && (
        <div className="outcome-topic sl-stack">
          <h3>Explore the topic on this page</h3>
          <p className="sl-small">
            This is a suggested test based on the reported group. The exact search and any related assistant
            queries are unknown.
          </p>
          <TopicEvidence report={report} id={row.id} active={active} test={test} />
        </div>
      )}
      {!report.demo && (
        <div className="sl-actions">
          <button className="sl-link muted" disabled={busy} onClick={remove}>
            <Trash2 size={14} />
            {cancel ? "Confirm deletion of this period" : "Remove period"}
          </button>
          {cancel && (
            <button className="sl-link" disabled={busy} onClick={onCancel}>
              Keep period
            </button>
          )}
        </div>
      )}
    </div>
  );
}

export function OutcomeCard({
  report,
  open,
  included,
  share,
}: {
  report: Report;
  open: () => void;
  included: boolean;
  share: (value: boolean) => void;
}) {
  const row = report.outcomes?.[0];
  if (!row) return null;
  return (
    <section className="sl-card outcome-tile">
      <div>
        <div className="sl-inline geo-card-title">
          <ChartColumn size={19} />
          <h3>Site outcomes</h3>
        </div>
        <p className="sl-small">
          {report.demo ? "Fictional figures" : "Owner supplied"} · Separate from model answers
        </p>
      </div>
      <div className="outcome-tile-side">
        <strong>{caption(row)}</strong>
        <p className="sl-small">
          {period(row)} ·{" "}
          {measures(row)
            .map((m) => m.name + " " + formatMeasure(m))
            .join(" · ")}
        </p>
      </div>
      <button className="sl-link" onClick={open}>
        Compare periods <ArrowRight size={15} />
      </button>
      <div className="outcome-share">
        <label className="sl-checkbox">
          <input type="checkbox" checked={included} onChange={(e) => share(e.target.checked)} /> Include all
          saved periods in GEO text and print
        </label>
        <small>The full JSON backup always includes these totals.</small>
      </div>
    </section>
  );
}

export function GeoOutcomes(props: Props) {
  const { report, busy, previous, update, close, test, active } = props;
  const rows = report.outcomes ?? [];
  const [adding, form] = useState(!rows.length);
  const [id, pick] = useState("");
  const [error, fail] = useState("");
  const [removing, arm] = useState(false);
  const row = rows.find((r) => r.id === id || recordKey(r) === id) ?? rows[0];
  const top = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const modal = top.current?.closest("dialog");
    if (modal) modal.scrollTop = 0;
  }, [adding, row?.id]);
  function choose(key: string) {
    arm(false);
    pick(key);
    fail("");
  }
  async function discard() {
    if (!removing) {
      arm(true);
      return;
    }
    try {
      await update("outcomes/" + row.id, undefined, "DELETE");
      if (rows.length === 1) close();
      else choose("");
    } catch (e) {
      fail(message(e));
    }
  }
  return (
    <Modal title={adding ? "Record site outcomes" : "Site outcomes"} close={close} busy={busy} wide>
      <div className="outcome-intro" ref={top}>
        <p>
          {report.demo ? "Fictional example. " : ""}Compare reported page traffic, topic visibility or
          referral outcomes. These totals describe the selected dates and stay separate from model samples and
          the page score.
        </p>
      </div>
      {adding ? (
        <RecordPeriod
          {...props}
          initial={row}
          done={(key) => {
            if (!key && !rows.length) {
              close();
              return;
            }
            if (key) choose(key);
            form(false);
          }}
        />
      ) : (
        row && (
          <>
            <div className="sl-between">
              {!report.demo && (
                <button
                  className="sl-btn primary"
                  disabled={busy}
                  onClick={() => {
                    arm(false);
                    form(true);
                  }}
                >
                  <Plus size={16} />
                  Add period
                </button>
              )}
              <button className="sl-link" onClick={() => exportSheet(report)}>
                <Download size={15} />
                Export periods
              </button>
            </div>
            <Results
              report={report}
              previous={previous}
              row={row}
              key={row.id}
              compare={rollups(report, previous, row)}
              busy={busy}
              choose={choose}
              active={active}
              remove={discard}
              onCancel={() => arm(false)}
              cancel={removing}
              test={(seed) => {
                close();
                test(seed);
              }}
            />
            {error && <Notice error>{error}</Notice>}
          </>
        )
      )}
    </Modal>
  );
}

function recordKey(row: Value) {
  return [row.series, row.start, row.end].join("-");
}
