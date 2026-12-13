import { useState, type FormEvent } from "react";
import { ArrowRight, NotebookPen, Repeat2 } from "lucide-react";
import { dateText, message, reportLink, type Answer, type Report, type Update, type Verdict } from "./model";
import { roundName, searchLabel } from "./geo";
import { Modal, Notice } from "./UI";

const verdicts: Record<Verdict, string> = {
  unreviewed: "Unreviewed",
  recommended: "Recommended",
  considered: "Considered",
  against: "Advised against",
  absent: "Left out",
  unclear: "Unclear",
};
const empty: NonNullable<Answer["review"]> = { verdict: "unreviewed", note: "" };

export function Grade({ answer }: { answer: Answer }) {
  const review = answer.review ?? empty;
  return (
    <div className="answer-review">
      <strong>
        Review · {verdicts[review.verdict]}
        {review.position && " · Position #" + review.position}
      </strong>
      {review.note && <p>{review.note}</p>}
    </div>
  );
}

export function ReviewButton({ answer, update, busy }: { answer: Answer; update: Update; busy: boolean }) {
  const [open, show] = useState(false);
  const [error, setError] = useState("");
  const [review, edit] = useState(answer.review ?? empty);
  async function submit(e: FormEvent) {
    e.preventDefault();
    try {
      await update(`answers/${answer.id}/review`, review, "PUT");
      show(false);
    } catch (e) {
      setError(message(e));
    }
  }
  return (
    <>
      <button
        type="button"
        className="sl-link"
        onClick={() => {
          edit(answer.review ?? empty);
          setError("");
          show(true);
        }}
      >
        <NotebookPen size={15} />
        {!answer.review || answer.review.verdict === "unreviewed" ? "Review answer" : "Edit review"}
      </button>
      {open && (
        <Modal title="Review this answer" busy={busy} close={() => show(false)} wide>
          <p className="review-excerpt">{answer.text}</p>
          <form className="sl-stack" onSubmit={submit}>
            <label>
              How did the assistant treat {answer.brand}?
              <select
                value={review.verdict}
                onChange={(e) => edit({ ...review, verdict: e.target.value as Verdict, position: undefined })}
              >
                {Object.entries(verdicts).map(([v, label]) => (
                  <option key={v} value={v}>
                    {label}
                  </option>
                ))}
              </select>
              <span>Choose “Recommended” only when the assistant suggests the buyer choose the product.</span>
            </label>
            {review.verdict === "recommended" && (
              <label>
                Shortlist position <small>optional</small>
                <input
                  type="number"
                  min={1}
                  max={100}
                  step={1}
                  value={review.position ?? ""}
                  onChange={(e) =>
                    edit({ ...review, position: e.target.value === "" ? undefined : Number(e.target.value) })
                  }
                  placeholder="1 means first choice"
                />
                <span>
                  Only enter a position if the answer explicitly ranks its picks. Leave it blank for an
                  unordered list.
                </span>
              </label>
            )}
            <label>
              Notes <small>optional</small>
              <textarea
                rows={3}
                maxLength={500}
                placeholder="Which requirement or source influenced the answer?"
                value={review.note}
                onChange={(e) => edit({ ...review, note: e.target.value })}
              />
            </label>
            {error && <Notice error>{error}</Notice>}
            <div className="sl-actions end">
              <button type="button" className="sl-btn" disabled={busy} onClick={() => show(false)}>
                Cancel
              </button>
              <button type="submit" disabled={busy} className="sl-btn primary">
                Save review
              </button>
            </div>
          </form>
        </Modal>
      )}
    </>
  );
}

type Group = Report["metrics"]["groups"][number];
type Segment = Group["segments"][number];

function rate(count: number, total: number) {
  return total ? `${count}/${total}` : "—";
}

function rowStats(rows: Segment[]) {
  const sum = (key: "samples" | "mentions" | "cited" | "known" | "recommended" | "graded") =>
    rows.reduce((n, r) => n + r[key], 0);
  return [
    rate(sum("mentions"), sum("samples")),
    rate(sum("cited"), sum("known")),
    rate(sum("recommended"), sum("graded")),
  ];
}

function review(id: string) {
  const el = document.getElementById("observation-" + id) as HTMLDetailsElement | null;
  if (el) {
    el.open = true;
    el.querySelector("summary")?.focus({ preventScroll: true });
    el.scrollIntoView({ block: "start" });
  }
}

