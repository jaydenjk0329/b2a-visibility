import { useRef, useState } from "react";
import {
  ArrowRight,
  Bell,
  CalendarClock,
  ChartNoAxesCombined,
  CircleDollarSign,
  Download,
  Pause,
  RefreshCw,
} from "lucide-react";
import { AddAnswer } from "./Answers";
import { AnswerDialog } from "./GeoDialogs";
import { searchLabel, type GeoProps } from "./geo";
import { Actions, Citations, Positions, rankedAlerts, RunHistory } from "./MonitorDetails";
import { MonitorChart } from "./MonitorChart";
import { MonitorSchedule } from "./MonitorSchedule";
import { dates, money, previousPeriod, RevenuePanel } from "./MonitorRevenue";
import { exportTrends, last, metricNames, percent, stamp, type Metric, type Series } from "./monitor";
import { message, reportLink, type Answer, type Report } from "./model";
import { Notice } from "./UI";
import "./monitor.css";

const sections = {
  actions: "Page fixes",
  alerts: "Alerts",
  links: "Citations",
  positions: "Positions",
  runs: "Run history",
  revenue: "Revenue",
};
type Section = keyof typeof sections;

function MonitorPrint({ report, series }: { report: Report; series?: Series }) {
  return (
    <article className="print-only geo-print">
      <h2>Visibility monitor {report.demo && "· Fictional example"}</h2>
      {series ? (
        <>
          <p>
            {[series.brand, series.engine, searchLabel(series.search), series.context]
              .filter(Boolean)
              .join(" · ")}
          </p>
          <p>
            {series.questions} matched buyer questions per round. Questions are weighted equally. A dash means
            the evidence is incomplete.
          </p>
          {series.points.map((p) => (
            <section key={p.round}>
              <h3>
                {p.name} · {p.ids.length} replies
              </h3>
              <p>
                {(Object.keys(metricNames) as Metric[])
                  .map((k) => metricNames[k] + " " + percent(p.rates[k]))
                  .join(" · ")}
              </p>
              {series.peers.length > 0 && (
                <p>
                  Competitor mentions ·{" "}
                  {series.peers.map((name) => name + " " + percent(p.rates.peers[name])).join(" · ")}
                </p>
              )}
            </section>
          ))}
          <h2>Prioritized page changes</h2>
          {series.actions.map((a) => (
            <section key={a.id}>
              <h3>
                {a.title} · {a.prompt}
              </h3>
              <p>{a.page_fix?.action ?? a.action}</p>
              {a.page_fix?.quote && <p>Saved copy · “{a.page_fix.quote}”</p>}
            </section>
          ))}
          {series.positions.some((q) => q.positions.some((p) => p !== null)) && (
            <>
              <h2>Reviewed shortlist positions</h2>
              {series.positions
                .filter((q) => q.positions.some((p) => p !== null))
                .map((q) => (
                  <p key={q.id}>
                    {q.prompt} ·{" "}
                    {q.positions.map((p) => (p === null ? "—" : "#" + Number(p.toFixed(1)))).join(" / ")}
                  </p>
                ))}
            </>
          )}
          <h2>Citation history</h2>
          {series.citations.map((c) => (
            <p key={c.url}>
              {c.url} · {c.state} · {c.counts.map((n) => n ?? "—").join(" / ")}
            </p>
          ))}
        </>
      ) : (
        <p>No eligible answers yet.</p>
      )}
    </article>
  );
}

function Highlights({ report, jump }: { report: Report; jump: (s: Section) => void }) {
  const alerts = rankedAlerts(report.trends.series);
  const top = alerts.find((a) => !a.issue.read);
  const latest = report.revenue?.[0];
  const prior = latest && previousPeriod(report.revenue!, latest);
  const n = report.trends.unread;
  return (
    <aside className="mo-highlights">
      <section className="sl-card mo-alert-card">
        <span className="sl-inline">
          <Bell size={17} /> {n ? n + " unread " + (n === 1 ? "alert" : "alerts") : "Alerts"}
        </span>
        <strong>{top ? top.issue.title : alerts.length ? "You’re caught up" : "No changes flagged"}</strong>
        {top ? (
          <span className="mo-alert-question">{top.issue.prompt}</span>
        ) : (
          <span>We check for lost mentions, citations, recommendations and competitor gains.</span>
        )}
        <button className="sl-link" onClick={() => jump("alerts")}>
          Review alerts <ArrowRight size={15} />
        </button>
      </section>
      <section className="sl-card mo-sales-card">
        <span className="sl-inline">
          <CircleDollarSign size={18} /> AI referral revenue
        </span>
        {latest ? (
          <>
            <span className="mo-number">
              <strong>{money(latest.net, latest.currency)}</strong>
              {prior && prior.net > 0 && (
                <span
                  className={
                    latest.net > prior.net ? "mo-up" : latest.net < prior.net ? "mo-down" : "mo-same"
                  }
                >
                  {latest.net > prior.net ? "+" : ""}
                  {Number((100 * (latest.net / prior.net - 1)).toFixed(1))}%
                </span>
              )}
            </span>
            <span>
              {dates(latest)} · {latest.orders} {latest.orders === 1 ? "order" : "orders"} · {latest.currency}{" "}
              net
            </span>
          </>
        ) : (
          <span>
            {report.url
              ? "Match orders to recorded AI referrals and subtract refunds."
              : "Revenue attribution needs a live landing page."}
          </span>
        )}
        <button className="sl-link" onClick={() => jump("revenue")}>
          View revenue <ArrowRight size={15} />
        </button>
      </section>
    </aside>
  );
}

