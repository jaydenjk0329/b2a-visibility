import type { Batch, MonitorStatus, Run, Schedule, Trends } from "./monitor";
import type { Demand } from "./GeoDemand";
import type { Outcome } from "./outcomes";
import type { Trial } from "./trials";
import type { SearchSetting, Experiment, Organic, Round, SourceNote } from "./geo";
import { useEffect, useState } from "react";
import type { Research, Interpretation, TestPrompt, Plan, Metrics, Provider } from "./intelligence";

export const base = "/api/visibility";
export const auditPath = (id = "") => `${base}/audits${id ? "/" + encodeURIComponent(id) : ""}`;
export const reportLink = (id: string, section = "") => `#audit=${id}${section ? "&tab=" + section : ""}`;

export type Kind = "website" | "product" | "software" | "service";
export interface Brief {
  url: string;
  description: string;
  name: string;
  price: string;
  brand: string;
  category: string;
  kind: Kind | "auto";
  prompt: string;
  source_url: string;
  previous_id: string;
}
export const emptyBrief: Brief = {
  url: "",
  description: "",
  name: "",
  price: "",
  brand: "",
  category: "",
  kind: "auto",
  prompt: "",
  source_url: "",
  previous_id: "",
};
export type Status = "pass" | "partial" | "gap" | "unknown";
export type Group = "Discovery" | "Relevance" | "Trust";
export interface Check {
  hold?: string;
  coverage?: string;
  id: string;
  title: string;
  group: Group;
  status: Status;
  summary: string;
  action: string;
  how: string;
  evidence: string[];
  sources: string[];
}
export interface Source {
  title: string;
  publisher: string;
  url: string;
  note: string;
}
export interface Settings {
  sources: Record<string, Source>;
  web_search: boolean;
  providers: Provider[];
  monitor_daily_limit: number;
  revenue_currencies: string[];
  provider_models: Record<Provider, string>;
  shoppers: boolean;
}
export interface Answer {
  monitor_run?: string;
  identity_key?: string;
  matched_aliases?: string[];
  prompted_by?: string[];
  context?: string;
  search_setting?: SearchSetting;
  round_id?: string;
  organic?: Organic;
  experiment?: Experiment;
  trials?: Trial[];
  segment?: string;
  provider?: Provider | "import";
  primed_competitors?: string[];
  id: string;
  created_at: string;
  engine: string;
  mode: "web" | "import";
  prompt: string;
  brand: string;
  intent: "broad" | "specific" | "other";
  prompted: boolean;
  mentioned: boolean;
  cited: boolean | null;
  citation_incomplete?: boolean;
  destination?: "target" | "elsewhere" | "absent" | "unknown";
  page_links?: string[];
  competitors: Record<string, boolean>;
  text: string;
  parts: { text: string; ref: number | null }[];
  exposure?: {
    positions: number[];
    sentences: number;
    total_words: number;
    attributed_words: number;
    word_share: number;
    weighted_share: number;
  } | null;
  sources: {
    url: string;
    domain: string;
    title: string;
    declared?: boolean;
    group: "site" | "community" | "other";
  }[];
  queries: string[];
  review?: { verdict: Verdict; note: string; position?: number };
}
export type Verdict = "unreviewed" | "recommended" | "considered" | "against" | "absent" | "unclear";
export type Summary = Record<Status, number> & { score: number | null; assessed: number };
interface Snapshot {
  id: string;
  title: string;
  domain: string;
  url: string;
  kind: Kind;
  created_at: string | null;
  summary: Summary;
}
export interface Row extends Snapshot {
  monitor?: MonitorStatus;
  brand?: string;
  tracked?: number;
  rounds?: number;
  prompt: string;
  answers: number;
  completed: number;
}
export interface Report extends Snapshot {
  monitor?: Schedule;
  monitor_runs?: Run[];
  trends: Trends;
  revenue?: Batch[];
  outcomes?: Outcome[];
  demand?: Record<string, Demand>;
  rounds: Round[];
  coverage_version: string;
  publisher?: {
    id: string;
    title: string;
    action: string;
    state: "review" | "located" | "consider";
    excerpts: string[];
    links: { label: string; url: string }[];
  }[];
  identity?: { brand: string; aliases: string[]; domains: string[] };
  source_notes?: Record<string, SourceNote>;
  method?: number;
  suggestions?: { url: string; label: string; topic: string }[];
  research?: Research;
  interpretation?: Interpretation;
  benchmark?: Plan;
  question_flags?: string[];
  metrics: Metrics;
  suggested_questions: TestPrompt[];
  claims?: { kind: string; quote: string; reason: string }[];
  previous_live_id?: string;
  demo: boolean;
  brand: string;
  category: string;
  brief: Brief;
  data: Record<string, string>;
  feed?: FeedRow;
  feed_warnings?: { field: string; message: string }[];
  facts: {
    http: number | null;
    lang: string;
    initial: number | null;
    rendered: number | null;
    render_note: string;
    entities: string[];
    links: number;
  };
  warning: string;
  checks: Check[];
  completed: string[];
  answers: Answer[];
  questions: { topic: string; question: string; evidence: string }[];
  needs: { label: string; evidence: string; state: "found" | "missing" | "conflict" | "review" }[];
}
export type Update = (path: string, body?: unknown, method?: "POST" | "PUT" | "DELETE") => Promise<void>;
export const statuses: Record<Status, string> = {
  pass: "Passed",
  partial: "Partial",
  gap: "Gap",
  unknown: "Unchecked",
};
export const kinds = {
  auto: "Detect automatically",
  website: "Website",
  product: "Product",
  software: "Software",
  service: "Service",
};

