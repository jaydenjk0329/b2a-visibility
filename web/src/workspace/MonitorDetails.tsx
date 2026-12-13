import { useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  Bell,
  CheckCheck,
  ChevronLeft,
  ChevronRight,
  Clock3,
  Download,
  Link2,
  ListChecks,
  ListOrdered,
} from "lucide-react";
import {
  csv,
  dayText,
  exportCitations,
  last,
  percent,
  rankLabel,
  stamp,
  type Issue,
  type Series,
} from "./monitor";
import { providerLabel, type Provider } from "./intelligence";
import type { GeoProps } from "./geo";
import { message, reportLink, type Report } from "./model";
import { Notice } from "./UI";

type Open = (ids: string[]) => void;
type Bucket = { series: Series; issue: Issue };
const byDate = ({ issue, series }: Bucket) => series.points.find((p) => p.round === issue.round)!;

export function rankedAlerts(series: Series[]) {
  return series
    .flatMap((s) => s.alerts.map((issue) => ({ series: s, issue })))
    .sort(
      (a, b) =>
        Number(a.issue.read) - Number(b.issue.read) ||
        (byDate(b).at ?? "").localeCompare(byDate(a).at ?? "") ||
        a.issue.priority - b.issue.priority ||
        a.issue.prompt.localeCompare(b.issue.prompt)
    );
}

export function Actions({
  series,
  open,
  alerts,
  report,
  update,
  busy,
}: GeoProps & {
  series: Series;
  open: Open;
  alerts: boolean;
}) {
  const [filter, choose] = useState("all");
  const [error, warn] = useState("");
  const [limit, more] = useState(8);
  const items = alerts
    ? rankedAlerts(filter === "selected" ? [series] : report.trends.series).filter(
        ({ issue }) => filter !== "unread" || !issue.read
      )
    : series.actions.map((issue) => ({ series, issue }));
  const unread = items.filter(({ issue }) => !issue.read).map(({ issue }) => issue.id);
  async function mark(ids: string[], read: boolean) {
    warn("");
    try {
      await update("monitor/alerts", { ids, read }, "PUT");
    } catch (e) {
      warn(message(e));
    }
  }
  return (
    <div className="mo-panel sl-stack">
      <div className="sl-between">
        <h3 className="sl-inline">
          {alerts ? (
            <>
              <Bell size={18} /> Visibility alerts
            </>
          ) : (
            <>
              <ListChecks size={20} /> Prioritized page changes
            </>
          )}
        </h3>
        {alerts ? (
          <div className="sl-actions">
            <select
              aria-label="Filter alerts"
              value={filter}
              onChange={(e) => {
                choose(e.target.value);
                more(8);
              }}
            >
              <option value="all">All models</option>
              <option value="unread">Unread only</option>
              <option value="selected">Selected series</option>
            </select>
            {!!unread.length && !report.demo && (
              <button className="sl-link" onClick={() => mark(unread.slice(0, 1000), true)} disabled={busy}>
                <CheckCheck size={16} />
                {unread.length > 1000 ? "Mark 1,000 read" : "Mark all read"}
              </button>
            )}
          </div>
        ) : (
          <span className="sl-small">
            {series.engine} · {last(series.points).name}
          </span>
        )}
      </div>
      <p className="sl-small">
        {alerts
          ? "Changes in matched questions across consecutive rounds. Unread alerts appear first."
          : "Lost recommendations come first, followed by objections, lower positions, citation losses and competitor gaps. Open a reply to check the evidence and plan an edit."}
      </p>
      {error && <Notice error>{error}</Notice>}
      <div>
        {items.slice(0, limit).map((row) => {
          const { issue, series: s } = row;
          return (
            <article key={issue.id} className="mo-issue">
              <div>
                <div className="sl-inline mo-caption">
                  <span className={issue.alert ? "mo-tag warning" : "mo-tag"}>{issue.title}</span>
                  {alerts && (
                    <span>
                      {s.engine} · {byDate(row).name}
                    </span>
                  )}
                  {issue.segment && <span>{issue.segment}</span>}
                  {issue.planned && <span className="mo-tag">Edit planned</span>}
                  {alerts && !issue.read && <span className="mo-unread">Unread</span>}
                </div>
                <h4>{issue.prompt}</h4>
                {!!issue.changes.length && (
                  <div className="sl-inline mo-changes">
                    {issue.changes.map((change, i) => (
                      <span key={i}>
                        {change.name}{" "}
                        <b>
                          {change.unit === "position"
                            ? rankLabel(change.before) + " → " + rankLabel(change.after)
                            : percent(change.before) + " → " + percent(change.after)}
                        </b>
                      </span>
                    ))}
                  </div>
                )}
                {!issue.alert && !!issue.rivals.length && (
                  <p className="sl-small">Also mentioned · {issue.rivals.join(", ")}</p>
                )}
                <p>{issue.page_fix?.action ?? issue.action}</p>
                {issue.page_fix?.quote && <blockquote>Saved copy · “{issue.page_fix.quote}”</blockquote>}
              </div>
              <div className="sl-actions">
                <button className="sl-btn" onClick={() => open(issue.ids)}>
                  Review {issue.ids.length === 1 ? "reply" : "replies"} <ArrowUpRight size={15} />
                </button>
                {!!issue.prior.length && (
                  <button className="sl-link" onClick={() => open(issue.prior)}>
                    Previous {issue.prior.length === 1 ? "reply" : "replies"}
                  </button>
                )}
                {alerts && !report.demo && (
                  <button
                    className="sl-link muted"
                    disabled={busy}
                    onClick={() => mark([issue.id], !issue.read)}
                  >
                    Mark {issue.read ? "unread" : "read"}
                  </button>
                )}
              </div>
            </article>
          );
        })}
        {!items.length && (
          <p className="mo-quiet">
            {alerts
              ? filter === "unread"
                ? "You’re caught up."
                : "No changes to flag yet. Alerts need at least two matched rounds."
              : "No page issues found for this round. Check unreviewed replies for recommendations and objections."}
          </p>
        )}
      </div>
      {items.length > limit && (
        <button className="sl-link" onClick={() => more(limit + 12)}>
          Show more ({items.length - limit} remaining)
        </button>
      )}
    </div>
  );
}

