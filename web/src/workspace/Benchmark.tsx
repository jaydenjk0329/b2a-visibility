import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  ArrowRight,
  Check,
  Download,
  Globe2,
  ListChecks,
  LoaderCircle,
  Pencil,
  Plus,
  Trash2,
  Upload,
} from "lucide-react";
import { latestRound, roundName } from "./geo";
import { download, message, type Report, type Settings, type Update } from "./model";
import {
  discoveryReason,
  questionReasons,
  providerLabel,
  type Plan,
  type Provider,
  type TestPrompt,
} from "./intelligence";
import { CopyButton, Modal, Notice } from "./UI";

type Props = { report: Report; previous?: Report; settings: Settings; update: Update; busy: boolean };
type DialogProps = Props & { close: () => void };
export type Seed = TestPrompt & Pick<Plan, "brand" | "competitors">;
const emptyQuestion: TestPrompt = { intent: "specific", prompt: "", segment: "" };
const intentLabel = { broad: "Broad", specific: "Specific", other: "Other" };
const cleanNames = (list: string) =>
  list
    .split(",")
    .map((n) => n.trim())
    .filter(Boolean);
const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();
const promptsFor = (plan: Plan) =>
  plan.questions.map((q) => ({ ...q, brand: plan.brand, competitors: plan.competitors }));