export const dateText = (date: string | null) =>
  date
    ? new Date(date).toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        year: "numeric",
        hour: "numeric",
        minute: "2-digit",
      })
    : "Example";
export const message = (e: unknown) =>
  e instanceof Error ? e.message : "Something went wrong. Please try again.";
function detailMessage(detail: unknown) {
  if (typeof detail === "string") return detail;
  if (!Array.isArray(detail) || !detail[0]?.msg) return "Couldn’t complete this request. Please try again.";
  const { loc, msg } = detail[0];
  const field =
    typeof loc?.[2] === "number" && ["answers", "questions"].includes(loc?.[1])
      ? (loc[1] === "answers" ? "Answer " : "Question ") + (loc[2] + 1) + (loc[3] ? " · " + loc[3] : "")
      : loc?.[1]?.replace?.("_", " ");
  return (field ? field + " — " : "") + msg.replace(/^Value error, /, "");
}

export async function api<T>(
  url: string,
  options: { method?: string; body?: unknown; signal?: AbortSignal } = {}
): Promise<T> {
  const { method = "GET", signal, body } = options;
  let result: Response;
  try {
    result = await fetch(url, {
      method,
      signal,
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (e) {
    if (signal?.aborted) throw e;
    throw new Error("The workspace is offline. Check that the API is running and try again.");
  }
  if (result.status === 204) return undefined as T;
  const data = await result.json().catch(() => null);
  if (!result.ok) throw new Error(detailMessage(data?.detail));
  if (data === null)
    throw new Error("The workspace returned an unexpected response. Check the API connection.");
  return data as T;
}

export function useResource<T>(url: string | undefined) {
  const [state, set] = useState<{ url?: string; data?: T; error?: string }>({});
  const [version, bump] = useState(0);
  useEffect(() => {
    if (!url) return;
    const controller = new AbortController();
    set({ url });
    api<T>(url, { signal: controller.signal })
      .then((data) => {
        if (!controller.signal.aborted) set({ url, data });
      })
      .catch((e) => {
        if (!controller.signal.aborted) set({ url, error: message(e) });
      });
    return () => controller.abort();
  }, [url, version]);
  return { ...(state.url === url ? state : {}), retry: () => bump((x) => x + 1) };
}

export function download(file: string, value: string, type: string) {
  const url = URL.createObjectURL(new Blob([value], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = file.replace(/[^a-zA-Z0-9._-]+/g, "-");
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}

// A task's completion is separate from the immutable evidence and score.
export function priorities(report: Report) {
  const rank = (c: Check) =>
    c.hold ? -1 : c.status === "gap" ? (c.group === "Discovery" ? 0 : 1) : c.status === "partial" ? 2 : 3;
  return report.checks.filter((c) => c.status !== "pass" && c.action).sort((a, b) => rank(a) - rank(b));
}

export function comparison(current: Report, previous: Report) {
  const changes = current.checks
    .map((check) => ({ check, before: previous.checks.find((c) => c.id === check.id)?.status }))
    .filter((item) => item.before && item.before !== item.check.status);
  const comparable =
    current.method === previous.method &&
    current.kind === previous.kind &&
    current.brief.url === previous.brief.url &&
    !current.warning &&
    !previous.warning &&
    current.brief.prompt === previous.brief.prompt &&
    current.brief.source_url === previous.brief.source_url &&
    current.brief.brand === previous.brief.brand &&
    current.summary.score !== null &&
    previous.summary.score !== null &&
    current.checks.length === previous.checks.length &&
    current.checks.every((check) =>
      previous.checks.some(
        (c) => c.id === check.id && (c.status === "unknown") === (check.status === "unknown")
      )
    );
  const copyOnly = !!previous.url !== !!current.url;
  const shared = changes.filter(({ check }) => check.group === "Relevance" || check.id === "proof");
  function signals(r: Report) {
    const list: [string, boolean][] = r.questions.map((q) => [q.topic, !!q.evidence]);
    if (current.brief.prompt === previous.brief.prompt) {
      for (const n of r.needs) list.push([n.label, n.state === "found"]);
    }
    return new Map(list);
  }
  const before = signals(previous);
  const after = signals(current);
  const gained = [...after].filter(([k, hit]) => hit && before.get(k) === false).map(([k]) => k);
  const lost = [...before].filter(([k, hit]) => hit && after.get(k) === false).map(([k]) => k);
  return {
    changes: copyOnly ? shared : changes,
    gained,
    lost,
    copyOnly,
    delta: comparable ? current.summary.score! - previous.summary.score! : null,
  };
}

export type Stock = "in_stock" | "out_of_stock" | "pre_order" | "backorder" | "unknown";
export interface FeedRow {
  item_id: string;
  title: string;
  description: string;
  url: string;
  image_url: string;
  brand: string;
  seller_name: string;
  price: string;
  availability: Stock;
  gtin?: string;
  mpn?: string;
  target_countries: ["US"];
  store_country: "US";
  listing_has_variations: boolean;
  group_id?: string;
  variant_dict?: Record<string, string>;
  offer_id?: string;
  is_eligible_search?: boolean;
  sale_price?: string;
  shipping_price?: string;
  accepts_returns?: boolean;
  return_deadline_in_days?: number;
  return_policy?: string;
  condition?: "new" | "used" | "refurbished";
  material?: string;
  size?: string;
  color?: string;
  seller_url?: string;
  review_count?: number;
  star_rating?: string;
  product_category?: string;
}
