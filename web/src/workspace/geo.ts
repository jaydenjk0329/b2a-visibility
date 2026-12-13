import { trialSummary, type TrialOptions } from "./trials";
import { dateText, download, type Report, type Settings, type Update } from "./model";

export type SearchSetting = "on" | "off" | "unknown";
export type Round = {
  scheduled?: boolean;
  id: string;
  name: string;
  note: string;
  created_at: string | null;
};
export type Totals = {
  samples: number;
  mentions: number;
  known: number;
  cited: number;
  competing: number;
  unlinked: number;
  graded: number;
  recommended: number;
  against: number;
  inline: number;
  word_share: number | null;
  weighted_share: number | null;
};
export type Topic = Totals & {
  id: string;
  prompt: string;
  segment: string;
  intent: "specific" | "broad";
  answers: string[];
  rivals: { name: string; hits: number }[];
};
export type Host = { domain: string; answers: string[]; misses: number; questions: number };
export type SourceMix = {
  samples: number;
  linked: number;
  outside: number;
  labeled: number;
  roles: { role: "site" | keyof typeof roles; answers: string[] }[];
  next_url: string | null;
};
export type Destinations = {
  target: string[];
  elsewhere: string[];
  absent: string[];
  unknown: string[];
  known: number;
  other_pages: { url: string; answers: string[] }[];
};
export const pageGroups = {
  target: "Audited page linked",
  elsewhere: "Other official pages only",
  absent: "No official site linked",
  unknown: "Page link unknown",
};
export type GeoData = {
  destinations?: Destinations | null;
  source_mix: { all: SourceMix; competing: SourceMix };
  demand_scope: string;
  key: string;
  round_id: string;
  search_setting: SearchSetting;
  context: string;
  totals: Totals;
  questions: Topic[];
  hosts: Host[];
};
export type Group = Report["metrics"]["groups"][number];
export type Evidence = {
  id: string;
  url: string;
  role: "page" | "site" | "competitor" | "source";
  title: string;
  quote: string;
};
export const methods = {
  limitations: "Explain a limitation",
  comparison: "Compare a trade-off",
  evidence: "Add a measured result",
  source: "Link an original source",
  quote: "Quote an expert or test",
  clarity: "Make the answer clearer",
};
export type Experiment = {
  method: keyof typeof methods;
  proposal: string;
  evidence: Evidence[];
  warnings: string[];
  note: string;
  saved_at: string;
};
export type Opportunity = {
  trial_options?: TrialOptions;
  method: Experiment["method"];
  guidance: string;
  scope: "none" | "page" | "excerpts";
  needs: Report["needs"];
  evidence: Evidence[];
};
export type Organic = {
  recorded: string;
  market: string;
  urls: string[];
  url_ranks: number[];
  domain_ranks: number[];
  urls_union: number;
  domains_union: number;
  domains_shared: number;
  cited_only: string[];
};
export const roles = {
  unknown: "Unclassified",
  editorial: "Independent editorial",
  competitor: "Competitor",
  retailer: "Retailer or directory",
  sponsored: "Sponsored or affiliate",
  community: "Social or community",
  partner: "Partner or distributor",
};
export const sourceLabel = (role: "site" | keyof typeof roles) =>
  role === "site" ? "Your site" : roles[role];
export function sourceSummary(group: Group) {
  const { all, competing } = group.source_mix;
  const summary = [all, competing].map((mix, i) =>
    [
      i ? "Competitor only" : "All replies",
      fraction(mix.linked, mix.samples) + " with URLs",
      ...mix.roles.map((row) => sourceLabel(row.role) + " " + fraction(row.answers.length, mix.linked)),
    ].join(" · ")
  );
  const d = group.destinations;
  if (d) {
    summary.push(
      "Audited page links · " +
        (d.known ? fraction(d.target.length, d.known) + " known" : "Unknown") +
        " · Other official pages only " +
        d.elsewhere.length +
        " · No official site " +
        d.absent.length +
        " · Unknown " +
        d.unknown.length
    );
    summary.push(
      "Compared by normalized document URL. Fragments and common campaign tags are ignored. Redirects and page contents are unverified."
    );
  }
  return summary;
}
export type SourceNote = { role: keyof typeof roles; note: string };
export type GeoProps = {
  report: Report;
  previous?: Report;
  settings: Settings;
  update: Update;
  busy: boolean;
};
export const latestRound = (r: Report) =>
  [...r.rounds].reverse().find((round) => !round.scheduled) ?? r.rounds[0];
