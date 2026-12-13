import { useId, useState } from "react";
import { ArrowUpRight, ChevronLeft, ChevronRight } from "lucide-react";
import { dayText, last, metricNames, percent, type Metric, type Point, type Series } from "./monitor";

const colors = ["#007156", "#ba591e", "#4865b7", "#974979", "#6b7327", "#417484"];
const patterns = ["", "7 4", "3 4", "10 3 2 3", "10 6", "2 2"];
const metricNotes: Record<Metric, string> = {
  mentions: "Share of replies naming each brand. More than one can appear.",
  site: "Replies linking any official page for the tracked brand.",
  page: "Replies linking this exact page, ignoring campaign tags.",
  recommended: "Replies marked recommended in a human review.",
  competing: "Replies naming a tracked competitor without your brand.",
};
const x = (i: number, n: number) => (n === 1 ? 50 : (100 * i) / (n - 1));
const path = (values: (number | null)[]) =>
  values
    .map((v, i) =>
      v === null ? "" : (values[i - 1] == null ? "M" : "L") + x(i, values.length) + " " + (100 - v)
    )
    .join(" ");
export function Movement({ now, before }: { now: number | null; before?: number | null }) {
  if (now == null || before == null) return null;
  const delta = Number((now - before).toFixed(1));
  return (
    <span className={delta > 0 ? "mo-up" : delta < 0 ? "mo-down" : "mo-same"}>
      {delta > 0 ? "+" : ""}
      {delta} pp
    </span>
  );
}
function tick(point: Point, i: number, points: Point[]) {
  const label = dayText(point);
  return points.some((p, index) => i !== index && dayText(p) === label) || label.length > 7
    ? "R" + (i + 1)
    : label;
}

