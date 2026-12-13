import type { GeoData } from "./geo";
import type { Answer, Check, Report } from "./model";

export type Role = "site" | "source" | "competitor";
export type Provider = "openai" | "perplexity" | "claude" | "gemini";
export const providerLabel: Record<Provider, string> = {
  openai: "OpenAI",
  perplexity: "Perplexity",
  claude: "Claude",
  gemini: "Gemini · search off",
};
export const providerKeys: Record<Provider, string> = {
  openai: "OPENAI_API_KEY",
  perplexity: "PERPLEXITY_API_KEY",
  claude: "ANTHROPIC_API_KEY",
  gemini: "GOOGLE_API_KEY",
};
export type Claim = { kind: string; quote: string; reason: string };
export type Targets = { site_pages: number; competitors: string[]; sources: string[] };
export interface PageReading {
  title: string;
  url: string;
  domain: string;
  role: Role;
  topic: string;
  error?: string;
  note?: string;
  index: string;
  index_status: Check["status"];
  blocked: string[];
  facts: Record<string, string>;
  coverage?: { state: string; label: string; quote: string; incentive: boolean };
  claims: Claim[];
  questions: Report["questions"];
  needs: Report["needs"];
  identity?: Check;
}
export interface Research {
  id: string;
  created_at: string;
  settings: Targets;
  pages: PageReading[];
  read: number;
  opportunities: { title: string; why: string; quote: string; role: Role; url: string }[];
}
export interface Finding {
  subject: string;
  verdict: "supported" | "conflict" | "conditional" | "unclear" | "tradeoff";
  reasoning: string;
  action: string;
  evidence: { title: string; role: Role | "page"; url: string; quote: string; excerpt?: string }[];
}
export interface Interpretation {
  created_at: string;
  model: string;
  findings: Finding[];
  omitted: number;
  questions: TestPrompt[];
}
export interface TestPrompt {
  prompt: string;
  intent: Answer["intent"];
  segment: string;
}
export interface Plan {
  brand: string;
  competitors: string[];
  questions: TestPrompt[];
}
// Unsaved edits stay in the browser. Saved plans get the server's assessment
// with the same name and site matching used when scoring a collected reply.
export function discoveryReason(
  report: Report,
  brand: string,
  peers: string[],
  { prompt, intent }: Pick<TestPrompt, "prompt" | "intent">
): string {
  if (intent === "other") return "Question type is Other";
  const rules = report.identity;
  const aliases = rules && rules.brand.toLowerCase() === brand.trim().toLowerCase() ? rules.aliases : [];
  function supplied(raw: string, site = false) {
    const value = raw.trim().replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    if (!value) return false;
    const word = "[\\p{L}\\p{N}_]";
    const start = site ? "(?:^|[^\\p{L}\\p{N}_-])" : "(?:^|[^\\p{L}\\p{N}_])";
    const end = site ? "(?![\\p{L}\\p{N}_-]|\\." + word + ")" : "(?!" + word + ")";
    return new RegExp(start + value + end, "iu").test(prompt);
  }
  const names = [brand, ...peers, ...aliases].map((n) => n.trim()).filter((n) => supplied(n));
  const sites = [report.domain, ...(rules?.domains ?? [])].filter((site) => supplied(site, true));
  const suppliedTerms = [...names, ...sites];
  return suppliedTerms.length ? "Names " + suppliedTerms.join(", ") : "";
}

export function questionReasons(report: Report, plan: Plan): string[] {
  return plan.questions.map(
    (q, i) => report.question_flags?.[i] ?? discoveryReason(report, plan.brand, plan.competitors, q)
  );
}

export interface Metrics {
  excluded: number;
  overlap?: {
    left: string;
    right: string;
    urls: { shared: number; unique: number };
    domains: { shared: number; unique: number };
  }[];
  groups: (GeoData & {
    provider: Provider | "import";
    mode: Answer["mode"];
    engine: string;
    brand: string;
    samples: number;
    mentions: number;
    names: { name: string; hits: number; share: number | null }[];
    domains: { domain: string; count: number }[];
    segments: {
      segment: string;
      intent: Answer["intent"];
      samples: number;
      mentions: number;
      competing: number;
      cited: number;
      known: number;
      graded: number;
      recommended: number;
    }[];
    misses: { answer_id: string; prompt: string; others: string[] }[];
  })[];
}
export function siteLabel(url: string) {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}
export function lines(text: string) {
  return [
    ...new Set(
      text
        .split(/\r?\n/)
        .map((s) => s.trim())
        .filter(Boolean)
    ),
  ];
}
