import { useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowRight, Download, Plus, Trash2 } from "lucide-react";
import { CopyButton, Loading, Modal, Notice } from "./UI";
import { auditPath, dateText, message, useResource, type Answer } from "./model";
import { GeoRankings } from "./GeoRankings";
import { methods, type GeoProps } from "./geo";
import {
  choice,
  dimensions,
  exportTest,
  grouped,
  type Prompts,
  type Rating,
  type Run,
  type Trial,
  type TrialOptions,
} from "./trials";

type Props = GeoProps & { answer: Answer; options?: TrialOptions; close: () => void };
type View = Props & { trial: Trial; done: () => void };
type Stage = "new" | "record" | "review" | "rankings";
type Extra = { url: string; quote: string };

const endpoint = (a: Answer) => "answers/" + a.id + "/trials";
const faces = Object.keys(dimensions) as Rating[];

function Setup({
  answer,
  options,
  update,
  busy,
  done,
}: {
  answer: Answer;
  options: TrialOptions;
  update: GeoProps["update"];
  busy: boolean;
  done: () => void;
}) {
  const [primary, select] = useState(options.originals[0]?.id);
  const [selected, pick] = useState<string[]>([]);
  const [extra, add] = useState<Extra[]>(options.controls.length ? [] : [{ url: "", quote: "" }]);
  const [error, fail] = useState("");
  const count = selected.length + extra.length;
  function edit(i: number, patch: Partial<Extra>) {
    add(extra.map((p, k) => (k === i ? { ...p, ...patch } : p)));
  }
  async function submit(e: FormEvent) {
    e.preventDefault();
    try {
      await update(endpoint(answer), {
        original: primary,
        version: options.version,
        selected,
        pasted: extra,
      });
      done();
    } catch (e) {
      fail(message(e));
    }
  }
  const change = answer.experiment!;
  if (!options.originals.length)
    return (
      <Notice>
        No usable original passage is available. Audit the page or a readable draft to compare two versions.
      </Notice>
    );
  return (
    <form onSubmit={submit}>
      <fieldset disabled={busy} className="sl-stack">
        <div>
          <h3>1. Select the passage to replace</h3>
          <p>
            Pick the audited passage that the proposal is meant to replace. All other excerpts stay fixed.
          </p>
        </div>
        <div className="geo-trial-passages" role="group" aria-label="Original passage">
          {options.originals.map((p) => (
            <label className="geo-trial-option" key={p.id}>
              <input
                type="radio"
                required
                name="original"
                checked={primary === p.id}
                onChange={() => select(p.id)}
              />
              <span>{p.quote}</span>
            </label>
          ))}
        </div>
        <div className="geo-change">
          <span className="kicker">Revision · {methods[change.method]}</span>
          <p>{change.proposal}</p>
          {change.warnings.map((w) => (
            <p key={w} className="geo-warn">
              {w}
            </p>
          ))}
        </div>
        <div>
          <h3>2. Choose other sources</h3>
          <p>
            Keep one to four outside excerpts in both prompts. Use one per URL. Review the text and remove
            private information. Pasted URLs are saved locally and never fetched here.
          </p>
        </div>
        {!!options.controls.length && (
          <div className="geo-trial-passages" role="group" aria-label="Saved excerpts">
            {options.controls.map((p) => (
              <label className="geo-trial-option" key={p.id}>
                <input
                  type="checkbox"
                  disabled={count >= 4 && !selected.includes(p.id)}
                  checked={selected.includes(p.id)}
                  onChange={(e) =>
                    pick(e.target.checked ? [...selected, p.id] : selected.filter((k) => k !== p.id))
                  }
                />
                <span>
                  {p.quote}
                  <small>
                    {p.role === "source" ? "Outside source" : "Competitor"} · {p.url}
                  </small>
                </span>
              </label>
            ))}
          </div>
        )}
        {extra.map((p, i) => (
          <div key={i} className="sl-stack geo-trial-control">
            <div className="sl-between">
              <h4>Pasted source {i + 1}</h4>
              <button type="button" className="sl-link" onClick={() => add(extra.filter((_, k) => k !== i))}>
                Remove source
              </button>
            </div>
            <label>
              Outside URL
              <input
                required
                value={p.url}
                maxLength={2500}
                onChange={(e) => edit(i, { url: e.target.value })}
                placeholder="example.com/review"
              />
            </label>
            <label>
              Verbatim excerpt
              <textarea
                rows={3}
                value={p.quote}
                required
                minLength={10}
                maxLength={1800}
                onChange={(e) => edit(i, { quote: e.target.value })}
              />
            </label>
          </div>
        ))}
        {count < 4 && (
          <button className="sl-link" type="button" onClick={() => add([...extra, { url: "", quote: "" }])}>
            <Plus size={15} />
            Paste another source
          </button>
        )}
        <p className="sl-small">
          This saves a local snapshot. You can copy two prompts next. Nothing is sent to an assistant
          automatically.
        </p>
        {error && <Notice error>{error}</Notice>}
        <div className="sl-actions">
          <button className="sl-btn primary" disabled={!count}>
            Prepare prompts <ArrowRight size={16} />
          </button>
        </div>
      </fieldset>
    </form>
  );
}

