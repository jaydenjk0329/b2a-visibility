import { useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import {
  ArrowLeft,
  ArrowRight,
  ArrowUpRight,
  ChartNoAxesCombined,
  ChevronDown,
  CircleHelp,
  Download,
  FilePenLine,
  FileText,
  Globe2,
  History,
  Printer,
  RotateCcw,
  UsersRound,
} from "lucide-react";
import { GeoMonitor } from "./GeoMonitor";
import type { MonitorStatus } from "./monitor";
import { Geo } from "./GeoReport";
import { Research } from "./Research";
import { AuditForm } from "../Start";
import { Answers, AnswerResult, AnswerEvidence } from "./Answers";
import { BuyerFit, Evidence, Findings, Plan } from "./Findings";
import { Grade, PrintedObservations } from "./Observations";
import { Feed } from "./Feed";
import { Loading, Modal, Notice, Score, SourceLinks, StatusPill, Unavailable } from "./UI";
import {
  api,
  auditPath,
  comparison,
  dateText,
  download,
  kinds,
  message,
  priorities,
  reportLink,
  statuses,
  useResource,
  type Report,
  type Settings,
  type Status,
  type Update,
} from "./model";

function Changes({ report, prior }: { report: Report; prior: ReturnType<typeof useResource<Report>> }) {
  if (!report.brief.previous_id) return null;
  if (prior.error)
    return (
      <p className="sl-small">
        Previous report unavailable.{" "}
        <button className="sl-link" onClick={prior.retry}>
          Retry
        </button>
      </p>
    );
  if (!prior.data) return <Loading>Comparing checks…</Loading>;
  const { changes, gained, lost, delta, copyOnly } = comparison(report, prior.data);
  return (
    <details className="sl-card diff-card" open={report.demo || copyOnly}>
      <summary>
        <History size={17} />
        <strong>
          {changes.length
            ? `${changes.length} ${changes.length === 1 ? "check changed" : "checks changed"}`
            : gained.length || lost.length
              ? "Buyer evidence changed"
              : "No status changes"}
        </strong>
        <span className="sl-small">
          since {report.demo ? "the original example" : dateText(prior.data.created_at)}
        </span>
        {delta !== null && (
          <span className={delta < 0 ? "down" : "up"}>
            {delta > 0 ? "+" : ""}
            {delta} pts
          </span>
        )}
        <ChevronDown className="chev" size={17} />
      </summary>
      <div className="sl-stack">
        {copyOnly ? (
          <p>
            Comparing draft copy with a live page. Only buyer relevance and claim evidence are shown here.
            Technical checks and overall scores need comparable inputs.
          </p>
        ) : (
          delta === null && (
            <p>Scoring inputs or available evidence differ. Compare individual checks instead of totals.</p>
          )
        )}
        {!!gained.length && (
          <p>
            <strong>New evidence</strong> · {gained.join(", ")}
          </p>
        )}
        {!!lost.length && (
          <p>
            <strong>No longer detected</strong> · {lost.join(", ")}
          </p>
        )}
        {changes.map(({ check, before }) => (
          <div key={check.id} className="sl-between">
            <span>{check.title}</span>
            <span className="sl-inline">
              <StatusPill status={before!} />
              <ArrowRight size={14} />
              <StatusPill status={check.status} />
            </span>
          </div>
        ))}
        <a className="sl-link" href={reportLink(prior.data.id)}>
          Open previous report <ArrowRight size={15} />
        </a>
      </div>
    </details>
  );
}

function Sidebar({ report }: { report: Report }) {
  const { summary: s, facts: f } = report;
  const held = report.checks.some((c) => c.hold);
  const sims = useResource<{ id: string; status: string; audit_id?: string }[]>(
    report.demo ? undefined : "/api/sims"
  );
  const linked = sims.data?.filter((s) => s.audit_id === report.id) || [];
  return (
    <aside className="sl-stack audit-side">
      <section className="sl-card score-card">
        <div className="score-main">
          <Score score={s.score} size={112} />
          <div>
            <h2 className="compact-title">
              {held
                ? "Score paused"
                : s.score === null
                  ? "Unscored"
                  : report.url
                    ? "Page readiness"
                    : "Draft readiness"}
            </h2>
            <p className="sl-small">
              {s.assessed} of {report.checks.length} checks assessed
            </p>
          </div>
        </div>
        <div className="score-list">
          {(Object.keys(statuses) as Status[]).map((key) => (
            <div key={key}>
              <StatusPill status={key} />
              <strong>{s[key]}</strong>
            </div>
          ))}
        </div>
        <div className="score-note">
          <p>
            {held
              ? "Review the flagged restrictions or conflicts, then rerun the audit."
              : s.score === null
                ? "At least four checks need evidence for a score."
                : "This measures evidence coverage. It can’t predict a recommendation."}
          </p>
          <a className="sl-link" href="#method">
            <CircleHelp size={14} />
            How scoring works
          </a>
        </div>
      </section>
      <section className="sl-card sl-stack audit-details">
        <h2 className="compact-title">{report.url ? "Page snapshot" : "Draft details"}</h2>
        <dl>
          {(
            [
              ["Type", kinds[report.kind]],
              ["Brand", report.brand],
              ["Category", report.category],
              ["Price", report.brief.price],
              ["HTTP", f.http],
              ["Language", f.lang],
              ["HTML text", f.initial !== null ? `${f.initial.toLocaleString()} chars` : ""],
              ["Browser text", f.rendered !== null ? `${f.rendered.toLocaleString()} chars` : ""],
            ] as const
          ).map(
            ([key, value]) =>
              !!value && (
                <div key={key}>
                  <dt>{key}</dt>
                  <dd>{value}</dd>
                </div>
              )
          )}
        </dl>
        {!!f.entities.length && (
          <details>
            <summary>Structured data</summary>
            <p>{f.entities.join(", ")}</p>
          </details>
        )}
        {report.brief.description && (
          <details>
            <summary>Original copy</summary>
            <p className="draft-copy">{report.brief.description}</p>
          </details>
        )}
        {report.url && !report.demo && (
          <a className="sl-link" href={"#robots&url=" + encodeURIComponent(report.url)}>
            Check robots.txt <ArrowRight size={15} />
          </a>
        )}
        {report.url && f.render_note && <p className="sl-small">{f.render_note}</p>}
      </section>
      <section className="sl-card sl-stack shopper-card">
        <UsersRound size={22} />
        <h2 className="compact-title">Shopper tests</h2>
        <p>Watch simulated buyers navigate the offer and explain their decision.</p>
        {linked.map((s, i) => (
          <a href={`#sim=${s.id}`} key={s.id} className="sl-link">
            Test {linked.length - i} · {s.status.replace(/_/g, " ")} <ArrowRight size={15} />
          </a>
        ))}
        <a className="sl-link" href={report.demo ? "#shoppers" : `#shoppers=${report.id}`}>
          {report.demo ? "Explore shopper tests" : "Set up a test"}
          <ArrowRight size={15} />
        </a>
      </section>
    </aside>
  );
}

function PrintView({ report, settings }: { report: Report; settings: Settings }) {
  // A month of daily replies can produce tens of thousands of print-only nodes.
  const [printing, show] = useState(() => window.matchMedia("print").matches);
  useEffect(() => {
    const print = window.matchMedia("print");
    const before = () => flushSync(() => show(true));
    const after = () => show(false);
    const changed = () => show(print.matches);
    window.addEventListener("beforeprint", before);
    window.addEventListener("afterprint", after);
    print.addEventListener("change", changed);
    return () => {
      window.removeEventListener("beforeprint", before);
      window.removeEventListener("afterprint", after);
      print.removeEventListener("change", changed);
    };
  }, []);
  return printing ? <Printable report={report} settings={settings} /> : null;
}

function Printable({ report: r, settings }: { report: Report; settings: Settings }) {
  return (
    <article className="print-only">
      <h2>Readiness · {r.summary.score === null ? "Unscored" : r.summary.score + "/100"}</h2>
      <p>
        {r.summary.assessed} of {r.checks.length} checks assessed. Measures page evidence only. A
        recommendation is never guaranteed.
      </p>
      {r.warning && <p>{r.warning}</p>}
      {r.checks
        .filter((c) => c.hold)
        .map((c) => (
          <p key={c.id}>
            <strong>Score paused · </strong>
            {c.hold}
          </p>
        ))}
      {r.brief.prompt && <p>Buyer question · {r.brief.prompt}</p>}
      <h2>Checks and actions</h2>
      {r.checks.map((c) => (
        <section key={c.id}>
          <div className="sl-between">
            <h3>{c.title}</h3>
            <StatusPill status={c.status} />
          </div>
          <p>{c.summary}</p>
          <Evidence check={c} />
          {c.status !== "pass" && c.action && (
            <p>
              <strong>
                {r.completed.includes(c.id) ? "Completed · " : ""}
                {c.action}.{" "}
              </strong>
              {c.how}
            </p>
          )}
          <SourceLinks ids={c.sources} settings={settings} />
        </section>
      ))}
      {!!r.questions.length && (
        <>
          <h2>Related buyer questions</h2>
          {r.questions.map((q) => (
            <section key={q.topic}>
              <h3>{q.question}</h3>
              <p>{q.evidence || "No matching detail found."}</p>
            </section>
          ))}
        </>
      )}
      <PrintedObservations report={r} />
      {!!r.answers.length && (
        <>
          <h2>{r.demo ? "Illustrative answers" : "Answer tests"}</h2>
          {r.answers.map((a) => (
            <section key={a.id}>
              <h3>{a.prompt}</h3>
              <p>
                {a.engine} · {a.intent}
                {a.segment && " · " + a.segment}
              </p>
              <AnswerResult answer={a} />
              <AnswerEvidence answer={a} demo={r.demo} />
              <Grade answer={a} />
            </section>
          ))}
        </>
      )}
      {r.research && (
        <>
          <h2>Research · {r.research.read} pages read</h2>
          {r.research.opportunities.map((item, i) => (
            <section key={i}>
              <h3>{item.title}</h3>
              <p>{item.why}</p>
              <p>“{item.quote}”</p>
              <p>{item.url}</p>
            </section>
          ))}
          {r.research.pages.map((item, i) => (
            <section key={i}>
              <h3>{item.title}</h3>
              <p>{item.url}</p>
              <p>{item.error || item.note || item.coverage?.label || item.index}</p>
            </section>
          ))}
        </>
      )}
      {r.interpretation && (
        <>
          <h2>AI review · {r.interpretation.model}</h2>
          {r.interpretation.findings.map((item, i) => (
            <section key={i}>
              <h3>{item.subject}</h3>
              <p>{item.reasoning}</p>
              {item.evidence.map((e, k) => (
                <p key={k}>
                  “{e.excerpt || e.quote}” · {e.url || e.title}
                </p>
              ))}
              <p>{item.action}</p>
            </section>
          ))}
        </>
      )}
      {r.feed && (
        <section>
          <h2>Saved product row</h2>
          <pre>{JSON.stringify(r.feed, null, 2)}</pre>
        </section>
      )}
    </article>
  );
}

interface Props {
  id: string;
  tab: string;
  settings: Settings;
}
export default function Audit(props: Props) {
  const request = useResource<Report>(auditPath(props.id));
  if (request.error) return <Unavailable error={request.error} retry={request.retry} />;
  if (!request.data) return <Loading>Reading report…</Loading>;
  return <ReportView initial={request.data} {...props} />;
}

function ReportView({ initial, settings, tab }: Props & { initial: Report }) {
  const [report, setReport] = useState(initial);
  const prior = useResource<Report>(
    report.brief.previous_id ? auditPath(report.brief.previous_id) : undefined
  );
  const live = useResource<Report>(report.previous_live_id ? auditPath(report.previous_live_id) : undefined);
  const [compareLive, setCompareLive] = useState(false);
  const [busy, setBusy] = useState(false);
  const [rerun, setRerun] = useState<"revision" | "edit" | "published">();
  const [failure, setFailure] = useState("");
  const tabsRef = useRef<HTMLElement>(null);
  const id = report.id;
  const tasks = priorities(report);
  const count = tasks.filter((c) => !report.completed.includes(c.id)).length;
  const tabs = [
    { id: "", name: "Overview" },
    { id: "geo", name: "GEO" },
    { id: "monitor", name: "Monitor", badge: report.trends.unread },
    { id: "plan", name: "Action plan", short: "Fixes", badge: count },
    { id: "fit", name: "Buyer fit" },
    { id: "research", name: "Research" },
    { id: "answers", name: "Answers", badge: report.answers.length },
    ...(report.kind === "product" ? [{ id: "feed", name: "Product feed", short: "Feed" }] : []),
  ];
  const active = tabs.some((t) => t.id === tab) ? tab : "";
  useEffect(() => {
    const nav = tabsRef.current;
    if (!nav) return;
    if (nav.getBoundingClientRect().top < 0) nav.scrollIntoView({ block: "start" });
    const link = nav.querySelector<HTMLElement>("[aria-current]");
    if (link) nav.scrollLeft = Math.max(0, link.offsetLeft - nav.clientWidth / 2 + link.offsetWidth / 2);
  }, [active]);

  const wide = active === "geo" || active === "monitor";
  const [syncError, setSyncError] = useState("");
  const monitoring =
    report.monitor?.state === "active" || report.monitor_runs?.some((r) => r.status === "running");
  useEffect(() => {
    if (active !== "monitor" || report.demo || busy || !monitoring) return;
    const controller = new AbortController();
    const { signal } = controller;
    let timer: number;
    async function sync() {
      try {
        if (document.visibilityState === "visible") {
          const status = await api<Partial<MonitorStatus>>(auditPath(id) + "/monitor/status", { signal });
          if (status.changed !== report.monitor?.updated_at || status.state !== report.monitor?.state) {
            const fresh = await api<Report>(auditPath(id), { signal });
            if (!signal.aborted) setReport(fresh);
          }
          if (!signal.aborted) setSyncError("");
        }
      } catch (e) {
        if (!signal.aborted) setSyncError(message(e));
      } finally {
        if (!signal.aborted) timer = window.setTimeout(sync, delay);
      }
    }
    const next = report.monitor?.upcoming[0];
    const delay =
      next &&
      Date.parse(next) > Date.now() + 30000 &&
      !report.monitor_runs?.some((r) => r.status === "running")
        ? 20000
        : 4500;
    timer = window.setTimeout(sync, delay);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [active, report, busy, id, monitoring]);
  async function refresh() {
    setBusy(true);
    try {
      setReport(await api<Report>(auditPath(id)));
      setSyncError("");
    } catch (e) {
      setSyncError(message(e));
    } finally {
      setBusy(false);
    }
  }

  const update: Update = async (path, body, method = "POST") => {
    setFailure("");
    if (report.demo) {
      if (path.startsWith("tasks/")) {
        const key = path.slice(6);
        setReport((r) => ({
          ...r,
          completed: r.completed.includes(key) ? r.completed.filter((k) => k !== key) : [...r.completed, key],
        }));
      }
      return;
    }
    setBusy(true);
    try {
      setReport(await api<Report>(`${auditPath(id)}/${path}`, { method, body }));
    } catch (e) {
      if (path.startsWith("tasks/")) setFailure(message(e));
      else throw e;
    } finally {
      setBusy(false);
    }
  };
  const edit = () => setRerun("edit");
  const common = { report, settings, busy, update, edit };
  return (
    <div className={"sl-width sl-page report-page" + (wide ? " geo-active" : "")}>
      <div className="sl-between report-actions no-print">
        <a href={wide ? "#geo" : report.demo ? "#new" : "#history"} className="sl-link muted">
          <ArrowLeft size={16} />
          {wide ? "GEO projects" : report.demo ? "New audit" : "Audit history"}
        </a>
        <div className="sl-actions">
          <button className="sl-btn" onClick={() => window.print()}>
            <Printer size={16} />
            Print / PDF
          </button>
          <button
            className="sl-btn"
            onClick={() =>
              download(
                `shortlist-${id}.json`,
                JSON.stringify({ ...report, revenue: undefined, references: settings.sources }, null, 2),
                "application/json"
              )
            }
          >
            <Download size={16} />
            JSON
          </button>
          {id === "geo-example" || id === "monitor-example" ? (
            <a className="sl-btn primary" href="#geo">
              Track your brand <ArrowRight size={16} />
            </a>
          ) : report.demo ? (
            <a className="sl-btn primary" href={reportLink(id === "example" ? "example-revised" : "example")}>
              {id === "example" ? "See revised page" : "Original report"}
              <ArrowRight size={16} />
            </a>
          ) : (
            <button className="sl-btn primary" onClick={edit} disabled={busy}>
              <RotateCcw size={16} />
              Edit &amp; rerun
            </button>
          )}
        </div>
      </div>
      <header className="report-heading">
        <div className="kicker">
          {report.url ? <Globe2 size={16} /> : <FileText size={16} />}
          {report.demo
            ? `Example report${id === "example-revised" ? " · revised" : ""}`
            : `${report.url ? "Website" : "Draft"} audit · ${dateText(report.created_at)}`}
        </div>
        <h1>{report.title}</h1>
        {report.url &&
          (report.demo ? (
            <span>{report.domain}</span>
          ) : (
            <a href={report.url} rel="noopener noreferrer" target="_blank">
              {report.url}
              <ArrowUpRight size={16} />
            </a>
          ))}
      </header>
      <div className="report-screen sl-stack">
        {report.warning && (
          <Notice>
            {report.warning}{" "}
            <button className="sl-link" onClick={() => setRerun("revision")}>
              Try draft copy <ArrowRight size={14} />
            </button>
          </Notice>
        )}
        {(report.method ?? 0) < 4 && (
          <Notice>
            This report uses earlier checks. Rerun for current pricing, rendering and editorial evidence.
          </Notice>
        )}
        {report.checks.some((c) => c.hold) && (
          <section className="sl-card score-hold">
            <h2 className="compact-title">Score paused for review</h2>
            <ul>
              {report.checks
                .filter((c) => c.hold)
                .map((c) => (
                  <li key={c.id}>
                    <strong>{c.title}</strong> · {c.hold}
                  </li>
                ))}
            </ul>
            <a className="sl-link" href={reportLink(report.id, "plan")}>
              Review actions <ArrowRight size={15} />
            </a>
          </section>
        )}
        {report.previous_live_id && (
          <label className="baseline-selector">
            Compare this page with
            <select
              value={compareLive ? "live" : "original"}
              onChange={(e) => setCompareLive(e.target.value === "live")}
            >
              <option value="original">
                {prior.data && !prior.data.url ? "The draft" : "Starting report"}
              </option>
              <option value="live">Last audit of this URL</option>
            </select>
          </label>
        )}
        {!wide && <Changes report={report} prior={compareLive ? live : prior} />}
        <div className="report-layout">
          {!wide && <Sidebar report={report} />}
          <section className="sl-stack audit-report">
            <nav className="report-tabs" aria-label="Report sections" ref={tabsRef}>
              {tabs.map((t) => (
                <a key={t.id} href={reportLink(id, t.id)} aria-current={active === t.id ? "page" : undefined}>
                  {t.short ? (
                    <>
                      <span className="compact-tab">{t.short}</span>
                      <span className="full-tab">{t.name}</span>
                    </>
                  ) : (
                    t.name
                  )}
                  {!!t.badge && <span className="tab-badge">{t.badge}</span>}
                </a>
              ))}
            </nav>
            {failure && <Notice error>{failure}</Notice>}
            {active === "monitor" && syncError && <Notice error>{syncError}</Notice>}
            {active === "monitor" && <GeoMonitor {...common} refresh={refresh} />}
            {active === "geo" && <Geo {...common} previous={compareLive ? live.data : prior.data} />}
            {active === "" && (
              <>
                <a href={reportLink(id, "geo")} className="geo-callout">
                  <ChartNoAxesCombined size={22} />
                  <div>
                    <h3>Generative engine optimization</h3>
                    <p>
                      {report.answers.length
                        ? "See brand mentions, competitor gaps and site citations across " +
                          report.answers.length +
                          " saved " +
                          (report.answers.length === 1 ? "answer." : "answers.")
                        : "Check who AI assistants recommend for your buyer questions."}
                    </p>
                  </div>
                  <span className="sl-link">
                    Open GEO <ArrowRight size={15} />
                  </span>
                </a>
                <Findings {...common} />
              </>
            )}
            {active === "plan" && (
              <>
                <Plan {...common} />
              </>
            )}
            {active === "research" && <Research {...common} previous={live.data ?? prior.data} />}
            {report.url &&
              !report.demo &&
              !report.warning &&
              (active === "" || active === "plan" || active === "fit") && (
                <section className="sl-card sl-between try-revision">
                  <div>
                    <h3>Try a copy change</h3>
                    <p className="sl-small">Compare a draft with this page before publishing.</p>
                  </div>
                  <button className="sl-btn" onClick={() => setRerun("revision")} disabled={busy}>
                    <FilePenLine size={16} />
                    Test new copy
                  </button>
                </section>
              )}
            {!report.url && !report.demo && (active === "" || active === "plan" || active === "fit") && (
              <section className="sl-card sl-between try-revision">
                <div>
                  <h3>Already published?</h3>
                  <p className="sl-small">Check what a crawler can read and compare it with this draft.</p>
                </div>
                <button className="sl-btn" onClick={() => setRerun("published")} disabled={busy}>
                  <Globe2 size={16} />
                  Compare live page
                </button>
              </section>
            )}
            {active === "fit" && <BuyerFit {...common} />}
            {active === "answers" && <Answers {...common} previous={live.data ?? prior.data} />}
            {report.kind === "product" && (
              <div hidden={active !== "feed"}>
                <Feed {...common} />
              </div>
            )}
          </section>
        </div>
      </div>
      {!wide && <PrintView report={report} settings={settings} />}
      {rerun && (
        <Modal
          title={
            rerun === "revision"
              ? "Test new copy"
              : rerun === "published"
                ? "Compare a published page"
                : report.url
                  ? "Run this page again"
                  : "Revise draft copy"
          }
          close={() => setRerun(undefined)}
          busy={busy}
          wide
        >
          <AuditForm previous={report} onBusy={setBusy} mode={rerun} initialURL={prior.data?.brief.url} />
        </Modal>
      )}
    </div>
  );
}