function useRoundWindow(series: Series) {
  const [offset, shift] = useState(0);
  const { points } = series;
  const end = points.length - Math.min(offset, Math.max(0, points.length - 7));
  const start = Math.max(0, end - 7);
  const days = points.slice(start, end);
  const style = { gridTemplateColumns: "repeat(" + days.length + ",minmax(0,1fr))" };
  const header = (
    <div className="mo-cite-row mo-cite-head">
      <div className="sl-inline">
        {points.length > 7 && (
          <button
            className="sl-icon"
            aria-label="Earlier rounds"
            disabled={start === 0}
            onClick={() => shift(Math.min(offset + 7, points.length - 7))}
          >
            <ChevronLeft size={17} />
          </button>
        )}
        {series.engine} · Rounds {start + 1}–{end}
        {points.length > 7 && (
          <button
            className="sl-icon"
            aria-label="Later rounds"
            disabled={!offset}
            onClick={() => shift(Math.max(0, offset - 7))}
          >
            <ChevronRight size={17} />
          </button>
        )}
      </div>
      <div className="mo-cells" style={style}>
        {days.map((p, i) => (
          <span key={p.round} title={p.name}>
            {series.scheduled ? dayText(p) : "R" + (i + start + 1)}
          </span>
        ))}
      </div>
    </div>
  );
  return { days, start, style, header };
}

