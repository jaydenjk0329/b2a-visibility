import { useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowRight, Download, PencilLine, Trash2 } from "lucide-react";
import { cohort, type GeoProps, type Group } from "./geo";
import { auditPath, download, message, useResource } from "./model";
import { Loading, Modal, Notice } from "./UI";

export type Demand = {
  id: string;
  market: string;
  sector: string;
  source: string;
  start: string;
  end: string;
  volumes: Record<string, number | null>;
};
type Range = [number, number] | null;
type Section = {
  questions: number;
  replies: number;
  draws: number;
  slope: number | null;
  slope_range: Range;
  frequent: number;
  frequent_slope: number | null;
  brands: { hits: number; rate: number; index: number | null; range: Range; volume: number | null }[];
};
const sections = ["all", "broad", "specific"] as const;
type Cut = (typeof sections)[number];
const titles = { all: "All questions", broad: "Broad", specific: "Specific" };
type Analysis = {
  names: string[];
  all: Section;
  broad: Section | null;
  specific: Section | null;
  mixed: number;
};
type Props = GeoProps & { group: Group; close: () => void; open: (ids: string[]) => void };
const fmt = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });
const show = (n: number | null) => (n === null ? "—" : fmt.format(n));
const span = (r: Range, unit = "%") => (r ? show(r[0]) + unit + " to " + show(r[1]) + unit : "—");
const count = (n: number, word: string) => n + " " + word + (n === 1 ? "" : "s");
const scopeText = (r: Demand) => [r.sector, r.market, r.source, r.start + " – " + r.end].join(" · ");

function exportAnalysis(props: Props, data: Analysis, reference?: Demand) {
  const { report, group } = props;
  const lines = [
    "SHORTLIST   /   BUYER CONTEXT AND BRAND DEMAND",
    report.demo ? "Fictional example" : report.title,
    report.rounds.find((r) => r.id === group.round_id)?.name,
    cohort(group),
    reference
      ? "Monthly branded search volume · " + scopeText(reference)
      : "Independent search volumes unavailable.",
    "Each distinct question receives equal weight. The index is relative to these brands only, whose mean is 100. A dash means unknown.",
    "Questions with conflicting intent labels appear only in the overall rate · " + data.mixed,
    ...sections.flatMap((s) => {
      const part = data[s];
      if (!part) return ["\n" + titles[s] + " · No questions"];
      return [
        "\n" +
          titles[s] +
          " · " +
          count(part.questions, "question") +
          " · " +
          part.replies +
          (part.replies === 1 ? " reply" : " replies"),
        ...part.brands.map((row, i) =>
          [
            data.names[i],
            "Monthly searches " + show(row.volume),
            "Mention rate " + show(row.rate) + "%",
            "Index " + show(row.index),
            "Mentions " + row.hits + "/" + part.replies,
            "Resampled range " + span(row.range),
          ].join(" · ")
        ),
        "Slope " +
          show(part.slope) +
          " · Resampled range " +
          span(part.slope_range, "") +
          " · At least five mentions " +
          show(part.frequent_slope) +
          " across " +
          count(part.frequent, "brand"),
        "Prompt draws · " + part.draws,
      ];
    }),
    "\nA slope describes percentage points per unit of log10(1 + monthly searches) across these brands. Ranges cover the middle 95% of 1,000 resamples of the questions. They exclude variation from selecting different brands or markets. Small samples vary. This comparison cannot establish cause or market share.",
  ];
  download("buyer-context-" + report.id + ".txt", lines.join("\n") + "\n", "text/plain;charset=utf-8");
}

