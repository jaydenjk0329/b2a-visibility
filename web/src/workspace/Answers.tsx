import { Fragment, useEffect, useState, type FormEvent } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  BookmarkPlus,
  ChevronDown,
  Globe2,
  LoaderCircle,
  MessageSquareQuote,
  Plus,
  Repeat2,
  Search,
  Trash2,
} from "lucide-react";
import { latestRound, pageGroups, roundName, searchLabel, type SearchSetting } from "./geo";
import { Benchmark, type Seed } from "./Benchmark";
import { discoveryReason, providerLabel, type Provider } from "./intelligence";
import { Grade, Observations, PreviousAnswers, ReviewButton } from "./Observations";
import { CopyButton, Modal, Notice, SourceLinks, StatusPill } from "./UI";
import { dateText, message, type Answer, type Report, type Settings, type Update } from "./model";

interface Props {
  report: Report;
  settings: Settings;
  update: Update;
  busy: boolean;
}
type Intent = Answer["intent"];
const labels = { broad: "Broad", specific: "Specific", other: "Other" };
const sourceGroup = { site: "Official site", community: "Social or community", other: "Other domain" };

function questions(report: Report) {
  const what =
    report.category ||
    { product: "products", service: "services", software: "tools", website: "options" }[report.kind];
  return {
    broad: report.category ? `Which ${what} should I consider?` : "",
    specific: report.brief.prompt || "",
    other: "",
  };
}

