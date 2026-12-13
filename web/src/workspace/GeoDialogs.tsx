import { useState, type FormEvent } from "react";
import { ArrowRight, ArrowUpRight, FilePenLine, Search, Trash2 } from "lucide-react";
import { AuditForm } from "../Start";
import { AnswerEvidence, AnswerResult } from "./Answers";
import { GeoTrials } from "./GeoTrials";
import { Grade, ReviewButton } from "./Observations";
import { Setup } from "./Research";
import { CopyButton, Loading, Modal, Notice, StatusPill } from "./UI";
import {
  latestRound,
  methods,
  roles,
  roundName,
  searchLabel,
  type Experiment,
  type GeoProps,
  type Opportunity,
  type SourceNote,
} from "./geo";
import { lines } from "./intelligence";
import { auditPath, dateText, message, reportLink, useResource, type Answer } from "./model";

type Detail = GeoProps & { answer: Answer; close: () => void };
type Link = Answer["sources"][number];

export function RoundForm({ report, update, busy, close }: GeoProps & { close: () => void }) {
  const [name, setName] = useState("");
  const [note, setNote] = useState("");
  const [error, fail] = useState("");
  async function start(e: FormEvent) {
    e.preventDefault();
    try {
      await update("rounds", { previous: latestRound(report).id, name, note });
      close();
    } catch (e) {
      fail(message(e));
    }
  }
  return (
    <Modal title="Start a new round" close={close} busy={busy}>
      <form className="sl-stack" onSubmit={start}>
        <p>
          Keep the existing answers in <strong>{latestRound(report).name}</strong>. New replies will go into a
          separate round. The question set stays available.
        </p>
        <label>
          Round name
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
            maxLength={70}
            placeholder="After the returns update"
          />
        </label>
        <label>
          What changed? <small>optional</small>
          <textarea
            rows={4}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            maxLength={600}
            placeholder="Record when and where you published, or note that the page stayed the same."
          />
        </label>
        <p className="sl-small">
          This starts an empty collection. No paid searches, page refreshes or publishing.
        </p>
        {error && <Notice error>{error}</Notice>}
        <div className="sl-actions end">
          <button className="sl-btn" type="button" disabled={busy} onClick={close}>
            Cancel
          </button>
          <button className="sl-btn primary" disabled={busy}>
            Start round <ArrowRight size={16} />
          </button>
        </div>
      </form>
    </Modal>
  );
}

function Source({ link, demo }: { link: Link; demo: boolean }) {
  return demo ? (
    <span>{link.url}</span>
  ) : (
    <a className="sl-link" href={link.url} target="_blank" rel="noopener noreferrer">
      {link.url}
      <ArrowUpRight size={13} />
    </a>
  );
}