function Documents({ trial }: { trial: Trial }) {
  const original = trial.documents[trial.target - 1];
  return (
    <details className="trial-documents">
      <summary>See the {trial.documents.length} source excerpts and the edit</summary>
      <p className="sl-small">
        Target [{trial.target}] · {original.title} · {original.url || "Draft"}
      </p>
      <div className="sl-grid2">
        <div className="trial-arm">
          <strong>Original</strong>
          <p>{original.quote}</p>
        </div>
        <div className="trial-arm">
          <strong>Revision</strong>
          <p>{trial.proposal}</p>
        </div>
      </div>
      {trial.warnings.map((w) => (
        <p key={w} className="geo-warn">
          {w}
        </p>
      ))}
      {trial.documents.map(
        (doc, i) =>
          i + 1 !== trial.target && (
            <div className="trial-arm" key={i}>
              <strong>
                [{i + 1}] {doc.role === "pasted" ? "Supplied by reviewer" : "Saved research"}
              </strong>
              <p>{doc.quote}</p>
              <p className="sl-small">{doc.url}</p>
            </div>
          )
      )}
    </details>
  );
}

function Collect({ report, answer, trial, update, busy, done }: View) {
  const path = endpoint(answer) + "/" + trial.id;
  const task = useResource<Prompts>(auditPath(report.id) + "/" + path + "/prompts?pair=" + trial.order);
  const [error, fail] = useState("");
  const last = trial.runs[0];
  if (task.error)
    return (
      <Notice error>
        {task.error}{" "}
        <button className="sl-link" onClick={task.retry}>
          Retry
        </button>
      </Notice>
    );
  if (!task.data) return <Loading>Preparing the two prompts…</Loading>;
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    const ratings = Object.fromEntries(faces.flatMap((k) => (data.get(k) ? [[k, data.get(k)]] : [])));
    try {
      await update(path + "/runs", {
        a: data.get("a"),
        b: data.get("b"),
        engine: data.get("engine"),
        context: data.get("context"),
        note: data.get("note"),
        token: task.data!.token,
        ratings,
      });
      done();
    } catch (e) {
      fail(message(e));
    }
  }
  return (
    <form onSubmit={submit}>
      <fieldset disabled={busy} className="sl-stack">
        <div className="sl-stack">
          <h3>Collect a fresh pair</h3>
          <p>
            Open two new chats with the same assistant, settings and web search off. Use one prompt per chat.
            Paste each complete reply, including the source numbers. Both chats see the same documents except
            for the target passage.
          </p>
          <p className="sl-small">
            Avoid importing these replies under Answers. They were given the source text. Each new pair swaps
            the order of the two prompts.
          </p>
          <Documents trial={trial} />
          <div className="sl-grid2">
            <label>
              Assistant or model
              <input
                name="engine"
                defaultValue={last?.engine}
                placeholder="Model and version"
                maxLength={70}
                required
              />
            </label>
            <label>
              Test conditions <small>optional</small>
              <input
                name="context"
                defaultValue={last?.context}
                maxLength={180}
                placeholder="English · No search · Same settings"
              />
            </label>
          </div>
          <div className="sl-grid2">
            {(["a", "b"] as const).map((k) => {
              const label = k.toUpperCase();
              return (
                <div className="trial-arm" key={k}>
                  <div className="sl-between">
                    <h4>Prompt {label}</h4>
                    <CopyButton value={task.data![k]} label={"Copy prompt " + label} />
                  </div>
                  <details>
                    <summary>Review prompt {label}</summary>
                    <pre tabIndex={0} role="region" aria-label={"Full prompt " + label}>
                      {task.data![k]}
                    </pre>
                  </details>
                  <label>
                    Reply {label}
                    <textarea
                      required
                      rows={7}
                      name={k}
                      maxLength={12000}
                      placeholder="Keep inline citations such as [1] and [2]."
                    />
                  </label>
                </div>
              );
            })}
          </div>
        </div>
        <details className="trial-ratings">
          <summary>Review the two answers by hand · Optional</summary>
          <p>
            Consider the target source [{trial.target}] in each answer. Choose the stronger reply for each
            question you can assess. Skip any you cannot judge. These are your impressions, separate from the
            citation counts.
          </p>
          {faces.map((k) => (
            <label className="trial-rating" key={k}>
              <span>
                {dimensions[k][0]}
                <small>{dimensions[k][1]}</small>
              </span>
              <select name={k} aria-label={dimensions[k][0]}>
                <option value="">Unrated</option>
                <option value="a">Reply A</option>
                <option value="b">Reply B</option>
                <option value="tie">Tie</option>
              </select>
            </label>
          ))}
        </details>
        <label>
          Reviewer notes <small>optional</small>
          <textarea
            rows={2}
            maxLength={600}
            name="note"
            placeholder="Did either answer overstate the claims or miss a condition?"
          />
        </label>
        {error && <Notice error>{error}</Notice>}
        <div className="sl-actions">
          <button className="sl-btn primary">
            Compare replies <ArrowRight size={16} />
          </button>
        </div>
      </fieldset>
    </form>
  );
}