function DiscoveryGroup({ group, report }: { group: Group; report: Report }) {
  const { brand, engine, mode, samples, segments, domains, names, misses } = group;
  return (
    <section className="discovery-group">
      <div className="sl-between">
        <h3>
          {brand} · {engine}
        </h3>
        <span className="sl-small">
          {samples} {samples === 1 ? "reply" : "replies"} ·{" "}
          {mode === "web" ? (group.search_setting === "off" ? "API" : "API search") : "Imported"} ·{" "}
          {roundName(report, group.round_id)} · {searchLabel(group.search_setting)}
          {group.context && " · " + group.context}
        </span>
      </div>
      <table aria-label={"Discovery for " + brand + " in " + engine}>
        <thead>
          <tr>
            <th>Question</th>
            <th>Mentions</th>
            <th>Site links</th>
            <th>Recommended</th>
          </tr>
        </thead>
        <tbody>
          {(["broad", "specific"] as const).map((intent) => (
            <tr key={intent}>
              <th scope="row">{intent === "broad" ? "Broad" : "Specific"}</th>
              {rowStats(segments.filter((r) => r.intent === intent)).map((value, i) => (
                <td key={i}>{value === "—" ? <span aria-label="No observation">—</span> : value}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {names.length > 1 && (
        <div className="brand-comparison">
          <strong>Share of tracked mentions</strong>
          <p className="sl-small">
            A name counts once per reply, even when repeated. {group.mentions} total across these names. This
            sample can’t establish market share.
          </p>
          {names.map((name, i) => (
            <div key={name.name} className="tracked-row">
              <span>{name.name}</span>
              <div aria-hidden="true">
                <div className={i === 0 ? "own" : ""} style={{ width: (name.share || 0) + "%" }} />
              </div>
              <span>{rate(name.hits, samples)} replies</span>
              <strong>{name.share === null ? "—" : name.share + "%"}</strong>
            </div>
          ))}
        </div>
      )}
      <details className="segment-breakdown">
        <summary>Buyer segments ({segments.length})</summary>
        {segments.map((s, i) => (
          <div key={i}>
            <strong>{s.segment}</strong> · {s.intent}
            <p className="sl-small">
              {rate(s.mentions, s.samples)} mentions · {rate(s.cited, s.known)} site links ·{" "}
              {rate(s.recommended, s.graded)} recommended
            </p>
            {s.competing > 0 && (
              <p className="sl-small">
                Only competitors appeared in {s.competing} of {s.samples} replies.
              </p>
            )}
          </div>
        ))}
      </details>
      {!!domains.length && (
        <details className="domain-list">
          <summary>Most cited sites</summary>
          <p className="sl-small">
            Each site counts once per reply, including links provided with pasted answers.
          </p>
          {domains.map((d) => (
            <div className="sl-between" key={d.domain}>
              <strong>{d.domain}</strong>
              <span>{rate(d.count, samples)}</span>
            </div>
          ))}
        </details>
      )}
      {!!misses.length && (
        <div className="competitor-misses">
          <strong>Where competitors appeared without {brand}</strong>
          <p className="sl-small">
            Inspect the answer and its sources before deciding what to change. Showing up to eight recent
            replies.
          </p>
          {misses.map((m) => (
            <button className="sl-link" key={m.answer_id} onClick={() => review(m.answer_id)}>
              <span>
                {m.prompt} <small>{m.others.join(" · ")}</small>
              </span>
              <ArrowRight size={15} />
            </button>
          ))}
        </div>
      )}
    </section>
  );
}

export function Observations({ report }: { report: Report }) {
  const { groups, excluded } = report.metrics;
  if (!report.answers.length) return null;
  return (
    <section className="sl-card sl-stack observations">
      <div>
        <h3>Unprompted discovery</h3>
        <p className="sl-small">
          Each group uses one model, collection method and list of tracked names. Site links exclude unknowns.
          Recommendations use your reviews. Small samples can vary.
        </p>
      </div>
      {groups.map((g, i) => (
        <DiscoveryGroup key={i} group={g} report={report} />
      ))}
      {!!report.metrics.overlap?.length && (
        <details className="sl-stack">
          <summary>Which sources do the models share?</summary>
          <p className="sl-small">
            Each fraction shows shared sources over all distinct sources in the pair (Jaccard overlap). We
            compare the latest replies to the same question for the same segment, intent, collection method
            and names. We show up to 12 pairs with known citations.
          </p>
          {report.metrics.overlap.map(({ left, right, urls, domains }) => {
            const a = report.answers.find((x) => x.id === left);
            const b = report.answers.find((x) => x.id === right);
            if (!a || !b) return null;
            return (
              <div key={left + right} className="sl-tip">
                <strong>
                  {a.engine} and {b.engine}
                </strong>
                <p>{a.prompt}</p>
                <p className="sl-small">
                  {a.segment || a.intent} · Shared URLs {urls.shared}/{urls.unique} · Shared domains{" "}
                  {domains.shared}/{domains.unique}
                </p>
                <div className="sl-actions">
                  {[a, b].map((answer) => (
                    <button
                      key={answer.id}
                      type="button"
                      className="sl-link"
                      onClick={() => review(answer.id)}
                    >
                      Review {answer.engine} <ArrowRight size={14} />
                    </button>
                  ))}
                </div>
              </div>
            );
          })}
        </details>
      )}
      {excluded > 0 && (
        <p className="sl-small">
          {excluded} {excluded === 1 ? "answer excluded" : "answers excluded"} because the question named a
          tracked brand or site, or used the “Other” category.
        </p>
      )}
    </section>
  );
}

export function PrintedObservations({ report }: { report: Report }) {
  return (
    <>
      {report.benchmark && (
        <section>
          <h2>Saved buyer questions</h2>
          <p>Tracking {[report.benchmark.brand, ...report.benchmark.competitors].join(" · ")}</p>
          {report.benchmark.questions.map((q, i) => (
            <p key={i}>
              {i + 1}. {q.prompt} · {q.segment || q.intent}
            </p>
          ))}
        </section>
      )}
      {report.metrics.groups.map((g, i) => (
        <section key={i}>
          <h3>
            Unprompted discovery · {g.brand} · {g.engine} · {g.mode} · {roundName(report, g.round_id)} ·{" "}
            {searchLabel(g.search_setting)} {g.context}
          </h3>
          <p>
            {g.samples} replies. Each name counts once per reply. Share uses all tracked mentions in this
            sample.
          </p>
          {g.names.map((n) => (
            <p key={n.name}>
              {n.name} · {rate(n.hits, g.samples)} replies ·{" "}
              {n.share === null ? "No mentions recorded" : n.share + "% of mentions"}
            </p>
          ))}
          {g.segments.map((s, j) => (
            <p key={j}>
              {s.segment} ({s.intent}) · {rate(s.mentions, s.samples)} mentions · {rate(s.cited, s.known)}{" "}
              site links · {rate(s.recommended, s.graded)} recommended
            </p>
          ))}
        </section>
      ))}
      {!!report.metrics.excluded && (
        <p>{report.metrics.excluded} replies excluded from unprompted discovery.</p>
      )}
    </>
  );
}

// An audit can have several runs per question. Compare the newest from each
// audit, without pooling models, pasted vs API responses, or different intents.
function latest(answers: Answer[]) {
  const out = new Map<string, Answer>();
  for (const a of answers) {
    const key = JSON.stringify([
      a.mode,
      a.provider ?? (a.mode === "web" ? "openai" : "import"),
      a.engine,
      a.search_setting ?? (a.mode === "web" ? "on" : "unknown"),
      a.context ?? "",
      a.identity_key ?? "",
      a.brand.toLowerCase(),
      a.intent,
      a.prompt,
      a.segment ?? "",
      Object.keys(a.competitors)
        .map((n) => n.toLowerCase())
        .sort(),
    ]);
    if (!out.has(key)) out.set(key, a);
  }
  return out;
}

function ResultRow({ label, answer }: { label: string; answer: Answer }) {
  return (
    <tr>
      <th scope="row">{label}</th>
      <td>{answer.mentioned ? "Yes" : "No"}</td>
      <td>{answer.cited === null ? "Unknown" : answer.cited ? "Yes" : "No"}</td>
      <td>{verdicts[answer.review?.verdict ?? "unreviewed"]}</td>
    </tr>
  );
}

export function PreviousAnswers({
  previous,
  answers,
  repeat,
}: {
  previous: Report;
  answers: Answer[];
  repeat: (answer: Answer) => void;
}) {
  const prior = latest(previous.answers);
  const current = latest(answers);
  const pairs = Array.from(prior, ([key, before]) => ({ before, after: current.get(key) }));
  const matched = pairs.filter((p) => p.after).length;
  return (
    <details open={pairs.length <= 3} className="sl-card observations repeat-tests">
      <summary>
        Compare with the last audit · {matched}/{pairs.length} repeated
      </summary>
      <p className="sl-small">
        Latest result per question on each audit. Comparisons require the same wording, tracked names,
        segment, question type, provider, model and collection method. Answers may vary between runs.
      </p>
      {pairs.map(({ before, after }) => (
        <section className="repeat-row" key={before.id}>
          <p className="sl-small">
            {before.brand} · {before.engine} · {before.mode === "web" ? "Web search" : "Pasted"} ·{" "}
            {before.intent}
          </p>
          <strong>{before.prompt}</strong>
          <table aria-label={`Comparison for ${before.prompt}`}>
            <thead>
              <tr>
                <th>Audit</th>
                <th>Mention</th>
                <th>Site link</th>
                <th>Your review</th>
              </tr>
            </thead>
            <tbody>
              <ResultRow label="Prior" answer={before} />
              {after && <ResultRow label="Now" answer={after} />}
            </tbody>
          </table>
          <button type="button" className="sl-link" onClick={() => repeat(before)}>
            <Repeat2 size={15} />
            Repeat question
          </button>
        </section>
      ))}
      <a className="sl-link" href={reportLink(previous.id, "answers")}>
        Answers from {dateText(previous.created_at)} <ArrowRight size={15} />
      </a>
    </details>
  );
}
