import { BriefButton, RevisionGuide } from "./Revision";
import { useState } from "react";
import {
  ArrowRight,
  Check,
  CheckCheck,
  ChevronDown,
  CircleHelp,
  ClipboardCheck,
  FileSearch,
  ListChecks,
  MessageCircleQuestion,
  ShieldCheck,
  Square,
  SquareCheckBig,
} from "lucide-react";
import {
  priorities,
  reportLink,
  statuses,
  type Check as Finding,
  type Report,
  type Settings,
  type Status,
  type Update,
} from "./model";
import { CopyButton, Notice, SourceLinks, StatusPill } from "./UI";

interface Props {
  report: Report;
  settings: Settings;
  update: Update;
  busy: boolean;
  edit: () => void;
}
export function Evidence({ check }: { check: Finding }) {
  if (!check.evidence.length) return null;
  return (
    <ul className="evidence">
      {check.evidence.map((text, i) => (
        <li key={i}>{text}</li>
      ))}
    </ul>
  );
}

function TaskButton({ check, report, update, busy }: Props & { check: Finding }) {
  const done = report.completed.includes(check.id);
  return (
    <button
      className="sl-link"
      disabled={busy}
      aria-pressed={done}
      onClick={() => update(`tasks/${check.id}`, { completed: !done }, "PUT")}
    >
      {done ? <SquareCheckBig size={17} /> : <Square size={17} />}
      {done ? "Completed" : "Mark complete"}
    </button>
  );
}

function ContextLink({ check, report, edit }: Props & { check: Finding }) {
  if (check.id === "crawl" && report.url && !report.demo)
    return (
      <a className="sl-link" href={"#robots&url=" + encodeURIComponent(report.url)}>
        Test robots.txt <ArrowRight size={15} />
      </a>
    );
  if (["proof", "compare"].includes(check.id))
    return (
      <a className="sl-link" href={reportLink(report.id, "research")}>
        Compare evidence <ArrowRight size={15} />
      </a>
    );
  if (check.id === "identity" && report.kind === "product")
    return (
      <a className="sl-link" href={reportLink(report.id, "feed")}>
        Review feed <ArrowRight size={15} />
      </a>
    );
  if (check.id === "needs" && !report.needs.length && !report.demo)
    return (
      <button className="sl-link" onClick={edit}>
        Edit buyer question <ArrowRight size={15} />
      </button>
    );
  if (check.id === "external" && !report.demo && report.url)
    return (
      <button className="sl-link" onClick={edit}>
        Edit outside source <ArrowRight size={15} />
      </button>
    );
  if (["needs", "questions"].includes(check.id) && report.questions.length)
    return (
      <a className="sl-link" href={reportLink(report.id, "fit")}>
        Review buyer fit <ArrowRight size={15} />
      </a>
    );
  if (["external", "niche"].includes(check.id))
    return (
      <a className="sl-link" href={reportLink(report.id, "answers")}>
        Test answers <ArrowRight size={15} />
      </a>
    );
  return null;
}