export function SourceForm({
  link,
  report,
  update,
  busy,
  close,
  read,
}: GeoProps & { link: Link; close: () => void; read: (role: "competitor" | "source") => void }) {
  const saved = report.source_notes?.[link.url];
  const [role, choose] = useState<SourceNote["role"]>(
    saved?.role ?? (link.group === "community" ? "community" : "unknown")
  );
  const [note, setNote] = useState(saved?.note ?? "");
  const [error, fail] = useState("");
  const page = report.research?.pages.find((x) => x.url === link.url);
  async function save(e: FormEvent) {
    e.preventDefault();
    try {
      await update("sources", { url: link.url, role, note }, "PUT");
      close();
    } catch (e) {
      fail(message(e));
    }
  }
  return (
    <Modal title="Review this source" busy={busy} close={close} wide>
      <Source demo={report.demo} link={link} />
      <p>
        Check who owns this page and how it is funded. Your label applies to this URL across all rounds in
        this project.
      </p>
      {page && (
        <div className="sl-tip">
          <strong>{page.title || link.domain}</strong>
          <p>{page.error || page.coverage?.label || page.note || "Saved research available"}</p>
          {page.coverage?.quote && <p>“{page.coverage.quote}”</p>}
          {page.coverage?.incentive && <p>Check the disclosure for a commercial relationship.</p>}
          <a href={reportLink(report.id, "research")} className="sl-link">
            See page evidence <ArrowRight size={15} />
          </a>
        </div>
      )}
      {!report.demo && (
        <div className="sl-actions">
          <button className="sl-btn" onClick={() => read("source")} disabled={busy}>
            <Search size={15} />
            Inspect as source
          </button>
          <button className="sl-btn" onClick={() => read("competitor")} disabled={busy}>
            Inspect as competitor
          </button>
        </div>
      )}
      <form onSubmit={save}>
        <fieldset className="sl-stack" disabled={busy || report.demo}>
          <label>
            Source type
            <select value={role} onChange={(e) => choose(e.target.value as SourceNote["role"])}>
              {Object.entries(roles).map(([key, name]) => (
                <option key={key} value={key}>
                  {name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Evidence for label <small>optional</small>
            <textarea
              value={note}
              maxLength={500}
              rows={3}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Ownership, disclosure, byline or reason for uncertainty."
            />
          </label>
          {error && <Notice error>{error}</Notice>}
          {!report.demo && (
            <div className="sl-actions end">
              <button className="sl-btn primary">Save source label</button>
            </div>
          )}
        </fieldset>
      </form>
    </Modal>
  );
}

function OrganicForm({ answer, report, update, busy, close }: Detail) {
  const old = answer.organic;
  const [date, when] = useState(old?.recorded ?? "");
  const [market, place] = useState(old?.market ?? answer.context ?? "");
  const [urls, edit] = useState(old?.urls.join("\n") ?? "");
  const [error, fail] = useState("");
  async function send(remove = false) {
    const ordered = urls
      .split(/\r?\n/)
      .map((s) => s.trim())
      .filter(Boolean);
    if (!remove && lines(urls).length !== ordered.length)
      return fail("List each result only once, in its original order.");
    try {
      await update(
        "answers/" + answer.id + "/organic",
        remove ? undefined : { recorded: date, market, urls: ordered },
        remove ? "DELETE" : "PUT"
      );
      close();
    } catch (e) {
      fail(message(e));
    }
  }
  return (
    <Modal title="Compare Google results" busy={busy} close={close} wide>
      <div>
        <p>{answer.prompt}</p>
        <CopyButton value={answer.prompt} label="Copy exact question" />
      </div>
      <p className="sl-small">
        Record the first organic results you saw for this question in Google Search. Skip ads and AI answers.
        Shortlist compares the links locally.
      </p>
      <form
        className="sl-stack"
        onSubmit={(e) => {
          e.preventDefault();
          void send();
        }}
      >
        <fieldset disabled={busy || report.demo} className="sl-stack">
          <div className="sl-grid2">
            <label>
              Search date
              <input type="date" required value={date} onChange={(e) => when(e.target.value)} />
            </label>
            <label>
              Market and language
              <input
                value={market}
                required
                maxLength={90}
                placeholder="US · English"
                onChange={(e) => place(e.target.value)}
              />
            </label>
          </div>
          <label>
            Organic URLs in rank order
            <textarea
              rows={6}
              value={urls}
              onChange={(e) => edit(e.target.value)}
              maxLength={26000}
              placeholder="https://example.com/guide"
              required
            />
            <span>One URL per line, up to ten. Remove any personal tracking details.</span>
          </label>
          {error && <Notice error>{error}</Notice>}
          <div className="sl-between">
            {old && (
              <button type="button" className="sl-link muted" onClick={() => send(true)}>
                <Trash2 size={14} />
                Remove baseline
              </button>
            )}
            <button className="sl-btn primary">Save comparison</button>
          </div>
        </fieldset>
      </form>
    </Modal>
  );
}

function OrganicResult({ answer, edit, demo }: { answer: Answer; edit: () => void; demo: boolean }) {
  const data = answer.organic;
  if (!data)
    return !demo && answer.sources.length ? (
      <button className="sl-link" onClick={edit}>
        <Search size={15} />
        Compare Google results
      </button>
    ) : null;
  return (
    <section className="geo-organic">
      <h3>Google organic comparison</h3>
      <p className="sl-small">
        {data.market} · {data.recorded} · Manually recorded top {data.urls.length}
      </p>
      <p>
        {data.url_ranks.length}/{data.urls.length} organic URLs were cited. Shared across both lists ·{" "}
        {data.url_ranks.length}/{data.urls_union} unique URLs and {data.domains_shared}/{data.domains_union}{" "}
        domains.
      </p>
      <details>
        <summary>See rank and source differences</summary>
        <ol>
          {data.urls.map((u, i) => (
            <li key={u}>
              {u}{" "}
              <strong>
                {data.url_ranks.includes(i + 1)
                  ? "· Exact URL"
                  : data.domain_ranks.includes(i + 1)
                    ? "· Domain only"
                    : "· No match"}
              </strong>
            </li>
          ))}
        </ol>
        {!!data.cited_only.length && (
          <>
            <strong>Cited URLs outside this list</strong>
            <ul>
              {data.cited_only.map((u) => (
                <li key={u}>{u}</li>
              ))}
            </ul>
          </>
        )}
        <p className="sl-small">
          Different URL parameters can prevent an exact match. A shared result does not show how the assistant
          found it.
        </p>
      </details>
      {!demo && (
        <button className="sl-link" onClick={edit}>
          Edit comparison
        </button>
      )}
    </section>
  );
}

const owner = { page: "Audited copy", site: "Your site", source: "Outside source", competitor: "Competitor" };
const status: Record<string, string> = {
  found: "Matched",
  conflict: "Conflict",
  review: "Check conditions",
  missing: "Not found",
};
function ExperimentForm({ answer, report, update, busy, close, detail }: Detail & { detail: Opportunity }) {
  const current = answer.experiment;
  const [method, choose] = useState<Experiment["method"]>(current?.method ?? detail.method);
  const [proposal, edit] = useState(current?.proposal ?? "");
  const [note, setNote] = useState(current?.note ?? "");
  const [proof, check] = useState(
    current?.evidence.filter((p) => detail.evidence.some((e) => e.id === p.id)).map((p) => p.id) ?? []
  );
  const [error, fail] = useState("");
  const [remove, arm] = useState(false);
  async function save(clear = false) {
    try {
      await update(
        "answers/" + answer.id + "/experiment",
        clear ? undefined : { method, note, proposal, proof },
        clear ? "DELETE" : "PUT"
      );
      close();
    } catch (e) {
      fail(message(e));
    }
  }
  return (
    <Modal title="Plan a page change" busy={busy} close={close} wide>
      <div>
        <h3>{answer.prompt}</h3>
        <p>{detail.guidance}</p>
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
      >
        <fieldset className="sl-stack" disabled={busy}>
          <label>
            Change to test
            <select value={method} onChange={(e) => choose(e.target.value as Experiment["method"])}>
              {Object.entries(methods).map(([id, m]) => (
                <option key={id} value={id}>
                  {m}
                </option>
              ))}
            </select>
          </label>
          <div>
            <h3>Choose supporting passages</h3>
            <p className="sl-small">
              Select the excerpts you actually used. A third-party claim or a competitor’s spec needs separate
              verification.
            </p>
            {current?.evidence.some((p) => !detail.evidence.some((x) => x.id === p.id)) && (
              <Notice>A previous source changed. Recheck the new excerpts before saving.</Notice>
            )}
            {detail.evidence.map((e) => (
              <label key={e.id} className="geo-excerpt">
                <input
                  type="checkbox"
                  checked={proof.includes(e.id)}
                  onChange={(ev) =>
                    check(ev.target.checked ? [...proof, e.id] : proof.filter((id) => id !== e.id))
                  }
                />
                <span>
                  {e.quote}
                  <small>
                    {owner[e.role]} · {e.url || "Unpublished draft"}
                  </small>
                </span>
              </label>
            ))}
            {!detail.evidence.length && (
              <p>
                No relevant page passages were saved. Collect a source in Research or leave this as unverified
                draft copy.
              </p>
            )}
          </div>
          <label>
            Proposed copy
            <textarea
              value={proposal}
              onChange={(e) => edit(e.target.value)}
              required
              minLength={10}
              maxLength={3000}
              rows={5}
              placeholder="Write a direct answer with the exact conditions and a source."
            />
          </label>
          <label>
            What should improve? <small>optional</small>
            <textarea
              value={note}
              onChange={(e) => setNote(e.target.value)}
              maxLength={500}
              rows={2}
              placeholder="The reply should cite the original fit guide when it gives a sleeve size."
            />
          </label>
          <p className="sl-small">
            Saving checks selected excerpts for some missing numbers, qualifiers and quotations. Verify the
            facts before publishing. This stays in Shortlist.
          </p>
          {error && <Notice error>{error}</Notice>}
          <div className="sl-between">
            {current && (
              <button
                className="sl-link muted"
                type="button"
                onClick={() => (remove ? save(true) : arm(true))}
              >
                <Trash2 size={14} />
                {remove ? "Confirm removal" : "Remove change"}
              </button>
            )}
            <button className="sl-btn primary">Save change</button>
          </div>
        </fieldset>
      </form>
    </Modal>
  );
}

export function SourceReview({ link, close, ...props }: GeoProps & { link: Link; close: () => void }) {
  const [read, inspect] = useState<"source" | "competitor">();
  if (read)
    return (
      <Modal title="Choose pages to inspect" busy={props.busy} close={close} wide>
        <Setup {...props} seed={{ url: link.url, role: read }} close={close} />
      </Modal>
    );
  return <SourceForm link={link} close={close} {...props} read={inspect} />;
}

export function AnswerDialog({
  answers,
  repeat,
  close,
  ...props
}: GeoProps & { answers: Answer[]; repeat: (a: Answer) => void; close: () => void }) {
  const { report, busy, update } = props;
  const [id, pick] = useState(answers[0].id);
  const a = answers.find((x) => x.id === id) ?? answers[0];
  const [dialog, show] = useState<"edit" | "draft" | "organic" | "trial" | Link>();
  const [saving, working] = useState(false);
  const request = useResource<Opportunity>(
    auditPath(report.id) +
      "/answers/" +
      a.id +
      "/opportunity?version=" +
      encodeURIComponent(a.experiment?.saved_at ?? "")
  );
  const info = request.data;
  const change = a.experiment;
  const dismiss = () => show(undefined);
  const common = { ...props, answer: a, close: dismiss };
  const outside = a.sources.filter((s) => s.group !== "site");
  return (
    <Modal title="Answer evidence" close={close} busy={busy || saving} wide>
      {answers.length > 1 && (
        <label>
          Recorded reply
          <select value={a.id} onChange={(e) => pick(e.target.value)}>
            {answers.map((r, i) => (
              <option value={r.id} key={r.id}>
                {answers.length - i} · {r.engine} · {r.mentioned ? "Mentioned" : "Absent"} ·{" "}
                {dateText(r.created_at)}
              </option>
            ))}
          </select>
        </label>
      )}
      <div className="geo-dialog-meta">
        <span className="sl-small">
          {roundName(report, a.round_id)} · {a.engine} · {a.mode === "web" ? "API" : "Pasted"} ·{" "}
          {searchLabel(a.search_setting)} {a.context && " · " + a.context} · {dateText(a.created_at)}
        </span>
        <h3>{a.prompt}</h3>
        <AnswerResult answer={a} />
      </div>
      <AnswerEvidence answer={a} demo={report.demo} />
      <Grade answer={a} />
      <div className="sl-actions">
        {!report.demo && (
          <>
            <ReviewButton key={a.id} answer={a} update={update} busy={busy} />
            <button className="sl-link" disabled={busy} onClick={() => repeat(a)}>
              Repeat question <ArrowRight size={15} />
            </button>
          </>
        )}
        <CopyButton value={a.prompt} label="Copy question" />
      </div>
      <section className="geo-guidance sl-stack">
        <h3>What to test next</h3>
        {request.error ? (
          <Notice error>
            {request.error}{" "}
            <button className="sl-link" onClick={request.retry}>
              Try again
            </button>
          </Notice>
        ) : !info ? (
          <Loading>Checking saved evidence…</Loading>
        ) : (
          <>
            <p>{info.guidance}</p>
            {!!info.needs.length && (
              <details>
                <summary>Check the buyer’s requirements ({info.needs.length})</summary>
                <p className="sl-small">
                  {info.scope === "page"
                    ? "From the original buyer fit audit."
                    : "Checked against saved excerpts and listing data only. The full page may contain more."}{" "}
                  A wording match needs human review.
                </p>
                {info.needs.map((n, i) => (
                  <div className="geo-need" key={i}>
                    <div className="sl-between">
                      <strong>{n.label}</strong>
                      <StatusPill
                        status={n.state === "found" ? "pass" : n.state === "conflict" ? "gap" : "partial"}
                        text={status[n.state]}
                      />
                    </div>
                    <p>{n.evidence}</p>
                  </div>
                ))}
              </details>
            )}
            {change && (
              <div className="geo-change">
                <span className="kicker">Proposed · {methods[change.method]}</span>
                <p>{change.proposal}</p>
                {change.note && <p className="sl-small">{change.note}</p>}
                {!!change.evidence.length && (
                  <details>
                    <summary>Selected evidence ({change.evidence.length})</summary>
                    {change.evidence.map((e) => (
                      <p key={e.id}>
                        “{e.quote}”<br />
                        <span className="sl-small">
                          {owner[e.role]} · {e.url || "Draft"}
                        </span>
                      </p>
                    ))}
                  </details>
                )}
                {change.warnings.map((w) => (
                  <p className="geo-warn" key={w}>
                    {w}
                  </p>
                ))}
                <p className="sl-small">Verify every claim before publishing.</p>
              </div>
            )}
            {(change || !!a.trials?.length) && (
              <div className="geo-trial-entry">
                <div>
                  <h4>How does the edit change an answer?</h4>
                  <p className="sl-small">
                    {a.trials?.length
                      ? a.trials.length + " saved " + (a.trials.length === 1 ? "test" : "tests") + " · "
                      : ""}
                    Compare both versions with the same outside sources. Results stay separate from live
                    visibility.
                  </p>
                </div>
                <button className="sl-btn" disabled={busy} onClick={() => show("trial")}>
                  {a.trials?.length ? "View source test" : "Test with fixed sources"}
                  <ArrowRight size={14} />
                </button>
              </div>
            )}
            {!report.demo ? (
              <div className="sl-actions">
                <button className="sl-btn primary" onClick={() => show("edit")} disabled={busy}>
                  <FilePenLine size={16} />
                  {change ? "Edit proposed change" : "Plan a page change"}
                </button>
                {change && (
                  <button className="sl-btn" onClick={() => show("draft")} disabled={busy}>
                    Test as draft
                  </button>
                )}
              </div>
            ) : (
              <p className="sl-small">
                This walkthrough is read-only. In your own report you can select passages, write a proposed
                change and test a draft.
              </p>
            )}
          </>
        )}
      </section>
      {outside.length > 0 && (
        <section>
          <h3>Check the sources behind this answer</h3>
          {outside.map((link) => (
            <button className="geo-source-pick" key={link.url} onClick={() => show(link)}>
              <span>
                {link.url}
                <small>
                  {
                    roles[
                      report.source_notes?.[link.url]?.role ??
                        (link.group === "community" ? "community" : "unknown")
                    ]
                  }
                </small>
              </span>
              <ArrowRight size={15} />
            </button>
          ))}
        </section>
      )}
      <OrganicResult answer={a} demo={report.demo} edit={() => show("organic")} />
      <a className="sl-link" href={reportLink(report.id, "research")}>
        See page and competitor research <ArrowRight size={15} />
      </a>
      {dialog === "trial" && <GeoTrials {...common} options={info?.trial_options} />}
      {dialog === "organic" && <OrganicForm {...common} />}
      {dialog === "edit" && info && <ExperimentForm {...common} detail={info} />}
      {dialog === "draft" && change && (
        <Modal title="Test as draft" close={dismiss} busy={saving} wide>
          <p className="sl-small">
            Start with the proposed passage. Add any surrounding page copy needed for a fair comparison. The
            original answer stays on this report.
          </p>
          <AuditForm
            previous={report}
            mode="revision"
            onBusy={working}
            proposal={{ description: change.proposal, prompt: a.prompt }}
          />
        </Modal>
      )}
      {typeof dialog === "object" && <SourceReview {...props} link={dialog} close={dismiss} />}
    </Modal>
  );
}