function Start({ report, configure, waiting }: { report: Report; configure: () => void; waiting: boolean }) {
  return (
    <section className="sl-card sl-empty mo-start">
      <ChartNoAxesCombined size={34} />
      <h3>{waiting ? "Waiting for the first complete run" : "Start with a buyer question"}</h3>
      <p>
        {waiting
          ? "You can leave this page. Keep the Shortlist server running to collect replies."
          : "Use the same unbranded questions across rounds. Track mentions and links immediately, then review the replies for recommendations."}
      </p>
      {!report.demo && (
        <div className="sl-actions">
          <a className="sl-btn" href={reportLink(report.id, "geo")}>
            {report.benchmark ? "Add answers in GEO" : "Set up questions in GEO"}
          </a>
          {!waiting && report.benchmark && (
            <button className="sl-link" onClick={configure}>
              Set up a schedule <ArrowRight size={15} />
            </button>
          )}
        </div>
      )}
      <a className="sl-link" href={reportLink("monitor-example", "monitor")}>
        Explore a fictional week <ArrowRight size={15} />
      </a>
    </section>
  );
}

function seriesLabel(s: Series, all: Series[]) {
  const duplicate = all.some((other) => other !== s && other.engine === s.engine);
  return [
    s.engine,
    duplicate && s.brand,
    s.scheduled ? "Daily" : "Manual",
    searchLabel(s.search),
    s.context,
    s.questions + (s.questions === 1 ? " question" : " questions"),
    duplicate && last(s.points).name,
    duplicate && s.id.slice(0, 5),
  ]
    .filter(Boolean)
    .join(" · ");
}

