import { useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowLeft, ArrowRight, Download, Plus, Trash2 } from "lucide-react";
import { auditPath, dateText, message, useResource, type Answer } from "./model";
import { CopyButton, Loading, Notice } from "./UI";
import type { GeoProps } from "./geo";
import { exportTest, type Trial } from "./trials";
import { arms, changes, countText, effects, signed, versions, type Study } from "./rankings";
type Props = GeoProps & { answer: Answer; trial: Trial; back: () => void };
type Task = { prompts: string[]; token: string; index: number };
const path = (p: Props) => "answers/" + p.answer.id + "/trials/" + p.trial.id + "/rankings";

function Create({ props, done, cancel }: { props: Props; done: () => void; cancel: () => void }) {
  const { trial, answer, update, busy } = props;
  const [error, fail] = useState("");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const read = (name: string) => String(form.get(name) ?? "").trim();
    try {
      await update(path(props), {
        alias: read("alias"),
        engine: read("engine"),
        context: read("context"),
        terms: read("terms")
          .split("\n")
          .map((t) => t.trim())
          .filter(Boolean),
      });
      done();
    } catch (err) {
      fail(message(err));
    }
  }
  return (
    <form onSubmit={submit} className="sl-stack">
      <p>
        Would the same offer rank differently with a fictional name? Compare the original and revised text
        under both names. Hold the buyer question and other offers fixed.
      </p>
      <div className="trial-arm">
        <strong>{answer.brand} · Original</strong>
        <p>{trial.documents[trial.target - 1].quote}</p>
        <strong>Proposed wording</strong>
        <p>{trial.proposal}</p>
      </div>
      <fieldset disabled={busy} className="sl-stack">
        <div className="sl-grid2">
          <label>
            Assistant or model
            <input name="engine" required maxLength={70} placeholder="Exact model or version" />
          </label>
          <label>
            Test context
            <input name="context" maxLength={180} placeholder="Market, language, settings" />
          </label>
        </div>
        <label>
          Fictional brand name
          <input name="alias" required minLength={3} maxLength={60} placeholder="Choose an invented name" />
          <span>Use a name you believe is unfamiliar. No trademark or popularity check runs here.</span>
        </label>
        <label>
          Product names to mask <small>optional</small>
          <textarea name="terms" rows={2} maxLength={605} placeholder="One name per line" />
          <span>
            Up to six names. Brand spellings are handled separately. Preserve dimensions, prices and other
            facts.
          </span>
        </label>
      </fieldset>
      <p className="sl-small">
        Plan for {4 * trial.documents.length} fresh chats with web search off. Each offer appears in each
        position once per version. Preparing the test sends nothing to a provider.
      </p>
      {error && <Notice error>{error}</Notice>}
      <div className="sl-actions">
        <button className="sl-btn primary" disabled={busy}>
          Prepare ranking test <ArrowRight size={15} />
        </button>
        <button className="sl-btn" type="button" onClick={cancel} disabled={busy}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function Collect({ props, study }: { props: Props; study: Study }) {
  const { report, busy, update } = props;
  const endpoint = path(props) + "/" + study.id;
  const [error, fail] = useState("");
  const task = useResource<Task>(auditPath(report.id) + "/" + endpoint + "/prompts?v=" + study.version);
  if (task.error)
    return (
      <Notice error>
        {task.error}{" "}
        <button className="sl-link" onClick={task.retry}>
          Try again
        </button>
      </Notice>
    );
  if (!task.data) return <Loading>Preparing rankings…</Loading>;
  const data = task.data;
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const replies = data.prompts.map((_, i) => String(form.get("ranking" + i) ?? "").trim());
    try {
      await update(endpoint + "/orders", { token: data.token, replies });
    } catch (err) {
      fail(message(err));
    }
  }
  return (
    <form className="sl-stack" onSubmit={submit}>
      <h3>
        Order {data.index + 1} of {study.blocks.length}
      </h3>
      <p>
        Use four separate new chats on <strong>{study.engine}</strong> with search off. Check the text for
        identifying details and factual changes before sending. Paste only the full list of option numbers
        each chat returns, best first.
      </p>
      <fieldset className="sl-stack" disabled={busy}>
        {data.prompts.map((text, i) => {
          const letter = "ABCD"[i];
          return (
            <div className="rank-packet" key={letter}>
              <div className="sl-between">
                <strong>Chat {letter}</strong>
                <CopyButton value={text} label={"Copy prompt " + letter} />
              </div>
              <details>
                <summary>Review prompt {letter}</summary>
                <pre tabIndex={0} role="region" aria-label={"Full ranking prompt " + letter}>
                  {text}
                </pre>
              </details>
              <label>
                Ranking {letter}
                <input
                  name={"ranking" + i}
                  required
                  maxLength={200}
                  placeholder={"[" + study.blocks.map((_, j) => j + 1).join(", ") + "]"}
                  autoComplete="off"
                />
              </label>
            </div>
          );
        })}
      </fieldset>
      {error && <Notice error>{error}</Notice>}
      <div className="sl-actions">
        <button className="sl-btn primary" disabled={busy}>
          Save four rankings <ArrowRight size={15} />
        </button>
      </div>
      <p className="sl-small">
        Combined results appear only after all offers have been shown in every position. Saved orders remain
        available if you leave.
      </p>
    </form>
  );
}

