import { useState, type FormEvent } from "react";
import { ArrowRight, NotebookPen, Repeat2 } from "lucide-react";
import { dateText, message, reportLink, type Answer, type Report, type Update, type Verdict } from "./model";
import { Modal, Notice } from "./UI";

const verdicts: Record<Verdict, string> = {
  unreviewed: "Unreviewed",
  recommended: "Recommended",
  considered: "Considered",
  against: "Advised against",
  absent: "Left out",
  unclear: "Unclear",
};
const empty = { verdict: "unreviewed" as const, note: "" };

export function Grade({ answer }: { answer: Answer }) {
  const review = answer.review ?? empty;
  return (
    <div className="answer-review">
      <strong>Review · {verdicts[review.verdict]}</strong>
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
                onChange={(e) => edit({ ...review, verdict: e.target.value as Verdict })}
              >
                {Object.entries(verdicts).map(([v, label]) => (
                  <option key={v} value={v}>
                    {label}
                  </option>
                ))}
              </select>
              <span>Choose “Recommended” only when the assistant suggests the buyer choose the product.</span>
            </label>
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

function rates(answers: Answer[]) {
  const linked = answers.filter((a) => a.cited !== null);
  const reviewed = answers.filter((a) => a.review && a.review.verdict !== "unreviewed");
  return [
    { label: "Mentions", count: answers.filter((a) => a.mentioned).length, total: answers.length },
    { label: "Site links", count: linked.filter((a) => a.cited).length, total: linked.length },
    {
      label: "Recommended",
      count: reviewed.filter((a) => a.review?.verdict === "recommended").length,
      total: reviewed.length,
    },
  ];
}

// Never pool unlike providers or add a primed answer to the discovery sample.
export function Observations({ answers }: { answers: Answer[] }) {
  const groups = new Map<string, Answer[]>();
  let excluded = 0;
  for (const a of answers) {
    if (a.prompted || a.intent === "other") {
      excluded++;
      continue;
    }
    const key = JSON.stringify([a.engine, a.mode, a.brand.toLowerCase()]);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key)!.push(a);
  }
  if (!answers.length) return null;
  return (
    <section className="sl-card sl-stack observations">
      <div>
        <h3>Unprompted discovery</h3>
        <p className="sl-small">
          Each fraction counts answers with that result. Site links exclude unknowns. Recommendations use your
          reviews. Small samples can vary.
        </p>
      </div>
      {Array.from(groups, ([key, group]) => {
        const { brand, engine, mode } = group[0];
        return (
          <div key={key}>
            <div className="sample-label">
              {brand} · {engine}
              {mode === "web" && " · API"}
            </div>
            <table>
              <thead>
                <tr>
                  <th>Question</th>
                  {rates(group).map((r) => (
                    <th key={r.label}>{r.label}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {(["broad", "specific"] as const).map((intent) => (
                  <tr key={intent}>
                    <th scope="row">{intent === "broad" ? "Broad" : "Specific"}</th>
                    {rates(group.filter((a) => a.intent === intent)).map((r) => (
                      <td key={r.label}>
                        {r.total ? `${r.count}/${r.total}` : <span aria-label="No observation">—</span>}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
      })}
      {excluded > 0 && (
        <p className="sl-small">
          {excluded} {excluded === 1 ? "answer excluded" : "answers excluded"} because the question named the
          brand or site, or used the “Other” category.
        </p>
      )}
    </section>
  );
}

// An audit can have several runs per question. Compare the newest from each
// audit, without pooling models, pasted vs API responses, or different intents.
function latest(answers: Answer[]) {
  const out = new Map<string, Answer>();
  for (const a of answers) {
    const key = JSON.stringify([a.mode, a.engine, a.brand.toLowerCase(), a.intent, a.prompt]);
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
        Latest result per question on each audit. Comparisons require the same wording, brand, question type,
        model and collection method. Answers may vary between runs.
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