function Reading({ label, outcome, letter }: { label: string; outcome: Run["original"]; letter: string }) {
  const m = outcome.exposure;
  return (
    <div className="trial-arm">
      <span className="kicker">
        {label} · Reply {letter}
      </span>
      <strong className="trial-number">{m ? m.word_share + "%" : "Unmeasured"}</strong>
      {m ? (
        <p className="sl-small">Linked word share · {m.weighted_share}% position adjusted</p>
      ) : (
        <p className="sl-small">{outcome.reason}</p>
      )}
      <p className="geo-pair-text">{outcome.text}</p>
      {m && (
        <p className="sl-small">
          {outcome.cited
            ? "Target cited in " +
              (m.positions.length === 1 ? "sentence " : "sentences ") +
              m.positions.join(", ")
            : "Only the other sources were cited."}
        </p>
      )}
    </div>
  );
}

function Results({ trial, report, update, busy, answer }: View) {
  const [id, pick] = useState("");
  const [remove, confirm] = useState(false);
  const [error, fail] = useState("");
  const run = trial.runs.find((r) => r.id === id) ?? trial.runs[0];
  const summary = grouped(trial.runs);
  const measured = run.original.exposure && run.revised.exposure;
  const rated = faces.filter((k) => run.ratings[k]);
  async function discard() {
    try {
      await update(endpoint(answer) + "/" + trial.id + "/runs/" + run.id, undefined, "DELETE");
      pick("");
      confirm(false);
    } catch (e) {
      fail(message(e));
    }
  }
  return (
    <>
      {trial.runs.length > 1 && (
        <>
          <h3>Paired results by model and conditions</h3>
          {summary.map((item, i) => (
            <div className="geo-trial-stats" key={i}>
              <strong>{item.label}</strong>
              <p className="sl-small">
                {item.eligible} of {item.total} pairs have usable citations on both sides.
              </p>
              <div className="geo-trial-grid">
                <b>Measure</b>
                <b>Original</b>
                <b>Revision</b>
              </div>
              {["Target cited", "Mean word share", "Position adjusted"].map((name, k) => (
                <div className="geo-trial-grid" key={name}>
                  <span>{name}</span>
                  <strong>{item.original[k]}</strong>
                  <strong>{item.revised[k]}</strong>
                </div>
              ))}
            </div>
          ))}
          <label>
            Recorded pair
            <select
              value={run.id}
              onChange={(e) => {
                pick(e.target.value);
                confirm(false);
                fail("");
              }}
            >
              {trial.runs.map((r, i) => (
                <option key={r.id} value={r.id}>
                  {trial.runs.length - i} · {r.engine} · {dateText(r.created_at)}
                </option>
              ))}
            </select>
          </label>
        </>
      )}
      <div className="sl-between">
        <h3>
          {run.engine} · {run.context || "Fixed sources"}
        </h3>
        <span className="sl-small">{dateText(run.created_at)}</span>
      </div>
      <div className="sl-grid2 geo-trial-results">
        <Reading label="Original" outcome={run.original} letter={run.revision === "a" ? "B" : "A"} />
        <Reading label="Revision" outcome={run.revised} letter={run.revision === "a" ? "A" : "B"} />
      </div>
      {!measured && (
        <Notice>
          This pair is excluded from averages because at least one answer has no usable inline references.
          Keep it for review or repeat both prompts.
        </Notice>
      )}
      <p className="sl-small">
        Source [{trial.target}] is your passage. Words in each sentence are shared across its distinct
        numbered sources. The position adjustment gives earlier sentences more weight. Check whether each
        citation actually supports the claim.
      </p>
      {!!rated.length && (
        <details className="trial-ratings">
          <summary>Reviewer impressions ({rated.length})</summary>
          {rated.map((k) => (
            <div className="trial-rating" key={k}>
              <span>
                {dimensions[k][0]}
                <small>{dimensions[k][1]}</small>
              </span>
              <strong>{choice(run, k)}</strong>
            </div>
          ))}
        </details>
      )}
      {!!run.note && <p>Reviewer note · {run.note}</p>}
      <Documents trial={trial} />
      {!report.demo && (
        <div className="sl-actions">
          <button
            type="button"
            className="sl-link"
            disabled={busy}
            onClick={() => (remove ? void discard() : confirm(true))}
          >
            <Trash2 size={14} />
            {remove ? "Confirm removal of this pair" : "Remove this pair"}
          </button>
          {remove && (
            <button type="button" className="sl-link" onClick={() => confirm(false)}>
              Keep pair
            </button>
          )}
        </div>
      )}
      {error && <Notice error>{error}</Notice>}
    </>
  );
}