function exportAnswers(report: Report) {
  // Avoid interpreting names, notes or model text as spreadsheet formulae.
  const field = (value: unknown) => {
    const text = String(value ?? "");
    const cleaned = /^[\u0000-\u0020]*[=+@-]|^[\r\n\t]/.test(text) ? "'" + text : text;
    return '"' + cleaned.replace(/"/g, '""') + '"';
  };
  const rows: unknown[][] = [
    [
      "recorded_at",
      "provider",
      "engine",
      "mode",
      "intent",
      "segment",
      "prompt",
      "brand",
      "brand_or_site_in_question",
      "other_names_in_question",
      "mentioned",
      "site_cited",
      "human_review",
      "notes",
      "tracked_names",
      "other_mentions",
      "cited_urls",
      "reported_queries",
      "site_linked_sentences",
      "site_word_share_pct",
      "site_position_adjusted_share_pct",
      "answer",
      "round",
      "search_setting",
      "test_context",
      "matched_aliases",
      "prompted_by_settings",
      "additional_site_links",
      "brand_settings_key",
      "audited_url",
      "page_link_status",
      "matching_citations",
      "reviewed_shortlist_position",
    ],
  ];
  for (const a of report.answers) {
    rows.push([
      a.created_at,
      a.provider ?? (a.mode === "web" ? "openai" : "import"),
      a.engine,
      a.mode,
      a.intent,
      a.segment,
      a.prompt,
      a.brand,
      a.prompted,
      a.primed_competitors?.join(" | "),
      a.mentioned,
      a.cited ?? "unknown",
      a.review?.verdict ?? "unreviewed",
      a.review?.note,
      Object.keys(a.competitors).join(" | "),
      Object.keys(a.competitors)
        .filter((n) => a.competitors[n])
        .join(" | "),
      a.sources.map((s) => s.url).join(" | "),
      a.queries.join(" | "),
      a.exposure?.positions.join(" | "),
      a.exposure?.word_share,
      a.exposure?.weighted_share,
      a.text,
      roundName(report, a.round_id),
      a.search_setting ?? (a.mode === "web" ? "on" : "unknown"),
      a.context,
      a.matched_aliases?.join(" | "),
      a.prompted_by?.join(" | "),
      a.sources
        .filter((s) => s.declared)
        .map((s) => s.url)
        .join(" | "),
      a.identity_key,
      report.url,
      a.destination,
      a.page_links?.join(" | "),
      a.review?.position,
    ]);
  }
  download(
    "answers-" + report.id + ".csv",
    "\ufeff" + rows.map((row) => row.map(field).join(",")).join("\r\n") + "\r\n",
    "text/csv;charset=utf-8"
  );
}

function PlanEditor({ report, previous, close, update, busy }: DialogProps) {
  const initial = report.benchmark;
  const choices = [...report.suggested_questions, ...(report.interpretation?.questions ?? [])];
  const savedQuestions = initial?.questions ?? choices.filter((q) => q.intent !== "other").slice(0, 3);
  const [brand, setBrand] = useState(initial?.brand ?? report.brand);
  const [peers, setPeers] = useState(initial?.competitors.join(", ") ?? "");
  const [questions, setQuestions] = useState<TestPrompt[]>(
    savedQuestions.length ? savedQuestions : [emptyQuestion]
  );
  const [error, setError] = useState("");
  const ids = useRef(questions.map((_, i) => i));
  const next = useRef(questions.length);
  const names = cleanNames(peers);
  const warnings = questions.map((q) => discoveryReason(report, brand, names, q));
  const available = choices.filter(
    (a, i) =>
      choices.findIndex((b) => same(a.prompt, b.prompt)) === i &&
      !questions.some((q) => same(q.prompt, a.prompt))
  );
  const competitors = Array.from(
    new Set(
      (report.research?.pages ?? [])
        .filter((p) => p.role === "competitor")
        .map((p) => p.facts?.brand)
        .filter((n) => !!n && !same(n, brand) && !names.some((name) => same(name, n)))
    )
  );
  function restore(plan: Plan) {
    setBrand(plan.brand);
    setPeers(plan.competitors.join(", "));
    setQuestions(plan.questions);
    ids.current = plan.questions.map(() => next.current++);
    setError("");
  }
  function add(q: TestPrompt) {
    if (questions.length === 1 && !questions[0].prompt.trim() && q.prompt) setQuestions([q]);
    else if (questions.length < 12) {
      ids.current.push(next.current++);
      setQuestions([...questions, q]);
    }
  }
  function patch(i: number, changes: Partial<TestPrompt>) {
    setQuestions(questions.map((q, j) => (i === j ? { ...q, ...changes } : q)));
  }
  async function save(e: FormEvent) {
    e.preventDefault();
    if (names.length > 5) return setError("Enter up to five competitors.");
    if (new Set([brand.trim(), ...names].map((n) => n.toLowerCase())).size !== names.length + 1)
      return setError("Use each name only once.");
    try {
      await update("benchmark", { brand, competitors: names, questions }, "PUT");
      close();
    } catch (e) {
      setError(message(e));
    }
  }
  return (
    <Modal title="Buyer question set" close={close} busy={busy} wide>
      <p className="sl-small">
        Save up to 12 questions. Keep names out of discovery questions so the assistant chooses which brands
        to bring up. Saving uses no paid calls.
      </p>
      <form className="sl-stack" onSubmit={save}>
        <fieldset disabled={busy} className="sl-stack">
          {previous?.benchmark && (
            <button type="button" className="sl-link" onClick={() => restore(previous.benchmark!)}>
              Use previous set ({previous.benchmark.questions.length})
            </button>
          )}
          <div className="sl-grid2">
            <label>
              Tracked brand
              <input
                required
                maxLength={100}
                placeholder="Your brand"
                value={brand}
                onChange={(e) => setBrand(e.target.value)}
              />
            </label>
            <label>
              Competitors <small>optional</small>
              <input
                placeholder="Up to five, comma-separated"
                value={peers}
                maxLength={510}
                onChange={(e) => setPeers(e.target.value)}
              />
            </label>
          </div>
          {!!competitors.length && names.length < 5 && (
            <div className="sl-actions">
              <span className="sl-small">From research</span>
              {competitors.map((name) => (
                <button
                  key={name}
                  type="button"
                  className="sl-link"
                  onClick={() => setPeers([...names, name].join(", "))}
                >
                  <Plus size={15} />
                  {name}
                </button>
              ))}
            </div>
          )}
          {questions.map((q, i) => (
            <div className="question-edit" key={ids.current[i]}>
              <div className="sl-between">
                <label htmlFor={"set-question-" + i}>Question {i + 1}</label>
                {questions.length > 1 && (
                  <button
                    className="sl-icon"
                    type="button"
                    aria-label={"Remove question " + (i + 1)}
                    onClick={() => {
                      ids.current.splice(i, 1);
                      setQuestions(questions.filter((_, j) => i !== j));
                    }}
                  >
                    <Trash2 size={16} />
                  </button>
                )}
              </div>
              <textarea
                rows={2}
                id={"set-question-" + i}
                value={q.prompt}
                placeholder="Which commuter bags have a 30-day return policy?"
                minLength={5}
                maxLength={600}
                required
                onChange={(e) => patch(i, { prompt: e.target.value })}
                aria-describedby={warnings[i] ? "question-reason-" + i : undefined}
              />
              {warnings[i] && (
                <p className="sl-small" id={"question-reason-" + i}>
                  Excluded from discovery · {warnings[i]}
                </p>
              )}
              <div className="sl-grid2">
                <label>
                  Question type
                  <select
                    value={q.intent}
                    onChange={(e) => patch(i, { intent: e.target.value as TestPrompt["intent"] })}
                  >
                    {Object.entries(intentLabel).map(([v, label]) => (
                      <option key={v} value={v}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Buyer segment <small>optional</small>
                  <input
                    maxLength={60}
                    placeholder="Cyclists, families…"
                    value={q.segment}
                    onChange={(e) => patch(i, { segment: e.target.value })}
                  />
                </label>
              </div>
            </div>
          ))}
          {questions.length < 12 && (
            <button type="button" className="sl-link" onClick={() => add(emptyQuestion)}>
              <Plus size={15} />
              Add a question
            </button>
          )}
          {!!available.length && questions.length < 12 && (
            <details className="prompt-suggestions">
              <summary>Suggested questions ({available.length})</summary>
              {available.map((q) => (
                <button key={q.prompt} type="button" className="research-pick" onClick={() => add(q)}>
                  <Plus size={16} />
                  <span>
                    <strong>{q.segment}</strong> · {q.prompt}
                  </span>
                </button>
              ))}
            </details>
          )}
          {error && <Notice error>{error}</Notice>}
          <div className="sl-actions end">
            <button className="sl-btn" type="button" onClick={close}>
              Cancel
            </button>
            <button className="sl-btn primary" type="submit">
              <Check size={16} />
              Save question set
            </button>
          </div>
        </fieldset>
      </form>
    </Modal>
  );
}

function importRows(content: string) {
  const text = content.trim();
  if (!text) throw new Error("Choose a file or paste your answers first.");
  let rows: unknown;
  if (text.startsWith("[")) {
    try {
      rows = JSON.parse(text);
    } catch {
      throw new Error("Check the JSON array for missing quotes or commas.");
    }
  } else {
    rows = text.split(/\r?\n/).flatMap((line, i) => {
      if (!line.trim()) return [];
      try {
        return [JSON.parse(line)];
      } catch {
        throw new Error("Line " + (i + 1) + " must be a complete JSON object.");
      }
    });
  }
  if (!Array.isArray(rows) || rows.length < 1 || rows.length > 40)
    throw new Error("Import 1 to 40 answers at a time.");
  return rows;
}

function ImportDialog({ report, close, update, busy }: DialogProps) {
  const [value, write] = useState("");
  const [error, setError] = useState("");
  const [reading, read] = useState(false);
  const plan = report.benchmark ?? {
    brand: report.brand,
    competitors: [],
    questions: report.suggested_questions.length ? report.suggested_questions : [emptyQuestion],
  };
  const template =
    promptsFor(plan)
      .map((q) =>
        JSON.stringify({
          ...q,
          engine: "",
          text: "",
          sources: [],
          queries: [],
          search_setting: "unknown",
          context: "",
        })
      )
      .join("\n") + "\n";
  async function open(file?: File) {
    if (!file) return;
    setError("");
    if (file.size > 2000000) {
      write("");
      setError("Choose a file under 2 MB.");
      return;
    }
    read(true);
    try {
      write(await file.text());
    } catch {
      write("");
      setError("Couldn’t read that file. Paste the text instead.");
    } finally {
      read(false);
    }
  }
  async function save(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      const answers = importRows(value);
      await update("import", { answers });
      close();
    } catch (e) {
      setError(message(e));
    }
  }
  return (
    <Modal title="Import answers" busy={busy || reading} close={close} wide>
      <p className="sl-small">
        Use one JSON object per line, or a JSON array of up to 40 answers. Fill in the assistant name in{" "}
        <code>engine</code> and the full answer in <code>text</code>. Add any cited URLs to{" "}
        <code>sources</code>. Remove private details.
      </p>
      <div className="sl-actions">
        <button
          className="sl-link"
          onClick={() => download("shortlist-questions.jsonl", template, "application/x-ndjson")}
        >
          <Download size={15} />
          Download template
        </button>
        <CopyButton label="Copy template" value={template} />
      </div>
      <form className="sl-stack" onSubmit={save}>
        <fieldset className="sl-stack" disabled={busy || reading}>
          <label>
            Answers file
            <input
              type="file"
              accept=".jsonl,.ndjson,.json,.txt"
              onChange={(e) => {
                void open(e.target.files?.[0]);
                e.target.value = "";
              }}
            />
          </label>
          <label>
            Answer data
            <textarea
              className="code-area"
              spellCheck={false}
              rows={7}
              maxLength={2000000}
              value={value}
              onChange={(e) => write(e.target.value)}
              placeholder={template.slice(0, 250)}
            />
          </label>
          <p className="sl-small">
            All rows must pass validation. Each import adds new observations, including repeated answers.
          </p>
          {error && <Notice error>{error}</Notice>}
          <div className="sl-actions end">
            <button type="button" className="sl-btn" onClick={close}>
              Cancel
            </button>
            <button className="sl-btn primary" type="submit">
              <Upload size={16} />
              Save imported answers
            </button>
          </div>
        </fieldset>
      </form>
    </Modal>
  );
}

function RunDialog({ report, plan, settings, close, update }: DialogProps & { plan: Plan }) {
  const [providers, select] = useState<Provider[]>(settings.providers.slice(0, 1));
  const reasons = questionReasons(report, plan);
  const [chosen, choose] = useState(() => reasons.map((reason) => !reason));
  const [rounds, setRounds] = useState(1);
  const [running, setRunning] = useState(false);
  const [stopping, setStopping] = useState(false);
  const [done, setDone] = useState(0);
  const [error, setError] = useState("");
  const [started, setStarted] = useState(false);
  const stop = useRef(false);
  const active = useRef(true);
  const submitting = useRef(false);
  useEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
      stop.current = true;
    };
  }, []);
  const seeds = promptsFor(plan).filter((_, i) => chosen[i]);
  const total = rounds * providers.length * seeds.length;
  const excluded = rounds * providers.length * reasons.filter((reason, i) => reason && chosen[i]).length;
  async function run() {
    if (!total || total > 24 || submitting.current) return;
    submitting.current = true;
    stop.current = false;
    setStarted(true);
    setRunning(true);
    try {
      let completed = 0;
      for (let i = 0; i < rounds; i++) {
        for (const question of seeds) {
          for (const provider of providers) {
            if (stop.current || !active.current) return;
            await update("search", { ...question, provider });
            if (!active.current) return;
            setDone(++completed);
          }
        }
      }
    } catch (e) {
      if (active.current) setError(message(e));
    } finally {
      submitting.current = false;
      if (active.current) setRunning(false);
    }
  }
  return (
    <Modal title="Run question set" close={close} busy={running} wide>
      {settings.providers.length === 0 ? (
        <Notice>
          Set <code>OPENAI_API_KEY</code>, <code>PERPLEXITY_API_KEY</code>, <code>ANTHROPIC_API_KEY</code> or{" "}
          <code>GOOGLE_API_KEY</code> on the server and restart it. You can paste or import answers without a
          key.
        </Notice>
      ) : (
        <>
          {!started && (
            <>
              <fieldset className="benchmark-picks">
                <legend>API providers</legend>
                <div className="sl-actions">
                  {settings.providers.map((p) => (
                    <label key={p}>
                      <input
                        type="checkbox"
                        checked={providers.includes(p)}
                        onChange={(e) =>
                          select(e.target.checked ? [...providers, p] : providers.filter((x) => x !== p))
                        }
                      />
                      {providerLabel[p]}
                    </label>
                  ))}
                </div>
              </fieldset>
              <fieldset className="benchmark-picks">
                <legend>Questions</legend>
                {plan.questions.map((q, i) => (
                  <label key={i}>
                    <input
                      type="checkbox"
                      checked={chosen[i]}
                      onChange={(e) => choose(chosen.map((v, j) => (i === j ? e.target.checked : v)))}
                    />
                    <span>
                      {q.prompt} {reasons[i] && <small>Excluded from discovery · {reasons[i]}</small>}
                    </span>
                  </label>
                ))}
              </fieldset>
              <label>
                Repetitions per question
                <select value={rounds} onChange={(e) => setRounds(Number(e.target.value))}>
                  {[1, 2, 3].map((v) => (
                    <option value={v} key={v}>
                      {v}
                    </option>
                  ))}
                </select>
              </label>
              <Notice>
                {total > 24 ? (
                  "Select at most 24 requests per run."
                ) : !total ? (
                  "Select a provider and at least one question."
                ) : (
                  <>
                    This will send {total} paid {total === 1 ? "request" : "requests"} to{" "}
                    {providers.map((p) => providerLabel[p]).join(" and ")}.{" "}
                    {excluded > 0 && (
                      <strong>
                        {total === 1
                          ? "This request won’t count toward discovery."
                          : `${excluded} of ${total} requests won’t count toward discovery.`}{" "}
                      </strong>
                    )}
                    Only the selected question text is sent.{" "}
                    {providers.includes("gemini") &&
                      "Gemini measures mentions without search or citation tracking. "}
                    {providers.some((p) => p !== "gemini") &&
                      "Web requests may incur multiple search charges. "}
                    API replies can differ from consumer apps.
                  </>
                )}
              </Notice>
            </>
          )}
          {started && (
            <div className="sl-stack">
              <div role="status">
                <strong>
                  {running
                    ? stopping
                      ? "Stopping after this request…"
                      : "Collecting answers…"
                    : done === total
                      ? "Run complete"
                      : "Run stopped"}
                </strong>
                <p>
                  {done} of {total} answers saved. {done > 0 && "Review the results below."}
                </p>
              </div>
              <progress className="benchmark-progress" value={done} max={total} aria-label="Answers saved" />
              {error && <Notice error>{error} Remaining questions were skipped.</Notice>}
            </div>
          )}
          <div className="sl-actions end">
            {running ? (
              <button
                className="sl-btn"
                disabled={stopping}
                onClick={() => {
                  stop.current = true;
                  setStopping(true);
                }}
              >
                <LoaderCircle size={16} className="spin" />
                Stop after this request
              </button>
            ) : (
              <button className="sl-btn" onClick={close}>
                {started ? "Done" : "Cancel"}
              </button>
            )}
            {!started && (
              <button type="button" className="sl-btn primary" disabled={!total || total > 24} onClick={run}>
                Run {total} paid{" "}
                {providers.includes("gemini")
                  ? total === 1
                    ? "request"
                    : "requests"
                  : total === 1
                    ? "search"
                    : "searches"}
              </button>
            )}
          </div>
        </>
      )}
    </Modal>
  );
}