function ReferenceForm({
  data,
  reference,
  props,
  done,
}: {
  data: Analysis;
  reference?: Demand;
  props: Props;
  done: () => void;
}) {
  const { group, update, report, busy } = props;
  const [error, fail] = useState("");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    const form = new FormData(e.currentTarget);
    const read = (name: string) => String(form.get(name) ?? "").trim();
    const volumes = Object.fromEntries(
      data.names.map((n, i) => {
        const raw = read("v" + i);
        return [n, raw ? Number(raw) : null];
      })
    );
    if (Object.values(volumes).filter((v) => v !== null).length < 2) {
      fail("Enter volumes for at least two brands. Leave unknown volumes blank.");
      return;
    }
    try {
      await update(
        "demand/" + group.demand_scope,
        {
          prior: reference?.id ?? "",
          reference: {
            market: read("market"),
            sector: read("sector"),
            source: read("source"),
            start: read("start"),
            end: read("end"),
            volumes,
          },
        },
        "PUT"
      );
      done();
    } catch (err) {
      fail(message(err));
    }
  }
  return (
    <form className="sl-stack" onSubmit={submit}>
      <p>
        Use an independent keyword report for the brand names in one market and category. Enter the average
        number of searches per month over the same dates. Leave missing volumes blank.
      </p>
      <fieldset disabled={busy} className="sl-stack">
        <div className="sl-grid2">
          <label>
            Market
            <input
              name="market"
              required
              maxLength={100}
              defaultValue={reference?.market}
              placeholder="United States"
            />
          </label>
          <label>
            Category
            <input
              name="sector"
              required
              maxLength={100}
              defaultValue={reference?.sector || report.category}
            />
          </label>
        </div>
        <label>
          Data source
          <input
            name="source"
            required
            maxLength={160}
            defaultValue={reference?.source}
            placeholder="Keyword report and filters"
          />
        </label>
        <div className="sl-grid2">
          <label>
            Start date
            <input type="date" name="start" required defaultValue={reference?.start} />
          </label>
          <label>
            End date
            <input type="date" name="end" required defaultValue={reference?.end} />
          </label>
        </div>
        <h3>Monthly searches</h3>
        <div className="sl-grid2">
          {data.names.map((name, i) => (
            <label key={name}>
              {name}
              <input
                name={"v" + i}
                type="number"
                min={0}
                step={1}
                max={1000000000000}
                inputMode="numeric"
                defaultValue={data.all.brands[i].volume ?? ""}
              />
            </label>
          ))}
        </div>
      </fieldset>
      <p className="sl-small">
        This reference applies across this audit’s models and rounds with the same brands and context (
        {group.context || "unspecified"}). Keep the market and sector comparable. Full JSON backups include
        these figures.
      </p>
      {error && <Notice error>{error}</Notice>}
      <div className="sl-actions">
        <button className="sl-btn primary" type="submit" disabled={busy}>
          {reference ? "Update demand" : "Save demand"}
        </button>
        <button className="sl-btn" type="button" disabled={busy} onClick={done}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function Intent({ data, props }: { data: Analysis; props: Props }) {
  const { group, open, close } = props;
  function inspect(intent: "broad" | "specific") {
    const ambiguous = new Set(group.questions.filter((q) => q.intent !== intent).map((q) => q.prompt));
    const ids = group.questions
      .filter((q) => q.intent === intent && !ambiguous.has(q.prompt))
      .flatMap((q) => q.answers);
    close();
    open(ids);
  }
  return (
    <div className="sl-grid2 demand-intent">
      {(["broad", "specific"] as const).map((key) => {
        const part = data[key];
        return (
          <div key={key} className="outcome-stat">
            <span>{key === "broad" ? "Broad questions" : "Specific buyer needs"}</span>
            {part ? (
              <>
                <strong>{show(part.brands[0].rate)}%</strong>
                <small>
                  {count(part.questions, "question")} · {part.replies}{" "}
                  {part.replies === 1 ? "reply" : "replies"}
                </small>
                <button className="sl-link" onClick={() => inspect(key)}>
                  Review {key} replies <ArrowRight size={14} />
                </button>
              </>
            ) : (
              <p className="sl-small">
                {key === "broad"
                  ? "Add a general category question."
                  : "Add a question with a concrete buyer constraint."}
              </p>
            )}
          </div>
        );
      })}
    </div>
  );
}

function Method({ part, reference }: { part: Section; reference?: Demand }) {
  return (
    <details className="demand-method">
      <summary>How to read these numbers</summary>
      <p>
        Each name counts once per reply. We average the mention rates of individual questions. For every view,
        an index of 100 is the average rate for this list. A dash means unknown.
      </p>
      {part.draws ? (
        <p>
          Ranges cover the middle 95% of 1,000 draws of the questions with replacement. All replies to a
          question stay together. The brands, model and market stay fixed. This only shows sensitivity to the
          mix of questions.
        </p>
      ) : (
        <p>
          Resampling ranges appear for 10 to 1,000 distinct questions in the selected view. A few questions
          can produce very different results if the wording changes.
        </p>
      )}
      {reference && (
        <>
          <p>
            Monthly searches come from the supplied reference. A brand name with other meanings can inflate
            the count. This small list cannot establish bias or market share.
          </p>
          {part.slope === null ? (
            <p>
              A slope needs comparable volumes for every brand, at least three brands and at least two
              distinct volumes, plus at least one observed mention.
            </p>
          ) : (
            <>
              <p>
                Across these brands the fitted change in mention rate is{" "}
                <b>{show(part.slope)} percentage points</b> per unit of log₁₀(1 + monthly searches). Each
                brand has equal weight in the line. A single brand can change its direction.
              </p>
              {part.slope_range && (
                <p>Resampled slope range · {span(part.slope_range, "")} percentage points</p>
              )}
              <p>
                When restricted to at least five mentions, {count(part.frequent, "brand")}{" "}
                {part.frequent === 1 ? "qualifies" : "qualify"}.{" "}
                {part.frequent_slope === null
                  ? "Too few distinct observations for another slope."
                  : "The slope is " + show(part.frequent_slope) + " percentage points."}
              </p>
            </>
          )}
        </>
      )}
    </details>
  );
}

export function GeoDemand(props: Props) {
  const { report, group, busy, update, close } = props;
  const reference = report.demand?.[group.demand_scope];
  const [editing, edit] = useState(false);
  const [confirm, ask] = useState(false);
  const [error, fail] = useState("");
  const [cut, choose] = useState<Cut>("all");
  const top = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const dialog = top.current?.closest("dialog");
    if (dialog) dialog.scrollTop = 0;
  }, [editing]);
  const result = useResource<Analysis>(
    auditPath(report.id) +
      "/rounds/" +
      group.round_id +
      "/groups/" +
      group.key +
      "/demand?v=" +
      report.coverage_version +
      (reference?.id || "")
  );
  const data = result.data;
  const part = data?.[cut];
  async function remove() {
    if (!confirm) {
      ask(true);
      return;
    }
    if (!reference) return;
    try {
      await update("demand/" + group.demand_scope + "/" + reference.id, undefined, "DELETE");
      ask(false);
      fail("");
    } catch (err) {
      fail(message(err));
    }
  }
  return (
    <Modal
      title={editing ? "Monthly search demand" : "Buyer context and demand"}
      busy={busy}
      close={close}
      wide
    >
      <div ref={top} className="demand-group">
        <strong>{group.brand}</strong>
        <p className="sl-small">
          {cohort(group)} · {report.rounds.find((r) => r.id === group.round_id)?.name}
        </p>
      </div>
      {result.error ? (
        <Notice error>
          {result.error}{" "}
          <button className="sl-link" onClick={result.retry}>
            Try again
          </button>
        </Notice>
      ) : !data ? (
        <Loading>Comparing questions…</Loading>
      ) : editing ? (
        <ReferenceForm data={data} reference={reference} props={props} done={() => edit(false)} />
      ) : (
        <>
          <p>
            {report.demo ? "Fictional example. " : ""}How often does an answer mention {group.brand}? Each
            question gets equal weight, even when one has more replies.
          </p>
          <Intent data={data} props={props} />
          {!!data.mixed && (
            <Notice>
              Conflicting broad and specific labels for {count(data.mixed, "question")}. Those replies only
              appear under All questions.
            </Notice>
          )}
          <div className="sl-between">
            <h3>Tracked brands</h3>
            <div className="sl-switch demand-switch" role="group" aria-label="Question type">
              {sections.map((s) => (
                <button key={s} disabled={!data[s]} aria-pressed={s === cut} onClick={() => choose(s)}>
                  {titles[s]}
                </button>
              ))}
            </div>
          </div>
          {part && (
            <>
              <div className="demand-table">
                <div className="demand-row">
                  <span>Brand</span>
                  <span>Mention rate</span>
                  <span>Index</span>
                  {reference && <span>Searches / mo</span>}
                </div>
                {part.brands.map((r, i) => (
                  <div className="demand-row" key={data.names[i]}>
                    <b>{data.names[i]}</b>
                    <div>
                      <strong>{show(r.rate)}%</strong>
                      <div className="geo-track" aria-hidden="true">
                        <i style={{ width: r.rate + "%" }} />
                      </div>
                      {r.range && <small>{span(r.range)}</small>}
                    </div>
                    <span>{show(r.index)}</span>
                    {reference && <span>{show(r.volume)}</span>}
                  </div>
                ))}
              </div>
              <p className="sl-small">
                {count(part.questions, "question")} · Index 100 is the average for these brands.{" "}
                {part.draws ? "Ranges show how the rates vary when we resample these questions. " : ""}These
                differences cannot establish why a brand was chosen.
              </p>
              {reference && (
                <p className="demand-source">
                  <b>{report.demo ? "Fictional search demand" : "Owner-supplied search demand"}</b>
                  <br />
                  {scopeText(reference)}
                </p>
              )}
              <Method part={part} reference={reference} />
            </>
          )}
          {error && <Notice error>{error}</Notice>}
          <div className="sl-actions">
            {!report.demo && data.names.length > 1 && (
              <button
                type="button"
                className="sl-btn"
                disabled={busy}
                onClick={() => {
                  ask(false);
                  edit(true);
                  fail("");
                }}
              >
                <PencilLine size={15} />
                {reference ? "Edit search demand" : "Add search demand"}
              </button>
            )}
            <button className="sl-link" onClick={() => exportAnalysis(props, data, reference)}>
              <Download size={15} />
              Export comparison
            </button>
            {!report.demo && reference && (
              <>
                <button className="sl-link muted" onClick={remove} disabled={busy}>
                  <Trash2 size={14} />
                  {confirm ? "Remove from all matching rounds" : "Remove demand"}
                </button>
                {confirm && (
                  <button className="sl-link" onClick={() => ask(false)} disabled={busy}>
                    Keep reference
                  </button>
                )}
              </>
            )}
          </div>
          {!reference && (
            <p className="sl-small">
              {data.names.length > 1
                ? "Optional · Add independent branded search volumes for this list to compare demand with mentions."
                : "Track a competitor on the same questions to compare search demand."}
            </p>
          )}
        </>
      )}
    </Modal>
  );
}