export function GeoTrials(props: Props) {
  const { report, answer, close, busy, options, update } = props;
  const trials = answer.trials ?? [];
  const [id, pick] = useState("");
  const [stage, show] = useState<Stage>();
  const [remove, confirm] = useState(false);
  const [error, fail] = useState("");
  const trial = trials.find((t) => t.id === id) ?? trials[0];
  const phase = !trial
    ? "new"
    : stage === "review" && !trial.runs.length
      ? "record"
      : (stage ?? (trial.runs.length ? "review" : "record"));
  const top = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const modal = top.current?.closest("dialog");
    if (modal) modal.scrollTop = 0;
  }, [trial?.id, phase, trial?.order]);
  function change(stage?: Stage) {
    confirm(false);
    show(stage);
    fail("");
  }
  async function discard() {
    try {
      await update(endpoint(answer) + "/" + trial.id, undefined, "DELETE");
      if (trials.length === 1 && !options) {
        close();
        return;
      }
      pick("");
      change();
    } catch (e) {
      fail(message(e));
    }
  }
  const selected = { ...props, trial, done: () => change("review") };
  if (trial && phase === "rankings")
    return (
      <Modal title="Name and wording test" close={close} busy={busy} wide>
        <GeoRankings {...props} trial={trial} back={() => change()} />
      </Modal>
    );
  return (
    <Modal title="Test with fixed sources" close={close} busy={busy} wide>
      <div className="geo-trial-intro" ref={top}>
        <p className="kicker">{report.demo ? "Fictional example · " : ""}Controlled copy comparison</p>
        <h3>{answer.prompt}</h3>
        <p>
          Both chats receive your text. This tests how the answer uses it. A separate live retest is needed to
          measure discovery. These replies stay out of GEO visibility rates.
        </p>
      </div>
      {phase === "new" && options && answer.experiment ? (
        <>
          <Setup
            options={options}
            answer={answer}
            busy={busy}
            update={update}
            done={() => {
              pick("");
              change("record");
            }}
          />
          {trial && (
            <button className="sl-link" disabled={busy} onClick={() => change()}>
              Back to saved test
            </button>
          )}
        </>
      ) : (
        trial && (
          <>
            {trials.length > 1 && (
              <label>
                Saved test
                <select
                  value={trial.id}
                  onChange={(e) => {
                    pick(e.target.value);
                    change();
                  }}
                  disabled={busy}
                >
                  {trials.map((t, i) => (
                    <option value={t.id} key={t.id}>
                      {trials.length - i} · {methods[t.method]} · {dateText(t.created_at)}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {trial.version !== options?.version && (
              <Notice>
                This test keeps the earlier proposal and its supporting passages. Your current edit is
                separate.
              </Notice>
            )}
            <div className="sl-between">
              <div className="sl-actions">
                {phase === "review" && !report.demo && (
                  <button className="sl-btn primary" onClick={() => change("record")}>
                    Add a pair
                  </button>
                )}
                {phase === "record" && trial.runs.length > 0 && (
                  <button className="sl-btn" onClick={() => change("review")}>
                    Back to results
                  </button>
                )}
              </div>
              {(!report.demo || trial.rankings?.length) && (
                <button className="sl-link" type="button" disabled={busy} onClick={() => change("rankings")}>
                  {trial.rankings?.length ? "View name and wording test" : "Compare name and wording"}{" "}
                  <ArrowRight size={15} />
                </button>
              )}
              <button className="sl-link" type="button" onClick={() => exportTest(trial, report.demo)}>
                <Download size={15} />
                Export test
              </button>
            </div>
            {phase === "record" ? (
              <Collect key={trial.id + trial.order} {...selected} />
            ) : (
              <Results key={trial.id} {...selected} />
            )}
            {!report.demo && (
              <div className="geo-trial-footer">
                <div className="sl-actions">
                  {options && (
                    <button className="sl-link" type="button" disabled={busy} onClick={() => change("new")}>
                      <Plus size={15} />
                      Set up another test
                    </button>
                  )}
                  <button
                    className="sl-link"
                    type="button"
                    disabled={busy}
                    onClick={() => (remove ? void discard() : confirm(true))}
                  >
                    <Trash2 size={15} />
                    {remove
                      ? trial.rankings?.length
                        ? "Delete the test, pairs and rankings"
                        : "Delete the test and all its pairs"
                      : "Delete test"}
                  </button>
                  {remove && (
                    <button className="sl-link" disabled={busy} onClick={() => confirm(false)}>
                      Cancel
                    </button>
                  )}
                </div>
                {error && <Notice error>{error}</Notice>}
              </div>
            )}
          </>
        )
      )}
    </Modal>
  );
}