export function Benchmark(props: Props & { test: (seed: Seed) => void }) {
  const { report, previous, busy, test } = props;
  const [dialog, show] = useState<"plan" | "import" | "run">();
  const plan = report.benchmark;
  const reasons = plan ? questionReasons(report, plan) : [];
  const eligible = reasons.filter((reason) => !reason).length;
  const common = { ...props, close: () => show(undefined) };
  if (report.demo) return null;
  return (
    <section className="sl-card sl-stack benchmark-card">
      <div className="sl-between">
        <div className="sl-inline">
          <ListChecks size={20} />
          <h3>
            {plan
              ? `${plan.questions.length} saved question${plan.questions.length === 1 ? "" : "s"}`
              : "Repeatable buyer tests"}
          </h3>
        </div>
        <button className="sl-link" disabled={busy} onClick={() => show("plan")}>
          {plan ? <Pencil size={15} /> : <Plus size={15} />}
          {plan ? "Edit questions" : "Build question set"}
        </button>
      </div>
      {report.rounds.length > 1 && (
        <p className="sl-small">New tests and imports go to {latestRound(report).name}.</p>
      )}
      {plan ? (
        <div>
          <p className="sl-small">Tracking {[plan.brand, ...plan.competitors].join(" · ")}</p>
          {eligible < reasons.length && (
            <p className="sl-small">
              {eligible > 0
                ? `Eligible for discovery · ${eligible} of ${reasons.length} questions`
                : "These questions are for research only. Add a neutral question to measure discovery."}
            </p>
          )}
          <details className="benchmark-questions" open={plan.questions.length <= 3}>
            <summary>Test individual questions</summary>
            {promptsFor(plan).map((q, i) => (
              <div className="research-pick" key={i}>
                <div>
                  <span className="sl-small">
                    {intentLabel[q.intent]}
                    {q.segment && " · " + q.segment}
                  </span>
                  <p>{q.prompt}</p>
                  {reasons[i] && <p className="sl-small">Excluded from discovery · {reasons[i]}</p>}
                </div>
                <div className="sl-actions">
                  <CopyButton value={q.prompt} />
                  <button className="sl-link" disabled={busy} onClick={() => test(q)}>
                    Test <ArrowRight size={15} />
                  </button>
                </div>
              </div>
            ))}
          </details>
        </div>
      ) : (
        <p className="sl-small">
          {previous?.benchmark
            ? "Start from the last audit’s saved questions or edit the suggestions for this page."
            : "Save a list of buyer questions and competitors. Test one at a time, import replies or run the set with connected providers."}
        </p>
      )}
      <div className="sl-actions">
        {plan && (
          <button type="button" className="sl-btn" disabled={busy} onClick={() => show("run")}>
            <Globe2 size={16} />
            Run question set
          </button>
        )}
        <button type="button" className="sl-btn" disabled={busy} onClick={() => show("import")}>
          <Upload size={16} />
          Import answers
        </button>
        {!!report.answers.length && (
          <button type="button" className="sl-link" onClick={() => exportAnswers(report)}>
            <Download size={15} />
            Answers CSV
          </button>
        )}
      </div>
      {dialog === "plan" && <PlanEditor {...common} />}
      {dialog === "import" && <ImportDialog {...common} />}
      {dialog === "run" && plan && <RunDialog {...common} plan={plan} />}
    </section>
  );
}