function Results({ study }: { study: Study }) {
  const result = study.summary!;
  return (
    <div className="sl-stack rank-results">
      <h3>Mean position across all orders</h3>
      <p className="sl-small">First place is 1. A longer bar shows a better average position.</p>
      <div className="rank-means">
        {arms.map((arm) => (
          <div key={arm}>
            <span>{versions[arm]}</span>
            <strong>{result.means[arm]}</strong>
            <div className="geo-track" aria-hidden="true">
              <i
                style={{
                  width: (100 * (study.blocks.length + 1 - result.means[arm])) / study.blocks.length + "%",
                }}
              />
            </div>
          </div>
        ))}
      </div>
      <h3>Positions gained</h3>
      <div className="rank-gains">
        {changes.map((key) => (
          <div key={key}>
            <span>{effects[key]}</span>
            <b>{signed(result[key])}</b>
          </div>
        ))}
      </div>
      <p className="sl-small">
        Positive values mean the revision moved up relative to the original, or the real name moved up
        relative to the stand-in. The last line subtracts the revision gain under the stand-in from the gain
        under the real name.
      </p>
      <Notice>
        A single rotation is exploratory. A name can carry associations and product details can reveal the
        brand. Test with new questions and repeat discovery separately.
      </Notice>
    </div>
  );
}

function Orders({ study }: { study: Study }) {
  return (
    <details className="trial-documents">
      <summary>Inspect recorded rankings</summary>
      {study.blocks.map(
        (b, i) =>
          b.rankings && (
            <div key={i} className="trial-arm">
              <strong>
                Order {i + 1} · Target option {b.target}
              </strong>
              <p>
                Excerpts shown in order {b.order.map((n) => n + 1).join(", ")} · {dateText(b.recorded!)}
              </p>
              {b.arms.map((arm, k) => (
                <p key={arm}>
                  Chat {"ABCD"[k]} · {versions[arm]}
                  <br />
                  Best first · {b.rankings![arm].join(" → ")} · Target rank {b.ranks![arm]}
                </p>
              ))}
            </div>
          )
      )}
    </details>
  );
}

export function GeoRankings(props: Props) {
  const { trial, report, busy, update, back } = props;
  const studies = trial.rankings ?? [];
  const [id, pick] = useState("");
  const study = studies.find((s) => s.id === id) ?? studies[0];
  const [adding, create] = useState(false);
  const [error, fail] = useState("");
  const [confirm, ask] = useState<"undo" | "delete">();
  const top = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const d = top.current?.closest("dialog");
    if (d) d.scrollTop = 0;
    ask(undefined);
    fail("");
  }, [study?.id, study?.version, adding]);
  async function remove(action: "undo" | "delete") {
    if (confirm !== action) {
      ask(action);
      return;
    }
    try {
      await update(
        path(props) + "/" + study.id + (action === "undo" ? "/last/" + study.version : ""),
        undefined,
        "DELETE"
      );
      if (action === "delete") pick("");
      ask(undefined);
    } catch (err) {
      fail(message(err));
    }
  }
  return (
    <>
      <div className="sl-between" ref={top}>
        <button className="sl-link" onClick={back} disabled={busy}>
          <ArrowLeft size={15} />
          Back to source test
        </button>
        {study && !adding && (
          <button type="button" className="sl-link" onClick={() => exportTest(trial, report.demo)}>
            <Download size={15} />
            Export test
          </button>
        )}
      </div>
      <div className="geo-trial-intro">
        <p className="kicker">{report.demo ? "Fictional example · " : ""}Search off · Supplied offers only</p>
        <h3>{trial.question}</h3>
      </div>
      {adding || !study ? (
        <Create
          props={props}
          done={() => {
            pick("");
            create(false);
          }}
          cancel={() => (study ? create(false) : back())}
        />
      ) : (
        <>
          {studies.length > 1 && (
            <label>
              Saved ranking test
              <select disabled={busy} value={study.id} onChange={(e) => pick(e.target.value)}>
                {studies.map((s, i) => (
                  <option key={s.id} value={s.id}>
                    {studies.length - i} · {s.engine} · {s.alias} · {dateText(s.created_at)}
                  </option>
                ))}
              </select>
            </label>
          )}
          <div className="rank-progress">
            <strong>
              {study.brand} / {study.alias}
            </strong>
            <p className="sl-small">{[study.engine, study.context].filter(Boolean).join(" · ")}</p>
            <p>{countText(study)}</p>
            <progress
              aria-label="Completed orders"
              max={study.blocks.length}
              value={study.blocks.filter((b) => b.rankings).length}
            />
          </div>
          {study.warnings.map((w, i) => (
            <Notice key={i}>{w}</Notice>
          ))}
          {study.summary ? (
            <Results study={study} />
          ) : (
            <Collect key={study.id + study.version} props={props} study={study} />
          )}
          {study.blocks.some((b) => b.rankings) && <Orders study={study} />}
          {!report.demo && (
            <div className="sl-actions">
              <button className="sl-link" onClick={() => create(true)} disabled={busy}>
                <Plus size={15} />
                Another ranking test
              </button>
              {study.blocks.some((b) => b.rankings) && (
                <button className="sl-link muted" onClick={() => remove("undo")} disabled={busy}>
                  {confirm === "undo" ? "Confirm undo" : "Undo last order"}
                </button>
              )}
              <button className="sl-link muted" onClick={() => remove("delete")} disabled={busy}>
                <Trash2 size={15} />
                {confirm === "delete" ? "Confirm deletion of ranking test" : "Delete ranking test"}
              </button>
              {confirm && (
                <button className="sl-link" onClick={() => ask(undefined)} disabled={busy}>
                  Cancel
                </button>
              )}
            </div>
          )}
          {error && <Notice error>{error}</Notice>}
        </>
      )}
    </>
  );
}