export function MonitorChart({
  series,
  metric,
  choose,
  open,
}: {
  series: Series;
  metric: Metric;
  choose: (m: Metric) => void;
  open: (ids: string[]) => void;
}) {
  const gradient = useId();
  const [pinned, pin] = useState("");
  const [hover, pointAt] = useState<number>();
  const [hidden, hide] = useState<string[]>([]);
  const { points, brand, peers } = series;
  const n = points.length;
  const selected = points.find((p) => p.round === pinned) ?? last(points);
  const current = points[hover ?? -1] ?? selected;
  const index = points.indexOf(current);
  const seen = metric === "mentions" ? peers : [];
  const lines = [brand, ...seen].map((name, idx) => ({
    name,
    color: colors[idx],
    pattern: patterns[idx],
    hidden: idx > 0 && hidden.includes(name),
    values: points.map((p) => (idx ? p.rates.peers[name] : p.rates[metric])),
  }));
  const area = lines[0].values.every((v) => v !== null) && n > 1;
  const showFew = (i: number, max: number) =>
    i === n - 1 || i === 0 || (i % Math.ceil(n / max) === 0 && n - i > Math.ceil(n / max));
  const hasValues = lines[0].values.some((v) => v !== null);
  const ungraded = current.ids.length - current.graded;
  return (
    <section className="sl-card mo-chart">
      <div className="sl-between mo-plot-title">
        <h3>Visibility over time</h3>
        <select value={metric} aria-label="Trend metric" onChange={(e) => choose(e.target.value as Metric)}>
          {Object.entries(metricNames).map(([k, label]) => (
            <option key={k} value={k}>
              {label}
            </option>
          ))}
        </select>
      </div>
      <div className="mo-legend">
        {lines.map((line, i) => {
          const item = (
            <>
              <span className="mo-name">
                <svg width="22" height="10" aria-hidden>
                  <path d="M1 5 H21" strokeWidth="2.6" stroke={line.color} strokeDasharray={line.pattern} />
                </svg>
                {line.name}
              </span>
              <span className="mo-number">
                <strong>{percent(line.values[index])}</strong>
                <Movement now={line.values[index]} before={line.values[index - 1]} />
              </span>
            </>
          );
          return i ? (
            <button
              type="button"
              key={line.name}
              title={"Toggle " + line.name}
              aria-pressed={!line.hidden}
              onClick={() =>
                hide(line.hidden ? hidden.filter((v) => v !== line.name) : [...hidden, line.name])
              }
            >
              {item}
            </button>
          ) : (
            <div key={line.name}>{item}</div>
          );
        })}
      </div>
      {hasValues ? (
        <div
          className="mo-plot"
          role="group"
          aria-label={metricNames[metric] + " by round"}
          onPointerLeave={() => pointAt(undefined)}
        >
          {[0, 25, 50, 75, 100].map((v) => (
            <div className="mo-gridline" key={v} style={{ bottom: v + "%" }} aria-hidden>
              <span>{v}%</span>
            </div>
          ))}
          <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden>
            {area && (
              <>
                <defs>
                  <linearGradient id={gradient} x1="0" x2="0" y1="0" y2="1">
                    <stop offset="0%" stopColor="#17956b" stopOpacity=".14" />
                    <stop offset="100%" stopColor="#17956b" stopOpacity=".008" />
                  </linearGradient>
                </defs>
                <path d={path(lines[0].values) + " L100 100 L0 100 Z"} fill={"url(#" + gradient + ")"} />
              </>
            )}
            {[...lines]
              .reverse()
              .map(
                (line) =>
                  !line.hidden && (
                    <path
                      key={line.name}
                      d={path(line.values)}
                      fill="none"
                      stroke={line.color}
                      strokeWidth={line.pattern ? 2.1 : 3}
                      strokeLinejoin="round"
                      strokeDasharray={line.pattern}
                      vectorEffect="non-scaling-stroke"
                    />
                  )
              )}
          </svg>
          <span className="mo-cursor" style={{ left: x(index, n) + "%" }} aria-hidden />
          {[...lines]
            .reverse()
            .map(
              (line) =>
                !line.hidden &&
                line.values.map(
                  (v, i) =>
                    v !== null && (
                      <i
                        key={line.name + "/" + i}
                        className={"mo-dot" + (i === index ? " active" : "")}
                        style={{ left: x(i, n) + "%", bottom: v + "%", color: line.color }}
                        aria-hidden
                      />
                    )
                )
            )}
          {points.map((p, i) => (
            <button
              key={p.round}
              className="mo-point"
              style={{
                left: (i === 0 ? 0 : x(i - 0.5, n)) + "%",
                width: (n === 1 ? 100 : (i === 0 || i === n - 1 ? 50 : 100) / (n - 1)) + "%",
              }}
              data-position={n === 1 ? "single" : i === 0 ? "start" : i === n - 1 ? "end" : "middle"}
              aria-label={[
                tick(p, i, points),
                p.name,
                ...lines
                  .filter((l) => !l.hidden)
                  .map((l) => l.name + " " + (l.values[i] === null ? "unknown" : percent(l.values[i]))),
              ].join(", ")}
              aria-pressed={selected === p}
              tabIndex={selected === p ? 0 : -1}
              onPointerMove={(e) => {
                if (e.pointerType === "mouse") pointAt(i);
              }}
              onKeyDown={(event) => {
                const to =
                  event.key === "ArrowLeft"
                    ? i - 1
                    : event.key === "ArrowRight"
                      ? i + 1
                      : event.key === "Home"
                        ? 0
                        : event.key === "End"
                          ? n - 1
                          : null;
                if (to === null) return;
                event.preventDefault();
                const next =
                  event.currentTarget.parentElement?.querySelectorAll<HTMLButtonElement>(".mo-point")[to];
                next?.focus();
              }}
              onFocus={() => {
                pointAt(undefined);
                pin(p.round);
              }}
              onClick={() => pin(p.round)}
            >
              {showFew(i, 7) && (
                <span className="mo-label" aria-hidden>
                  {tick(p, i, points)}
                </span>
              )}
              {showFew(i, 4) && (
                <span className="mo-label small" aria-hidden>
                  {tick(p, i, points)}
                </span>
              )}
            </button>
          ))}
        </div>
      ) : (
        <div className="mo-no-values">
          <h3>
            {metric === "recommended"
              ? "Review the answers to see recommendations"
              : "No verified citation rate yet"}
          </h3>
          <p className="sl-small">
            {metric === "recommended"
              ? "A round needs a verdict on every reply before its rate is shown."
              : "A complete set of source lists and a published page are required. Search-off replies stay unknown."}
          </p>
        </div>
      )}
      <div className="sl-between mo-point-info">
        <div className="sl-inline">
          <button
            className="sl-icon"
            aria-label="Previous data point"
            disabled={index === 0}
            onClick={() => pin(points[index - 1].round)}
          >
            <ChevronLeft size={16} />
          </button>
          <strong>{current.name}</strong>
          <button
            className="sl-icon"
            aria-label="Next data point"
            disabled={index === n - 1}
            onClick={() => pin(points[index + 1].round)}
          >
            <ChevronRight size={16} />
          </button>
        </div>
        <button className="sl-link" onClick={() => open(current.ids)}>
          {ungraded
            ? "Review " + ungraded + " ungraded"
            : "View " + current.ids.length + (current.ids.length === 1 ? " reply" : " replies")}{" "}
          <ArrowUpRight size={15} />
        </button>
      </div>
      <p className="sl-small">
        {metricNotes[metric]}{" "}
        {n === 1
          ? "Repeat these questions in another round to compare."
          : current.rates[metric] === null
            ? "This round has incomplete evidence."
            : "Changes use percentage points (pp) since the previous round."}
      </p>
    </section>
  );
}