const groups = [
  { name: "Discovery", icon: FileSearch, hint: "Can search engines read the page?" },
  { name: "Relevance", icon: MessageCircleQuestion, hint: "Does the copy answer the buyer’s question?" },
  { name: "Trust", icon: ShieldCheck, hint: "What backs up your claims?" },
];
export function Findings(props: Props) {
  const { report, settings } = props;
  const [filter, setFilter] = useState<Status | "all">("all");
  const tasks = priorities(report);
  const next = tasks.find((c) => !report.completed.includes(c.id));
  const visible = report.checks.filter((c) => filter === "all" || c.status === filter);
  return (
    <div className="sl-stack">
      {next && (
        <div className="priority-card">
          <span>
            <ListChecks size={22} />
          </span>
          <div>
            <div className="kicker">Fix first</div>
            <h3>{next.action}</h3>
            <p>{next.how}</p>
            <a className="sl-link" href={reportLink(report.id, "plan")}>
              See action plan <ArrowRight size={15} />
            </a>
          </div>
        </div>
      )}
      <div className="sl-between filter-checks">
        <h2>Page checks</h2>
        <select
          value={filter}
          onChange={(e) => setFilter(e.target.value as Status | "all")}
          aria-label="Filter page checks"
        >
          <option value="all">All checks ({report.checks.length})</option>
          {Object.entries(statuses).map(([key, name]) => (
            <option key={key} value={key}>
              {name} ({report.summary[key as Status]})
            </option>
          ))}
        </select>
      </div>
      {!visible.length && (
        <div className="sl-empty sl-card">
          <p>No checks have this status.</p>
          <button className="sl-link" onClick={() => setFilter("all")}>
            Show all checks
          </button>
        </div>
      )}
      {groups.map(({ name, icon: Icon, hint }) => {
        const checks = visible.filter((c) => c.group === name);
        return (
          checks.length > 0 && (
            <section key={name} className="sl-card check-section">
              <div className="group-title">
                <Icon size={18} />
                <h3>{name}</h3>
                <span>{hint}</span>
              </div>
              {checks.map((c) => (
                <details key={c.id} className="check-row">
                  <summary>
                    <div>
                      <strong>{c.title}</strong>
                      <p>{c.summary}</p>
                    </div>
                    <StatusPill status={c.status} />
                    <ChevronDown className="chev" size={17} />
                  </summary>
                  <div className="check-body sl-stack">
                    <Evidence check={c} />
                    {!!c.action && c.status !== "pass" && (
                      <div className="sl-tip">
                        <strong>{c.action}</strong>
                        <p>{c.how}</p>
                        <div className="sl-between">
                          <TaskButton check={c} {...props} />
                          <ContextLink check={c} {...props} />
                        </div>
                      </div>
                    )}
                    <SourceLinks ids={c.sources} settings={settings} />
                  </div>
                </details>
              ))}
            </section>
          )
        );
      })}
    </div>
  );
}

export function Plan(props: Props) {
  const { report, settings } = props;
  const tasks = priorities(report);
  const finished = tasks.filter((c) => report.completed.includes(c.id)).length;
  const list = tasks
    .map((c) => `- [${report.completed.includes(c.id) ? "x" : " "}] ${c.action}\n  ${c.how}`)
    .join("\n\n");
  return (
    <div className="sl-stack">
      <div className="sl-between">
        <h2>Action plan</h2>
        <div className="sl-actions">
          <BriefButton report={report} />
          {tasks.length > 0 && <CopyButton value={list} label="Copy checklist" />}
        </div>
      </div>
      <RevisionGuide report={report} />
      {!!tasks.length && (
        <div className="sl-stack plan-header">
          <div className="sl-between">
            <p>Resolve access problems before improving the copy.</p>
            <strong>
              {finished} of {tasks.length} done
            </strong>
          </div>
          <progress value={finished} max={tasks.length} aria-label="Tasks completed" />
          <p className="sl-small">
            {report.demo
              ? "Check off example tasks to try the workflow. These changes reset on reload."
              : "Progress saves here. Run a new audit to verify changes and update the score."}
          </p>
        </div>
      )}
      {finished === tasks.length && (
        <div className="sl-card sl-empty">
          <CheckCheck size={26} />
          <h3>{tasks.length ? "All tasks checked off" : "No open fixes"}</h3>
          <p>Review unverified details and test the questions real buyers ask.</p>
          <a className="sl-link" href={reportLink(report.id, "answers")}>
            Test answers <ArrowRight size={15} />
          </a>
        </div>
      )}
      {[...tasks]
        .sort((a, b) => Number(report.completed.includes(a.id)) - Number(report.completed.includes(b.id)))
        .map((c) => (
          <section
            className={`sl-card sl-stack task-card ${report.completed.includes(c.id) ? "done" : ""}`}
            key={c.id}
          >
            <div className="sl-between">
              <span className="sl-small">
                {c.group} · {c.title}
              </span>
              <StatusPill status={c.status} />
            </div>
            <div>
              <h3>{c.action}</h3>
              <p>{c.how}</p>
            </div>
            <details>
              <summary>Why this matters</summary>
              <p>{c.summary}</p>
              <Evidence check={c} />
              <SourceLinks ids={c.sources} settings={settings} />
            </details>
            <div className="sl-between">
              <TaskButton check={c} {...props} />
              <ContextLink check={c} {...props} />
            </div>
          </section>
        ))}
    </div>
  );
}