export const roundName = (r: Report, id?: string) =>
  r.rounds.find((x) => x.id === (id || "baseline"))?.name || "Baseline";
export const searchLabel = (s?: SearchSetting) =>
  s === "on" ? "Search on" : s === "off" ? "Search off" : "Search unspecified";
export function cohort(g: Group) {
  return [
    g.engine,
    g.mode === "web" ? g.provider + " API" : "Pasted",
    searchLabel(g.search_setting),
    g.context,
  ]
    .filter(Boolean)
    .join(" · ");
}
export const rate = (n: number, d: number) => (d ? Math.round((n * 100) / d) + "%" : "—");
export const fraction = (n: number, d: number) => (d ? n + "/" + d : "—");
export function issue(q: Topic) {
  if (q.against) return "Advised against";
  if (q.competing) return "Competitor only";
  if (q.unlinked) return "Missing site link";
  if (!q.mentions) return "Brand absent";
  if (q.graded < q.samples) return "Review reply";
  if (!q.known) return "Sources unknown";
  return q.recommended ? "Recommended" : "Mentioned";
}
export const indicators = (t: Totals) => [
  {
    name: "Brand mentions",
    value: t.mentions,
    total: t.samples,
    unit: "replies",
    description: "Named in the answer text",
  },
  {
    name: "Site citations",
    value: t.cited,
    total: t.known,
    unit: "known",
    description: "Links to your domain",
  },
  {
    name: "Recommended",
    value: t.recommended,
    total: t.graded,
    unit: "reviewed",
    description: "Marked by a reviewer",
  },
  {
    name: "Competitor only",
    value: t.competing,
    total: t.samples,
    unit: "replies",
    description: "A tracked rival appears without you",
  },
];
export function pairs(group: Group, prior: Group) {
  if (group.key !== prior.key) return [];
  const former = new Map(prior.questions.map((q) => [q.id, q]));
  return group.questions.flatMap((now) => {
    const before = former.get(now.id);
    return before ? [{ before, now }] : [];
  });
}
export function summarize(t: Totals) {
  return indicators(t)
    .map((m) => m.name + " " + fraction(m.value, m.total))
    .join(" · ");
}
export function exportGeo(
  report: Report,
  round: Round,
  group: Group,
  prior?: Group,
  priorName?: string,
  outcomes: string[] = []
) {
  const answers = new Map(report.answers.map((a) => [a.id, a]));
  const text = [
    "SHORTLIST   /   GENERATIVE ENGINE OPTIMIZATION",
    report.demo
      ? "Fictional example · No live model results"
      : "Observed answers · " + dateText(new Date().toISOString()),
    report.title + " · " + (report.url || "Unpublished draft"),
    round.name + " · " + dateText(round.created_at),
    round.note,
    cohort(group),
    "Tracked names · " + group.names.map((n) => n.name).join(", "),
    report.identity &&
      "Brand settings · " +
        [report.identity.brand, ...report.identity.aliases, ...report.identity.domains].join(" · "),
    "\nVISIBILITY",
    summarize(group.totals),
    "Known site links and reviewed recommendations have their own denominators. A dash indicates there are no eligible observations.",
    "Brand and competitor names count once per reply. Replies that name a tracked brand or site in the question and Other questions are excluded.",
    "Visibility describes these samples only. It cannot establish cause, market share, traffic or a ranking guarantee.",
    group.totals.inline
      ? "Only for " +
        group.totals.inline +
        " replies with attributable inline links · mean site word share " +
        group.totals.word_share +
        "% · position adjusted " +
        group.totals.weighted_share +
        "%"
      : "No attributable inline site links.",
    "\nBRAND PRESENCE",
    ...group.names.map((n) => n.name + " · " + fraction(n.hits, group.samples) + " replies"),
    ...(prior && group.key === prior.key
      ? [
          "\nMATCHED RETEST · " + priorName + " → " + round.name,
          "Rates give each exact question with data on both sides equal weight.",
          ...matchedRates(group, prior)
            .filter((m) => m.count)
            .map(
              (m) => m.name + " · " + m.before + "% → " + m.now + "% across " + m.count + " matched questions"
            ),
          ...pairs(group, prior).map(
            ({ before, now }) => now.prompt + "\nThen · " + summarize(before) + "\nNow · " + summarize(now)
          ),
        ]
      : []),
    "\nCITATIONS BY SOURCE TYPE",
    ...sourceSummary(group),
    "A type counts once per reply with a URL. One reply can include multiple types. Labels are project judgments.",
    "\nCITED DOMAINS",
    ...group.hosts.map(
      (h) => h.domain + " · " + h.answers.length + " replies · " + h.misses + " without " + group.brand
    ),
    ...group.questions.flatMap((q) => [
      "\n" + issue(q).toUpperCase() + "   /   " + [q.intent, q.segment].filter(Boolean).join(" · "),
      q.prompt,
      summarize(q),
      ...q.answers.flatMap((id) => {
        const a = answers.get(id)!;
        return [
          "\n" + dateText(a.created_at) + " · " + (a.review?.verdict || "unreviewed"),
          a.review?.position ? "Reviewed shortlist position · #" + a.review.position : undefined,
          a.review?.note,
          a.matched_aliases?.length ? "Also matched · " + a.matched_aliases.join(", ") : undefined,
          a.text,
          ...a.sources.map(
            (s) =>
              s.url +
              " · " +
              (s.group === "site"
                ? "Official site"
                : roles[
                    report.source_notes?.[s.url]?.role ?? (s.group === "community" ? "community" : "unknown")
                  ])
          ),
          a.destination && pageGroups[a.destination],
          ...a.queries.map((query) => "Reported search · " + query),
          a.exposure &&
            "Inline site links · sentence " +
              a.exposure.positions.join(", ") +
              " · " +
              a.exposure.weighted_share +
              "% adjusted",
          ...(a.organic
            ? [
                "Google organic · " + a.organic.recorded + " · " + a.organic.market,
                ...a.organic.urls.map(
                  (u, i) => i + 1 + ". " + u + (a.organic!.url_ranks.includes(i + 1) ? " · cited" : "")
                ),
              ]
            : []),
          ...(a.trials ?? []).flatMap(trialSummary),
          ...(a.experiment
            ? [
                "Proposed change · " + methods[a.experiment.method],
                a.experiment.proposal,
                a.experiment.note,
                ...a.experiment.evidence.map((e) => "“" + e.quote + "” · " + (e.url || "Draft")),
                ...a.experiment.warnings,
              ]
            : []),
        ];
      }),
    ]),
    ...(outcomes.length ? ["\nSITE OUTCOMES", ...outcomes] : []),
    "\nRETEST",
    "Verify facts, record what changed, and repeat the same buyer questions with the same model, search setting, context and tracked names.",
  ];
  download(
    "geo-" + report.id + "-" + round.id + ".txt",
    text.filter(Boolean).join("\n") + "\n",
    "text/plain;charset=utf-8"
  );
}

// Questions, not answer volume, determine weight in round comparisons. An
// unobserved side removes only that metric from a pair, never inserts zero.
export function matchedRates(group: Group, prior: Group) {
  const matched = pairs(group, prior);
  return indicators(group.totals)
    .slice(0, 3)
    .map(({ name }, i) => {
      const rates = matched.flatMap(({ before, now }) => {
        const a = indicators(before)[i],
          b = indicators(now)[i];
        return a.total && b.total ? [{ before: a.value / a.total, now: b.value / b.total }] : [];
      });
      const mean = (k: "before" | "now") =>
        rates.length ? Math.round((100 * rates.reduce((s, p) => s + p[k], 0)) / rates.length) : null;
      return {
        name,
        before: mean("before"),
        now: mean("now"),
        count: rates.length,
        gains: rates.filter((p) => p.now > p.before).length,
        losses: rates.filter((p) => p.now < p.before).length,
      };
    });
}