export function AddAnswer({
  report,
  settings,
  update,
  busy,
  initial,
  close,
}: Props & { initial: Intent | Answer | Seed; close: () => void }) {
  // Reuse the question and tracked names only. A new observation requires a new reply.
  const seed = typeof initial === "string" ? undefined : initial;
  const last = seed && "mode" in seed ? seed : undefined;
  const available = settings.providers;
  const [provider, choose] = useState<Provider>(
    last?.provider && last.provider !== "import" && available.includes(last.provider)
      ? last.provider
      : (available[0] ?? "openai")
  );
  const [segment, setSegment] = useState(seed?.segment ?? "");
  const [mode, setMode] = useState<"paste" | "web">(
    last?.mode === "web" && (!last.provider || last.provider === provider) && available.length > 0
      ? "web"
      : "paste"
  );
  const [intent, setIntent] = useState<Intent>(typeof initial === "string" ? initial : initial.intent);
  const [prompts, setPrompts] = useState(() => ({
    ...questions(report),
    ...(seed && { [seed.intent]: seed.prompt }),
  }));
  const prompt = prompts[intent];
  const [brand, setBrand] = useState(seed?.brand ?? report.brand);
  const [competitors, setCompetitors] = useState(
    (seed && Array.isArray(seed.competitors) ? seed.competitors : Object.keys(last?.competitors || {})).join(
      ", "
    )
  );
  const [engine, setEngine] = useState(last?.mode === "import" ? last.engine : "");
  const [searchSetting, setSearchSetting] = useState<SearchSetting>(
    last?.mode === "import" ? (last.search_setting ?? "unknown") : "unknown"
  );
  const [context, setContext] = useState(last?.context ?? "");
  const [text, setText] = useState("");
  const [refs, setRefs] = useState("");
  const [queries, setQueries] = useState("");
  const [error, setError] = useState("");
  const web = mode === "web";
  async function submit(e: FormEvent) {
    e.preventDefault();
    const names = [
      ...new Set(
        competitors
          .split(",")
          .map((n) => n.trim())
          .filter(Boolean)
      ),
    ];
    if (names.length > 5) return setError("Enter up to five other names.");
    const sources = refs
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter(Boolean);
    const body = { prompt, brand, intent, segment, competitors: names };
    setError("");
    try {
      if (web) await update("search", { ...body, provider });
      else
        await update("answers", {
          ...body,
          engine,
          text,
          sources,
          search_setting: searchSetting,
          context,
          queries: queries
            .split(/\r?\n/)
            .map((q) => q.trim())
            .filter(Boolean),
        });
      close();
    } catch (e) {
      setError(message(e));
    }
  }
  const reason = discoveryReason(report, brand, competitors.split(","), { prompt, intent });
  return (
    <Modal title="Add an answer" close={close} busy={busy} wide>
      <form className="sl-stack" onSubmit={submit}>
        <fieldset className="sl-stack" disabled={busy}>
          {report.rounds.length > 1 && <p className="sl-small">Saving to {latestRound(report).name}</p>}
          <div className="sl-switch" role="group" aria-label="Answer source">
            <button
              type="button"
              aria-pressed={!web}
              onClick={() => {
                setMode("paste");
                setError("");
              }}
            >
              <MessageSquareQuote size={16} />
              Paste answer
            </button>
            <button
              type="button"
              aria-pressed={web}
              onClick={() => {
                setMode("web");
                setError("");
              }}
            >
              <Globe2 size={16} />
              {available.includes("gemini") ? "API request" : "Web search"}
            </button>
          </div>
          {web && !available.length && (
            <Notice>
              For paid tests, set <code>OPENAI_API_KEY</code>, <code>PERPLEXITY_API_KEY</code>,
              <code>ANTHROPIC_API_KEY</code> or <code>GOOGLE_API_KEY</code> on the server and restart. You can
              paste an answer now.
            </Notice>
          )}
          {web && available.length > 0 && (
            <label>
              Search provider
              <select value={provider} onChange={(e) => choose(e.target.value as Provider)}>
                {available.map((p) => (
                  <option value={p} key={p}>
                    {providerLabel[p]}
                  </option>
                ))}
              </select>
            </label>
          )}
          {last && (
            <p className="sl-small">
              Previous test · {last.engine} · {dateText(last.created_at)}. Keep the question, brand and model
              the same for a direct comparison.
            </p>
          )}
          <div className="sl-grid2">
            <label>
              Question type
              <select value={intent} onChange={(e) => setIntent(e.target.value as Intent)}>
                {Object.entries(labels).map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Brand to check
              <input
                required
                maxLength={100}
                placeholder="Fieldwork"
                value={brand}
                onChange={(e) => setBrand(e.target.value)}
              />
            </label>
          </div>
          <div>
            <div className="sl-between">
              <label htmlFor="answer-prompt">Exact question</label>
              <CopyButton value={prompt} label="Copy question" />
            </div>
            <textarea
              id="answer-prompt"
              aria-describedby={reason ? "answer-discovery-reason" : undefined}
              value={prompt}
              rows={3}
              minLength={5}
              maxLength={600}
              required
              placeholder={
                intent === "broad"
                  ? "Which commuter backpacks should I consider?"
                  : "Find a commuter backpack under $120 that fits a 16-inch laptop."
              }
              onChange={(e) => setPrompts({ ...prompts, [intent]: e.target.value })}
            />
            {reason && (
              <p className="sl-small" id="answer-discovery-reason">
                Excluded from discovery · {reason}. You can still save this reply for research.
              </p>
            )}
          </div>
          {!web && (
            <>
              <label>
                Assistant or model
                <input
                  required
                  maxLength={70}
                  value={engine}
                  onChange={(e) => setEngine(e.target.value)}
                  placeholder="ChatGPT, Perplexity, Gemini…"
                />
              </label>
              <label>
                Answer
                <textarea
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                  required
                  maxLength={18000}
                  rows={5}
                  placeholder="Paste the full answer, including any links. Remove private details."
                />
              </label>
              <div className="sl-grid2">
                <label>
                  Web search in this reply
                  <select
                    value={searchSetting}
                    onChange={(e) => setSearchSetting(e.target.value as SearchSetting)}
                  >
                    <option value="unknown">Unknown</option>
                    <option value="on">On</option>
                    <option value="off">Off</option>
                  </select>
                </label>
                <label>
                  Test context <small>optional</small>
                  <input
                    value={context}
                    onChange={(e) => setContext(e.target.value)}
                    maxLength={90}
                    placeholder="US · English · signed out"
                  />
                </label>
              </div>
              <p className="sl-small">
                Use the same model name, search setting and context on every repeat. Different settings create
                separate groups.
              </p>
              <label>
                Additional source URLs <small>optional</small>
                <textarea
                  value={refs}
                  onChange={(e) => setRefs(e.target.value)}
                  rows={2}
                  maxLength={20000}
                  placeholder="One URL per line"
                />
                <span>
                  Include citations that didn’t copy with the answer. Verify all links came from the
                  assistant.
                </span>
              </label>
              <details>
                <summary>Did the assistant show its searches?</summary>
                <label>
                  Reported search queries <small>optional</small>
                  <textarea
                    rows={3}
                    maxLength={12020}
                    value={queries}
                    onChange={(e) => setQueries(e.target.value)}
                    placeholder="One search query per line"
                  />
                  <span>
                    Use only searches actually shown for this reply. Leave out guesses and private details. Up
                    to 20 queries.
                  </span>
                </label>
              </details>
            </>
          )}
          <label>
            Other names to track <small>optional</small>
            <input
              value={competitors}
              placeholder="Up to five brands, separated by commas"
              maxLength={510}
              onChange={(e) => setCompetitors(e.target.value)}
            />
          </label>
          <label>
            Buyer segment <small>optional</small>
            <input
              value={segment}
              onChange={(e) => setSegment(e.target.value)}
              maxLength={60}
              placeholder="Cyclists, small teams…"
            />
          </label>
          {web && available.length > 0 && (
            <Notice>
              Runs a paid {providerLabel[provider]} API request with the exact question above.{" "}
              {provider === "gemini"
                ? "This measures brand mentions and reviewed recommendations without search. Generated URLs do not count as citations."
                : "The model may make several searches."}{" "}
              Results can differ from the consumer app.
            </Notice>
          )}
          {error && <Notice error>{error}</Notice>}
          <div className="sl-actions end">
            <button className="sl-btn" type="button" onClick={close}>
              Cancel
            </button>
            <button type="submit" className="sl-btn primary" disabled={busy || (web && !available.length)}>
              {busy ? (
                <LoaderCircle size={16} className="spin" />
              ) : web ? (
                <Search size={16} />
              ) : (
                <BookmarkPlus size={16} />
              )}
              {busy
                ? web
                  ? "Requesting…"
                  : "Saving…"
                : web
                  ? provider === "gemini"
                    ? "Run paid request"
                    : "Run paid search"
                  : "Save answer"}
            </button>
          </div>
        </fieldset>
      </form>
    </Modal>
  );
}

export function AnswerEvidence({ answer: a, demo }: { answer: Answer; demo: boolean }) {
  function sourceText(s: Answer["sources"][number]) {
    const destination = s.url.replace(/^https?:\/\//, "");
    return s.title && s.title !== s.domain && s.title !== s.url ? s.title + " · " + destination : destination;
  }
  return (
    <>
      <p className="answer-text">
        {a.parts.map(({ text, ref }, i) => {
          const citation = ref ? a.sources[ref - 1] : null;
          return (
            <Fragment key={i}>
              {text}
              {citation &&
                (demo ? (
                  ` [${ref}]`
                ) : (
                  <a
                    href={citation.url}
                    title={citation.title}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-citation"
                  >
                    [{ref}]
                  </a>
                ))}
            </Fragment>
          );
        })}
      </p>
      {a.exposure && (
        <details className="sl-small">
          <summary>
            Your first inline citation appears in sentence {a.exposure.positions[0]} of {a.exposure.sentences}
          </summary>
          <p>
            Linked sentences · {a.exposure.positions.join(", ")}. Your site receives an estimated{" "}
            {a.exposure.attributed_words} of {a.exposure.total_words} words ({a.exposure.word_share}%), or{" "}
            {a.exposure.weighted_share}% with earlier sentences weighted more heavily.
          </p>
          <p>
            Each sentence shares its words equally among distinct inline URLs. The position weight starts at
            one and decays exponentially. A link may support only part of a sentence. Separate source lists
            have no position.{" "}
            <a
              className="sl-link"
              target="_blank"
              rel="noopener noreferrer"
              href="https://arxiv.org/html/2311.09735v3#S2.SS2.SSS1"
            >
              GEO method
            </a>
          </p>
        </details>
      )}
      {!!a.sources.length && (
        <ol className="answer-sources">
          {a.sources.map((s, i) => (
            <li key={s.url}>
              <span>[{i + 1}]</span>
              {demo ? (
                <span className="answer-url">{sourceText(s)}</span>
              ) : (
                <a href={s.url} title={s.url} rel="noopener noreferrer" target="_blank">
                  <span className="answer-url">{sourceText(s)}</span> <ArrowUpRight size={14} />
                </a>
              )}
              <small>
                {a.page_links?.includes(s.url)
                  ? "Audited page"
                  : s.declared
                    ? "Additional official site"
                    : sourceGroup[s.group]}
              </small>
            </li>
          ))}
        </ol>
      )}
      {!!a.matched_aliases?.length && (
        <p className="sl-small">Also matched · {a.matched_aliases.join(", ")}</p>
      )}
      {!!a.prompted_by?.length && (
        <p className="sl-small">Brand settings matched the question · {a.prompted_by.join(", ")}</p>
      )}
      {!!Object.keys(a.competitors).length && (
        <div className="sl-actions">
          {Object.entries(a.competitors).map(([brand, hit]) => (
            <StatusPill
              key={brand}
              status={hit ? "pass" : "unknown"}
              text={`${brand} · ${hit ? "Mentioned" : "Absent"}`}
            />
          ))}
        </div>
      )}
      {!!a.queries.length && (
        <div>
          <strong>
            {a.mode === "web" ? "Searches reported by the provider" : "Searches supplied with this reply"}
          </strong>
          <ul className="evidence">
            {a.queries.map((q, i) => (
              <li key={i}>{q}</li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}

export function AnswerResult({ answer: a }: { answer: Answer }) {
  return (
    <div className="sl-inline result-pills">
      <StatusPill
        status={a.mentioned ? "pass" : "unknown"}
        text={a.mentioned ? `${a.brand} mentioned` : `${a.brand} absent`}
      />
      <StatusPill
        status={a.cited ? "pass" : "unknown"}
        text={
          a.provider === "gemini" && a.search_setting === "off"
            ? "Citations not measured"
            : a.cited === null
              ? "Link unknown"
              : a.cited
                ? "Site cited" + (a.destination ? " · " + pageGroups[a.destination] : "")
                : "Site not cited"
        }
      />
      {!!a.primed_competitors?.length && <StatusPill status="partial" text="Competitor in question" />}
      {a.prompted && <StatusPill status="partial" text="Brand or site in question" />}
    </div>
  );
}

function inspectRound(report: Report, round: string) {
  if (!round) return report;
  const answers = report.answers.filter((a) => (a.round_id ?? "baseline") === round);
  const groups = report.metrics.groups.filter((g) => g.round_id === round);
  const selected = new Set(answers.map((a) => a.id));
  const excluded = answers.length - groups.reduce((n, g) => n + g.samples, 0);
  const overlap = report.metrics.overlap?.filter(
    (pair) => selected.has(pair.left) && selected.has(pair.right)
  );
  return { ...report, answers, metrics: { groups, excluded, overlap } };
}

export function Answers(props: Props & { previous?: Report }) {
  const { report, settings, update, busy, previous } = props;
  const [add, setAdd] = useState<Intent | Answer | Seed>();
  const [remove, setRemove] = useState<Answer>();
  const [failure, setFailure] = useState("");
  const prompts = questions(report);
  const [filter, inspect] = useState("");
  const rounds = new Set(report.answers.map((a) => a.round_id ?? "baseline"));
  const byRound = rounds.size > 1 && (report.answers.length > 40 || report.monitor_runs?.length);
  const newest = report.answers[0]?.round_id ?? "baseline";
  useEffect(() => inspect(""), [newest]);
  const selected = byRound ? (rounds.has(filter) ? filter : newest) : "";
  const subset = inspectRound(report, selected);
  const all = subset.answers;
  async function discard() {
    try {
      await update(`answers/${remove!.id}`, undefined, "DELETE");
      setRemove(undefined);
    } catch (e) {
      setFailure(message(e));
    }
  }
  return (
    <div className="sl-stack">
      <div>
        <div className="sl-between">
          <h2>Answer tests</h2>
          {!report.demo && (
            <button className="sl-btn primary" onClick={() => setAdd("specific")}>
              <Plus size={17} />
              Add answer
            </button>
          )}
        </div>
        <p className="sl-sub">
          Try a category question, then a specific buyer request. Keep the model and market the same. A
          mention alone can’t tell you whether an assistant recommends the brand.
        </p>
      </div>
      {!report.url && (
        <Notice>
          Search can only find published content. Answers here measure existing visibility for the brand. The
          draft stays in this workspace.
        </Notice>
      )}
      <Benchmark {...props} test={setAdd} />
      {!report.demo && previous?.answers.length && report.url && report.url === previous.url ? (
        <PreviousAnswers previous={previous} answers={report.answers} repeat={setAdd} />
      ) : null}
      {!report.benchmark && (
        <div className="sl-grid2">
          {(["broad", "specific"] as const).map((intent) => (
            <div className="sl-card sl-stack prompt-card" key={intent}>
              <div className="sl-between">
                <span className="kicker">{labels[intent]}</span>
                {!!prompts[intent] && <CopyButton value={prompts[intent]} />}
              </div>
              <p>
                {prompts[intent] ||
                  (intent === "broad"
                    ? "Ask for options in your category without mentioning your brand."
                    : "Include a use case, a budget and one important requirement.")}
              </p>
              {!report.demo && (
                <button className="sl-link" onClick={() => setAdd(intent)}>
                  Test this question <ArrowRight size={15} />
                </button>
              )}
            </div>
          ))}
        </div>
      )}
      {!!byRound && (
        <div className="sl-card sl-stack">
          <label>
            Answer history
            <select value={selected} onChange={(e) => inspect(e.target.value)}>
              {[...report.rounds]
                .reverse()
                .filter((r) => rounds.has(r.id))
                .map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name}
                    {r.scheduled ? " · Daily" : " · Manual"}
                  </option>
                ))}
            </select>
          </label>
          <p className="sl-small">
            Showing {all.length} of {report.answers.length} replies. The answers CSV and printed report
            include all rounds.
          </p>
        </div>
      )}
      <Observations report={subset} />
      {!!all.length && (
        <section className="sl-stack">
          <div className="sl-between">
            <h3>
              {report.demo ? "Illustrative answers" : "Recorded answers"} ({all.length})
            </h3>
          </div>
          {all.map((a, i) => (
            <details className="sl-card answer-card" id={"observation-" + a.id} key={a.id} open={i === 0}>
              <summary>
                <div className="sl-between">
                  <span className="sl-small">
                    {labels[a.intent]}
                    {a.segment && " · " + a.segment} · {a.engine}
                    {report.rounds.length > 1 && " · " + roundName(report, a.round_id)}
                    {a.mode === "import" && " · " + searchLabel(a.search_setting)}
                    {a.context && " · " + a.context}
                    {!report.demo &&
                      ` · ${a.mode === "web" ? (a.search_setting === "off" ? "API · Search off" : "API web search") : "Pasted"} · ${dateText(a.created_at)}`}
                  </span>
                  <ChevronDown size={18} className="chev" />
                </div>
                <h3>{a.prompt}</h3>
                <AnswerResult answer={a} />
              </summary>
              <div className="sl-stack">
                <AnswerEvidence answer={a} demo={report.demo} />
                <Grade answer={a} />
                {!report.demo && (
                  <div className="sl-between">
                    <ReviewButton answer={a} update={update} busy={busy} />
                    <button type="button" className="sl-link" onClick={() => setAdd(a)}>
                      <Repeat2 size={15} />
                      Test again
                    </button>
                    <CopyButton value={a.prompt} label="Copy question" />
                    <button
                      className="sl-link muted"
                      onClick={() => {
                        setFailure("");
                        setRemove(a);
                      }}
                    >
                      <Trash2 size={15} />
                      Remove answer
                    </button>
                  </div>
                )}
              </div>
            </details>
          ))}
        </section>
      )}
      {!all.length && (
        <div className="sl-card sl-empty">
          <MessageSquareQuote size={26} />
          <h3>No answers recorded</h3>
          <p>
            {report.demo
              ? "The revised example only illustrates page changes."
              : "Paste an answer from any assistant. Include the links it cited to check whether your site appeared."}
          </p>
          {report.demo && (
            <a href="#audit=example&tab=answers" className="sl-link">
              See sample answers <ArrowRight size={15} />
            </a>
          )}
        </div>
      )}
      <p className="sl-small">
        We match names in the text and compare cited domains to the audited site. With no site or no imported
        links, citation status is unknown. Check linked sources for independence and relevance.
      </p>
      <SourceLinks ids={["bias", "earned"]} settings={settings} />
      {add && <AddAnswer {...props} initial={add} close={() => setAdd(undefined)} />}
      {remove && (
        <Modal title="Remove this answer?" busy={busy} close={() => setRemove(undefined)}>
          <p>The saved response from {remove.engine} and its sources will be deleted.</p>
          {remove.monitor_run && (
            <Notice>
              This will exclude the entire daily run from trend comparisons. Other saved replies will still be
              available in run history.
            </Notice>
          )}
          {(remove.experiment || remove.organic || !!remove.trials?.length) && (
            <p>
              This also removes its proposed change, saved comparisons and any paired replies. Export the
              results first if you need a copy.
            </p>
          )}
          {failure && <Notice error>{failure}</Notice>}
          <div className="sl-actions end">
            <button className="sl-btn" disabled={busy} onClick={() => setRemove(undefined)}>
              Cancel
            </button>
            <button className="sl-btn danger" disabled={busy} onClick={discard}>
              Remove answer
            </button>
          </div>
        </Modal>
      )}
    </div>
  );
}