export function BuyerFit({ report, edit }: Props) {
  const missing = report.questions.filter((q) => !q.evidence);
  const suggestions = missing.map((q) => "- " + q.question).join("\n");
  const needs = { found: "Matched", missing: "Missing", conflict: "Conflict", review: "Review" };
  return (
    <div className="sl-stack">
      <div className="sl-between">
        <h2>Buyer fit</h2>
        {!report.demo && (
          <button className="sl-link" onClick={edit}>
            Edit &amp; rerun <ArrowRight size={15} />
          </button>
        )}
      </div>
      {report.brief.prompt ? (
        <div className="sl-card sl-stack buyer-intent">
          <div className="sl-between">
            <div className="kicker">Buyer question</div>
            <CopyButton value={report.brief.prompt} />
          </div>
          <blockquote>“{report.brief.prompt}”</blockquote>
          {report.needs.length ? (
            <>
              <p className="sl-small">
                We check price, wording, exclusions and size limits. Review the source before deciding whether
                your offer fits.
              </p>
              <div>
                {report.needs.map((n, i) => (
                  <div className="need-row" key={i}>
                    <div className="sl-between">
                      <strong>{n.label}</strong>
                      <StatusPill
                        status={n.state === "found" ? "pass" : n.state === "conflict" ? "gap" : "partial"}
                        text={needs[n.state]}
                      />
                    </div>
                    <p>{n.evidence}</p>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <Notice>
              We couldn’t check this question. Try concrete requirements with a budget or put exact phrases in
              quotes.
            </Notice>
          )}
        </div>
      ) : (
        <div className="sl-card sl-empty">
          <ClipboardCheck size={26} />
          <h3>What matters to your buyer?</h3>
          <p>
            Add a question with a budget, use case or must-have feature. We’ll check your copy against it.
          </p>
          <button className="sl-btn" onClick={edit}>
            Add a question <ArrowRight size={16} />
          </button>
        </div>
      )}
      {!!report.questions.length && (
        <>
          <div>
            <div className="sl-between">
              <h2>Related questions</h2>
              {!!suggestions && <CopyButton value={suggestions} label="Copy missing questions" />}
            </div>
            <p className="sl-sub">Suggested follow-ups. Expand each one to see the wording we found.</p>
          </div>
          <div className="sl-card questions-list">
            {report.questions.map((q) => (
              <details className="check-row" key={q.topic}>
                <summary>
                  <div>
                    <span className="sl-small">{q.topic}</span>
                    <strong>{q.question}</strong>
                  </div>
                  {q.evidence ? (
                    <span className="fit-yes">
                      <Check size={15} />
                      Signal found
                    </span>
                  ) : (
                    <span className="fit-no">
                      <CircleHelp size={15} />
                      Missing
                    </span>
                  )}
                  <ChevronDown className="chev" size={17} />
                </summary>
                <p>
                  {q.evidence ||
                    "No matching wording found. If this matters to your buyer, give a precise answer near the decision point."}
                </p>
              </details>
            ))}
          </div>
        </>
      )}
      <div className="sl-actions">
        <a className="sl-btn primary" href={reportLink(report.id, "answers")}>
          Test a buyer question <ArrowRight size={16} />
        </a>
      </div>
    </div>
  );
}
