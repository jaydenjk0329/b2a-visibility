import { download } from "./model";
import type { Provider } from "./intelligence";
import type { SearchSetting } from "./geo";

export type ScheduleDraft = {
  providers: Provider[];
  questions: number[];
  time: string;
  zone: string;
  days: number;
  first: "next" | "now";
};
type Limits = { daily: number; max_requests: number; models: Partial<Record<Provider, string>> };
export type ScheduleReview = Limits & {
  preview: string;
  reviewed_at: string;
  first_at: string;
  last_at: string;
  workspace_limit: number;
  prompts: string[];
};
export type Schedule = Limits & {
  id: string;
  state: "active" | "paused" | "finished";
  reason: string;
  draft: ScheduleDraft;
  approved_at: string;
  updated_at: string;
  upcoming: string[];
  attempted: number;
  skipped: number;
};
export type MonitorStatus = {
  unread?: number;
  state: Schedule["state"];
  running: boolean;
  next: string | null;
  changed: string;
  reason: string;
};
export type Run = {
  id: string;
  schedule: string;
  scheduled_at: string;
  started_at: string;
  updated_at: string;
  name: string;
  expected: number;
  attempted: number;
  saved: number;
  failures: Record<string, string>;
  status: "running" | "complete" | "partial" | "stopped" | "failed" | "interrupted";
};
export const metricNames = {
  mentions: "Mentions",
  site: "Site citations",
  page: "Page citations",
  recommended: "Recommendations",
  competing: "Competitor only",
};
export type Metric = keyof typeof metricNames;
export type Point = {
  round: string;
  name: string;
  at: string | null;
  local_date?: string | null;
  rates: Record<Metric, number | null> & { peers: Record<string, number> };
  ids: string[];
  complete: boolean;
  graded: number;
};
export type Issue = {
  id: string;
  round: string;
  priority: number;
  title: string;
  action: string;
  page_fix?: { action: string; quote: string } | null;
  changes: { name: string; before: number; after: number; unit?: "position" }[];
  prompt: string;
  segment: string;
  ids: string[];
  prior: string[];
  alert: boolean;
  read: boolean;
  rivals: string[];
  planned: boolean;
};
export type Citation = {
  url: string;
  domain: string;
  official: boolean;
  state: "lost" | "new" | "kept" | "first" | "unknown" | "earlier";
  counts: (number | null)[];
  ids: string[][];
};
export type Series = {
  id: string;
  brand: string;
  engine: string;
  context: string;
  provider: Provider | "import";
  search: SearchSetting;
  scheduled: boolean;
  questions: number;
  peers: string[];
  points: Point[];
  actions: Issue[];
  alerts: Issue[];
  citations: Citation[];
  positions: { id: string; prompt: string; segment: string; positions: (number | null)[]; ids: string[][] }[];
  unread: number;
};
export type Trends = { series: Series[]; unread: number; excluded_runs: number };
export type Amounts = { orders: number; gross: number; refunds: number; net: number };
export type Period = Amounts & {
  start: string;
  end: string;
  currency: string;
  daily: (Amounts & { date: string; provider: string })[];
};
export type Batch = Period & { id: string; created_at: string };
export type ImportReview = {
  row: Period;
  previous: Batch | null;
  skipped: Record<string, number>;
  preview: string;
};
export const rankLabel = (value: number | null) => (value === null ? "—" : "#" + Number(value.toFixed(1)));
export const percent = (value: number | null) => (value === null ? "—" : Number(value.toFixed(1)) + "%");
export const last = <T>(list: T[]) => list[list.length - 1];
export const dayText = (p: Point) =>
  p.local_date || p.at
    ? new Date(p.local_date ? p.local_date + "T00:00:00Z" : p.at!).toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
        timeZone: p.local_date ? "UTC" : undefined,
      })
    : p.name;
export function stamp(value: string, zone?: string) {
  function format(timeZone?: string) {
    return new Date(value).toLocaleString("en-US", {
      month: "short",
      day: "numeric",
      year: "numeric",
      hour: "numeric",
      minute: "2-digit",
      timeZone,
      timeZoneName: "short",
    });
  }
  // Some browsers lack a server-supported IANA zone. Keep the UTC instant legible.
  try {
    return format(zone);
  } catch {
    return format("UTC");
  }
}

export function csv(name: string, rows: (string | number | null)[][]) {
  function escape(value: string | number | null) {
    let text = String(value ?? "");
    if (typeof value === "string" && /^[\s\u200B-\u200F]*[=@+\-]/.test(text)) text = "'" + text;
    return '"' + text.replace(/"/g, '""') + '"';
  }
  download(
    name + ".csv",
    "\uFEFF" + rows.map((row) => row.map(escape).join(",")).join("\r\n") + "\r\n",
    "text/csv;charset=utf-8"
  );
}

export function exportTrends(series: Series, demo: boolean) {
  const metrics = Object.keys(metricNames) as Metric[];
  csv("shortlist-trends-" + series.id, [
    [
      "Record",
      "Brand",
      "Engine",
      "Provider",
      "Search",
      "Context",
      "Collection",
      "Round",
      "Date",
      "Questions",
      "Answers",
      "Reviewed",
      ...metrics.map((k) => metricNames[k] + " (%)"),
      ...series.peers.map((name) => name + " mentions (%)"),
    ],
    ...series.points.map((p) => [
      demo ? "Fictional" : "Observed",
      series.brand,
      series.engine,
      series.provider,
      series.search,
      series.context,
      series.scheduled ? "Daily" : "Manual",
      p.name,
      p.at,
      series.questions,
      p.ids.length,
      p.graded,
      ...metrics.map((k) => p.rates[k]),
      ...series.peers.map((name) => p.rates.peers[name]),
    ]),
  ]);
}
export function exportCitations(series: Series, demo: boolean) {
  csv("shortlist-citations-" + series.id, [
    ["Record", "Brand", "Engine", "URL", "Official", "Latest status", ...series.points.map((p) => p.name)],
    ...series.citations.map((c) => [
      demo ? "Fictional" : "Observed",
      series.brand,
      series.engine,
      c.url,
      c.official ? "Yes" : "No",
      c.state,
      ...c.counts,
    ]),
  ]);
}
