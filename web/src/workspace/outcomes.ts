import { download, type Report } from "./model";

export const kinds = {
  google_ai: "Google Search · AI features",
  google_web: "Google Search · Web report",
  referral: "Referral sessions",
  topic: "Search Console · Query group",
};
export const bands = ["0–20%", "20–40%", "40–60%", "60–80%", "80–100%"];
export type Kind = keyof typeof kinds;
export type Entry = {
  kind: Kind;
  start: string;
  end: string;
  context: string;
  source?: string;
  goal?: string;
  topic?: string;
  band?: string;
  clicks?: number | null;
  impressions?: number | null;
  sessions?: number | null;
  converted?: number | null;
  table?: string;
};
type Row = Omit<Required<Entry>, "table"> & {
  series: string;
  target: string;
  days: number;
  method: "manual" | "table";
};
export type Outcome = Row & { created_at: string; id: string; notes: string[] };
export type Preview = { row: Row; skipped: number; notes: string[]; preview: string };

const fmt = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });
const dateFmt = new Intl.DateTimeFormat("en-US", {
  timeZone: "UTC",
  month: "short",
  day: "numeric",
  year: "numeric",
});
export const period = (row: Row) =>
  [...new Set([row.start, row.end])].map((s) => dateFmt.format(new Date(s + "T00:00:00Z"))).join(" – ");
export const caption = (row: Row) =>
  [kinds[row.kind], row.topic || row.source, row.goal, row.context].filter(Boolean).join(" · ");
export const columns = {
  google_ai: ["Page", "Clicks", "Impressions"],
  google_web: ["Page", "Clicks", "Impressions"],
  topic: ["Query group", "Impressions", "Impression share"],
  referral: ["Page", "Source", "Sessions", "Converted sessions"],
};
export function rollups(report: Report, previous: Report | undefined, row: Outcome) {
  const prior = previous?.url === report.url ? (previous?.outcomes ?? []) : [];
  const seen = new Set<string>();
  return [...(report.outcomes ?? []), ...prior]
    .filter((other) => {
      if (
        other.series !== row.series ||
        other.days !== row.days ||
        other.end >= row.start ||
        seen.has(other.end)
      )
        return false;
      seen.add(other.end);
      return true;
    })
    .sort((a, b) => b.end.localeCompare(a.end));
}
export type Measure = { name: string; value: number | string | null; unit?: "%" };
const rate = (a: number | null, b: number | null) => (a != null && b ? (100 * a) / b : null);
export function measures(r: Row): Measure[] {
  if (r.kind === "referral")
    return [
      { name: "Sessions", value: r.sessions },
      { name: "Converted sessions", value: r.converted },
      { name: "Conversion rate", value: rate(r.converted, r.sessions), unit: "%" },
    ];
  if (r.kind === "topic")
    return [
      { name: "Group impressions", value: r.impressions },
      { name: "Reported share", value: r.band || null },
    ];
  return [
    { name: "Impressions", value: r.impressions },
    { name: "Clicks", value: r.clicks },
    { name: "Click-through rate", value: rate(r.clicks, r.impressions), unit: "%" },
  ];
}
export function formatMeasure(item: Measure) {
  if (typeof item.value !== "number") return item.value || "—";
  if (item.unit && item.value > 0 && item.value < 0.005) return "<0.01%";
  return fmt.format(item.value) + (item.unit || "");
}

export function outcomeSummary(report: Report) {
  if (!report.outcomes?.length) return [];
  const label = report.demo ? "Fictional figures" : "Owner-supplied totals";
  return [
    label +
      " for this audit across all dates. These totals stay separate from assistant samples. Reports can overlap. A dash means unknown.",
    ...report.outcomes.map((row) =>
      [
        caption(row),
        period(row),
        row.kind === "topic" ? "Domain property " + row.target : "Page " + row.target,
        row.method === "table" ? "File import" : "Manual entry",
        ...measures(row).map((m) => m.name + " " + formatMeasure(m)),
        ...row.notes,
      ].join(" · ")
    ),
  ];
}
export function movement(now: Measure, before: Measure) {
  if (typeof now.value !== "number" || typeof before.value !== "number") return "";
  const diff = now.value - before.value;
  if (diff === 0) return "No change";
  if (Math.abs(diff) < 0.005) return "Less than 0.01 point change";
  return (diff > 0 ? "+" : "−") + fmt.format(Math.abs(diff)) + (now.unit ? " pp" : "");
}
export function exportSheet(report: Report) {
  const fields = [
    "kind",
    "target",
    "start",
    "end",
    "context",
    "source",
    "goal",
    "topic",
    "band",
    "impressions",
    "clicks",
    "sessions",
    "converted",
    "method",
    "created_at",
  ] as const;
  function cell(v: unknown) {
    const data = String(v ?? "");
    return '"' + (/^[\s\u0000-\u001f]*[=@+-]/.test(data) ? "'" : "") + data.replace(/"/g, '""') + '"';
  }
  const rows = (report.outcomes ?? []).map((r) => [
    ...fields.map((k) => r[k]),
    report.demo ? "Fictional" : "Owner supplied",
  ]);
  download(
    "site-outcomes-" + report.id + ".csv",
    "\ufeff" + [[...fields, "provenance"], ...rows].map((r) => r.map(cell).join(",")).join("\r\n") + "\r\n",
    "text/csv;charset=utf-8"
  );
}