export function GeoMonitor(props: GeoProps & { refresh: () => void }) {
  const { report, busy, update, refresh } = props;
  const { trends, monitor, demo } = report;
  const [picked, choose] = useState("");
  const [metric, setMetric] = useState<Metric>("mentions");
  const [configuration, configure] = useState(false);
  const [error, warn] = useState("");
  const [tab, select] = useState<Section>("actions");
  const [requested, view] = useState<string[]>([]);
  const [repeat, test] = useState<Answer>();
  const panel = useRef<HTMLDivElement>(null);
  const series =
    trends.series.find((s) => s.id === picked) ?? trends.series.find((s) => s.scheduled) ?? trends.series[0];
  const runs = report.monitor_runs ?? [];
  const running = last(runs)?.status === "running";
  const active = monitor?.state === "active";
  const notices = trends.unread;
  const current = series && last(series.points);
  const answers = new Map(report.answers.map((a) => [a.id, a]));
  const shown = requested.flatMap((id) => answers.get(id) ?? []);
  const status = demo
    ? "Fictional data" + (runs.length ? " · " + runs.length + " daily rounds" : "")
    : running
      ? active
        ? "Collecting replies…"
        : "Finishing current request…"
      : active
        ? "Daily monitoring on"
        : monitor?.state === "paused"
          ? "Monitoring paused"
          : monitor
            ? "Schedule complete"
            : "Daily monitoring off";
  async function pause() {
    warn("");
    try {
      await update("monitor/pause");
    } catch (e) {
      warn(message(e));
    }
  }
  function jump(section: Section) {
    select(section);
    panel.current?.focus({ preventScroll: true });
    panel.current?.scrollIntoView({ block: "start" });
  }
  function inspect(ids: string[]) {
    const reviewed = (id: string) => (answers.get(id)?.review?.verdict ?? "unreviewed") !== "unreviewed";
    view([...ids].sort((x, y) => Number(reviewed(x)) - Number(reviewed(y))));
  }
  return (
    <>
      <div className="mo sl-stack">
        <div className="sl-between mo-toolbar">
          <div>
            <h2>Visibility monitor</h2>
            <p className="sl-small" role="status">
              <span className={"mo-state" + (active ? " on" : "")}>{status}</span>
              {demo && series
                ? " · " + trends.series.length + " series"
                : active && monitor.upcoming[0]
                  ? " · Next " + stamp(monitor.upcoming[0], monitor.draft.zone)
                  : ""}
            </p>
          </div>
          <div className="sl-actions">
            {!demo && (
              <button
                className="sl-icon"
                aria-label="Refresh monitor"
                title="Refresh monitor"
                disabled={busy}
                onClick={refresh}
              >
                <RefreshCw size={16} />
              </button>
            )}
            {series && (
              <button className="sl-link" onClick={() => exportTrends(series, demo)}>
                <Download size={15} /> Export trends
              </button>
            )}
            {!demo &&
              (active ? (
                <button className="sl-btn" disabled={busy} onClick={pause}>
                  <Pause size={16} /> Pause monitoring
                </button>
              ) : (
                <button className="sl-btn primary" onClick={() => configure(true)} disabled={busy || running}>
                  <CalendarClock size={16} /> {monitor ? "New schedule" : "Schedule daily"}
                </button>
              ))}
          </div>
        </div>
        {error && <Notice error>{error}</Notice>}
        {monitor?.reason && (
          <Notice>
            {monitor.reason}{" "}
            <button className="sl-link" onClick={() => jump("runs")}>
              View run history <ArrowRight size={15} />
            </button>
          </Notice>
        )}
        {running && (
          <div className="mo-callout sl-between" role="status">
            <span>
              {last(runs).name} · {last(runs).saved} of {last(runs).expected} replies saved
            </span>
            <button className="sl-link" onClick={() => jump("runs")}>
              View progress <ArrowRight size={15} />
            </button>
          </div>
        )}
        {series && (
          <div className="sl-between mo-controls">
            <label className="mo-filter">
              Model and questions
              <select value={series.id} onChange={(e) => choose(e.target.value)}>
                {trends.series.map((s) => (
                  <option key={s.id} value={s.id}>
                    {seriesLabel(s, trends.series)}
                  </option>
                ))}
              </select>
            </label>
            <span className="sl-small">
              {series.points.length} {series.points.length === 1 ? "round" : "rounds"} ·{" "}
              {series.points.reduce((n, p) => n + p.ids.length, 0)} replies
            </span>
          </div>
        )}
        <div className="mo-top">
          {series ? (
            <MonitorChart key={series.id} series={series} open={inspect} metric={metric} choose={setMetric} />
          ) : (
            <Start report={report} configure={() => configure(true)} waiting={active || running} />
          )}
          <Highlights report={report} jump={jump} />
        </div>
        <div className="sl-card mo-details" tabIndex={-1} ref={panel}>
          <div className="mo-sections" role="group" aria-label="Monitor details">
            {(Object.keys(sections) as Section[]).map((id) => {
              const count =
                id === "alerts"
                  ? notices
                  : id === "actions"
                    ? series?.actions.length
                    : id === "links"
                      ? series?.citations.length
                      : undefined;
              return (
                <button key={id} onClick={() => select(id)} aria-pressed={tab === id}>
                  {sections[id]}
                  {!!count && <span>{count}</span>}
                </button>
              );
            })}
          </div>
          {tab === "runs" ? (
            <RunHistory report={report} open={inspect} />
          ) : tab === "revenue" ? (
            <RevenuePanel {...props} />
          ) : !series ? (
            <div className="mo-panel sl-stack">
              <p>
                {tab === "alerts"
                  ? "Alerts appear after two matched rounds."
                  : tab === "positions"
                    ? "Review a ranked recommendation to record the position of your brand."
                    : tab === "links"
                      ? "Citation history appears when verified URLs are available."
                      : "Page changes will appear here as replies come in. Track the same questions more than once to spot lost recommendations."}
              </p>
            </div>
          ) : tab === "positions" ? (
            <Positions key={series.id} series={series} open={inspect} demo={demo} />
          ) : tab === "links" ? (
            <Citations key={series.id} series={series} open={inspect} demo={demo} />
          ) : (
            <Actions
              key={series.id + tab}
              {...props}
              series={series}
              open={inspect}
              alerts={tab === "alerts"}
            />
          )}
        </div>
        <details className="mo-method">
          <summary>How this monitor works</summary>
          <p>
            Every question gets the same weight. Repeated answers are averaged within each question. Each
            chart compares up to 30 rounds with the same model, test context, search mode, tracked names and
            exact set of unbranded questions. Scheduled tests and manual tests stay separate.
          </p>
          <p>
            Points are spaced by round. Missing evidence leaves a gap. Reviews must cover every reply for a
            recommendation rate. Site and page links require known citation results. An alert compares the
            same question in adjacent matched rounds. A single change can reflect normal answer variation.
            Recheck it before making an edit.
          </p>
          <p>
            Alerts stay in this workspace. Daily collection requires a running server and explicit approval.
            Provider API answers may differ from consumer apps. Gemini runs without search. We never infer
            revenue from a citation.
          </p>
          {current && (
            <p>
              {current.name} · {current.graded}/{current.ids.length} reviewed. {trends.excluded_runs}{" "}
              incomplete runs excluded.
            </p>
          )}
          <a className="sl-link" href={reportLink(report.id, "geo")}>
            See the GEO report <ArrowRight size={15} />
          </a>
        </details>
        {configuration && <MonitorSchedule {...props} close={() => configure(false)} />}
        {shown.length > 0 && (
          <AnswerDialog
            {...props}
            key={requested.join("-")}
            answers={shown}
            close={() => view([])}
            repeat={(a) => {
              view([]);
              test(a);
            }}
          />
        )}
        {repeat && <AddAnswer {...props} initial={repeat} close={() => test(undefined)} />}
      </div>
      <MonitorPrint report={report} series={series} />
    </>
  );
}