export function Positions({ series, open, demo }: { series: Series; open: Open; demo: boolean }) {
  const { days, start, header, style } = useRoundWindow(series);
  const recorded = series.positions.filter((q) => q.positions.some((n) => n !== null));
  const [showAll, expand] = useState(false);
  const rows = recorded.length && !showAll ? recorded : series.positions;
  function exportPositions() {
    csv("shortlist-positions-" + series.id, [
      ["Record", "Brand", "Model", "Question", "Segment", ...series.points.map((p) => p.name)],
      ...series.positions.map((q) => [
        demo ? "Fictional" : "Reviewed",
        series.brand,
        series.engine,
        q.prompt,
        q.segment,
        ...q.positions,
      ]),
    ]);
  }
  return (
    <div className="mo-panel sl-stack">
      <div className="sl-between">
        <h3 className="sl-inline">
          <ListOrdered size={19} />
          Shortlist positions
        </h3>
        {!!recorded.length && (
          <button className="sl-link" onClick={exportPositions}>
            <Download size={15} /> Export positions
          </button>
        )}
      </div>
      <p className="sl-small">
        #1 means the first choice in an explicitly ranked answer. Repeated replies show the mean position only
        when each one has a recorded rank. Unranked replies stay blank. Select any cell to check the evidence.
      </p>
      {!demo && (
        <p className="sl-small">
          Choose <strong>Review answer → Recommended</strong> to record a position. The order of names in
          prose doesn’t count as a ranking.
        </p>
      )}
      {!!recorded.length && recorded.length < series.positions.length && (
        <label className="sl-checkbox">
          <input type="checkbox" checked={showAll} onChange={(e) => expand(e.target.checked)} /> Include
          questions without a position
        </label>
      )}
      <div>
        {header}
        {rows.map((q) => (
          <div className="mo-cite-row" key={q.id}>
            <div>
              <strong>{q.prompt}</strong>
              <p className="sl-small">{q.segment}</p>
            </div>
            <div className="mo-cells" style={style}>
              {days.map((day, i) => {
                const value = q.positions[start + i];
                const label = rankLabel(value);
                return (
                  <button
                    key={day.round}
                    className={value === null ? "mo-unknown" : ""}
                    title={day.name}
                    aria-label={label + " · " + day.name + " · " + q.prompt}
                    onClick={() => open(q.ids[start + i])}
                  >
                    {label}
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

const states = {
  lost: "Lost",
  new: "New",
  kept: "Retained",
  first: "First seen",
  unknown: "Unknown",
  earlier: "Earlier",
};
export function Citations({ series, open, demo }: { series: Series; open: Open; demo: boolean }) {
  const [filter, choose] = useState("all");
  const [limit, more] = useState(12);
  const { citations } = series;
  const { days, start, header, style } = useRoundWindow(series);
  const rows = citations.filter(
    (c) => filter === "all" || (filter === "official" && c.official) || filter === c.state
  );

  return (
    <div className="mo-panel sl-stack">
      <div className="sl-between">
        <h3 className="sl-inline">
          <Link2 size={19} /> Citation history
        </h3>
        {!!citations.length && (
          <div className="sl-actions">
            <select
              aria-label="Filter citations"
              value={filter}
              onChange={(e) => {
                choose(e.target.value);
                more(12);
              }}
            >
              <option value="all">All sources</option>
              <option value="official">Official pages</option>
              {Object.entries(states)
                .filter(([k]) => citations.some((c) => c.state === k))
                .map(([k, name]) => (
                  <option key={k} value={k}>
                    {name}
                  </option>
                ))}
            </select>
            <button className="sl-link" onClick={() => exportCitations(series, demo)}>
              <Download size={15} /> Export citations
            </button>
          </div>
        )}
      </div>
      <p className="sl-small">
        Each cell counts distinct buyer questions linking to the URL. Select a count to read its replies. A
        dash means the source list was incomplete. Status compares the latest two rounds.
      </p>
      {rows.length ? (
        <div>
          {header}
          {rows.slice(0, limit).map((c) => (
            <div className="mo-cite-row" key={c.url}>
              <div>
                <div className="sl-inline">
                  <strong>{c.domain}</strong>
                  {c.official && <span className="mo-tag">Official</span>}
                  <span
                    className={"mo-tag " + (c.state === "lost" ? "warning" : c.state === "new" ? "gain" : "")}
                  >
                    {states[c.state]}
                  </span>
                </div>
                <div className="sl-small">
                  {demo ? (
                    c.url
                  ) : (
                    <a className="sl-link" href={c.url} rel="noreferrer noopener" target="_blank">
                      {c.url} <ArrowUpRight size={13} />
                    </a>
                  )}
                </div>
              </div>
              <div className="mo-cells" style={style}>
                {days.map((p, i) => {
                  const value = c.counts[start + i];
                  const label =
                    c.domain +
                    " · " +
                    p.name +
                    " · " +
                    (value === null ? "unknown" : value + (value === 1 ? " question" : " questions"));
                  return value ? (
                    <button
                      key={p.round}
                      aria-label={label}
                      title={label}
                      onClick={() => open(c.ids[start + i])}
                    >
                      {value}
                    </button>
                  ) : (
                    <span key={p.round} title={label} aria-label={label}>
                      {value ?? "—"}
                    </span>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      ) : (
        <p className="mo-quiet">
          {!citations.length
            ? "No verified URLs in this series. Search-off or missing sources won’t count as losses."
            : "No sources match that filter."}
        </p>
      )}
      {rows.length > limit && (
        <button className="sl-link" onClick={() => more(limit + 20)}>
          Show more sources
        </button>
      )}
    </div>
  );
}

export function RunHistory({ report, open }: { report: Report; open: Open }) {
  const schedule = report.monitor;
  const runs = [...(report.monitor_runs ?? [])].reverse();
  const [limit, more] = useState(10);
  return (
    <div className="mo-panel sl-stack">
      <h3 className="sl-inline">
        <Clock3 size={18} /> Daily run history
      </h3>
      {schedule && (
        <div className="mo-callout">
          <div className="sl-between">
            <strong>
              {schedule.attempted} of {schedule.max_requests} approved calls attempted
            </strong>
            <span>{schedule.skipped} dates skipped</span>
          </div>
          <p>
            {schedule.draft.providers
              .map((name) => providerLabel[name] + " · " + schedule.models[name])
              .join(" / ")}
          </p>
          <p className="sl-small">
            {schedule.daily} per day · {schedule.draft.time} {schedule.draft.zone} · Approved{" "}
            {stamp(schedule.approved_at, schedule.draft.zone)}
          </p>
          {schedule.state === "active" && !!schedule.upcoming.length && (
            <details>
              <summary>Upcoming runs ({schedule.upcoming.length})</summary>
              {schedule.upcoming.map((slot) => (
                <p className="sl-small" key={slot}>
                  {stamp(slot, schedule.draft.zone)}
                </p>
              ))}
            </details>
          )}
        </div>
      )}
      {!runs.length ? (
        <p>
          No daily runs yet. Each approved run will show the request count, saved replies and any provider
          errors here.
        </p>
      ) : (
        <>
          <p className="sl-small">
            Only complete runs with every reply still saved enter the chart. You can still inspect replies
            saved before an interruption. Costs depend on your provider and may include unsuccessful attempts.
          </p>
          <div>
            {runs.slice(0, limit).map((run) => {
              const ids = report.answers.filter((a) => a.monitor_run === run.id).map((a) => a.id);
              return (
                <div className="mo-run sl-between" key={run.id}>
                  <div>
                    <div className="sl-inline">
                      <strong>{run.name}</strong>
                      <span
                        className={
                          "mo-tag " +
                          (run.status === "complete" ? "gain" : run.status === "running" ? "" : "warning")
                        }
                      >
                        {run.status}
                      </span>
                    </div>
                    <p className="sl-small">
                      {stamp(run.started_at)} · {run.attempted}/{run.expected} attempted · {run.saved} saved{" "}
                      {ids.length < run.saved && " · " + (run.saved - ids.length) + " later removed"}
                    </p>
                    {Object.entries(run.failures).map(([key, reason]) => (
                      <p className="mo-error" key={key}>
                        {providerLabel[key as Provider]} · {reason}
                      </p>
                    ))}
                  </div>
                  {!!ids.length && (
                    <button className="sl-link" onClick={() => open(ids)}>
                      View {ids.length} {ids.length === 1 ? "reply" : "replies"} <ArrowRight size={15} />
                    </button>
                  )}
                </div>
              );
            })}
          </div>
          {runs.length > limit && (
            <button className="sl-link" onClick={() => more(limit + 15)}>
              Earlier runs
            </button>
          )}
        </>
      )}
      <a className="sl-link" href={reportLink(report.id, "geo")}>
        See all rounds in GEO <ArrowRight size={15} />
      </a>
    </div>
  );
}
