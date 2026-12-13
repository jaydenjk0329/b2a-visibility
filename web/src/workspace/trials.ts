import { rankSummary, rankRecord, type Study } from "./rankings";
import { dateText, download, type Answer } from "./model";
import type { Evidence, Experiment } from "./geo";

export type TrialOptions = { version: string; originals: Evidence[]; controls: Evidence[] };
type Outcome = { text: string; cited: boolean | null; exposure: Answer["exposure"]; reason: string };
export const dimensions = {
  relevance: ["Relevance", "Which answer uses the target to address the buyer’s actual question?"],
  influence: ["Influence", "Which answer relies more on the target when drawing its conclusion?"],
  uniqueness: ["Distinctive facts", "Where does the target add a fact the other sources lack?"],
  prominence: ["Prominence", "Where is the target easier to notice?"],
  contribution: ["Contribution", "Where does the target support more of the useful answer?"],
  follow_up: ["Interest in reading more", "Which answer makes you more likely to open the target?"],
  diversity: ["Range of details", "Which answer uses more different facts from the target?"],
} as const;

export type Rating = keyof typeof dimensions;
export type Run = {
  id: string;
  created_at: string;
  engine: string;
  context: string;
  note: string;
  revision: "a" | "b";
  ratings: Partial<Record<Rating, "a" | "b" | "tie">>;
  original: Outcome;
  revised: Outcome;
};
export type Trial = {
  id: string;
  created_at: string;
  version: string;
  target: number;
  proposal: string;
  question: string;
  method: Experiment["method"];
  warnings: string[];
  documents: {
    role: "page" | "source" | "competitor" | "pasted";
    quote: string;
    url: string;
    title: string;
  }[];
  runs: Run[];
  rankings?: Study[];
  order: number;
};
export type Prompts = { token: string; a: string; b: string };

export const measure = (outcome: Outcome) =>
  outcome.exposure
    ? [
        outcome.cited ? "Cited" : "No target citation",
        outcome.exposure.word_share + "% linked words",
        outcome.exposure.weighted_share + "% position adjusted",
      ].join(" · ")
    : "Unmeasured · " + outcome.reason;
export const choice = (run: Run, rating: Rating) => {
  const value = run.ratings[rating];
  return !value ? "Unrated" : value === "tie" ? "Tie" : run.revision === value ? "Revision" : "Original";
};
export function grouped(runs: Run[]) {
  const buckets = new Map<string, Run[]>();
  for (const run of runs) {
    const key = JSON.stringify([run.engine, run.context]);
    if (!buckets.has(key)) buckets.set(key, []);
    buckets.get(key)!.push(run);
  }
  return [...buckets.values()].map((rows) => {
    const both = rows.filter((run) => run.original.exposure && run.revised.exposure);
    const average = (arm: "original" | "revised", key: "word_share" | "weighted_share") =>
      both.length
        ? Math.round((both.reduce((s, r) => s + r[arm].exposure![key], 0) / both.length) * 10) / 10 + "%"
        : "—";
    const count = (arm: "original" | "revised") =>
      both.length ? both.filter((r) => r[arm].cited).length + "/" + both.length : "—";
    return {
      label: [rows[0].engine, rows[0].context].filter(Boolean).join(" · "),
      eligible: both.length,
      total: rows.length,
      original: [count("original"), average("original", "word_share"), average("original", "weighted_share")],
      revised: [count("revised"), average("revised", "word_share"), average("revised", "weighted_share")],
    };
  });
}

export function trialSummary(trial: Trial) {
  return [
    "FIXED SOURCES · SUPPLIED EXCERPTS ONLY",
    "No live search or discovery measurement. This comparison is excluded from all discovery rates.",
    trial.question,
    "Target [" + trial.target + "] · " + trial.documents[trial.target - 1].quote,
    "Proposed edit · " + trial.proposal,
    ...trial.warnings,
    ...(trial.rankings ?? []).flatMap(rankSummary),
    ...grouped(trial.runs).flatMap((g) => [
      g.label + " · " + g.eligible + " of " + g.total + " complete pairs",
      "Target cited · Mean linked word share · Mean position-adjusted share",
      "Original · " + g.original.join(" · "),
      "Revision · " + g.revised.join(" · "),
    ]),
  ];
}
export function exportTest(trial: Trial, demo: boolean) {
  const body = [
    "SHORTLIST   /   PAGE COPY TEST",
    demo ? "Fictional example" : "Recorded by the reviewer",
    dateText(trial.created_at),
    ...trialSummary(trial),
    "\nDOCUMENTS · ORIGINAL ORDER",
    ...trial.documents.map(
      (s, i) =>
        "[" +
        (i + 1) +
        "] " +
        s.role +
        " · " +
        (s.url || "Unpublished draft") +
        "\n" +
        s.title +
        "\n" +
        s.quote
    ),
    ...trial.runs.flatMap((run) => [
      "\nPAIR · " + run.engine + " · " + dateText(run.created_at),
      run.context,
      "Revision was prompt " + run.revision.toUpperCase(),
      "Original · " + measure(run.original),
      run.original.text,
      "Revision · " + measure(run.revised),
      run.revised.text,
      ...(Object.keys(run.ratings) as Rating[]).map((key) => dimensions[key][0] + " · " + choice(run, key)),
      run.note,
    ]),
    ...(trial.rankings ?? []).flatMap(rankRecord),
    "\nCheck citation placement and factual support by hand. Results cannot establish search visibility, cause, clicks or sales.",
  ];
  download(
    "copy-test-" + trial.id + ".txt",
    body.filter(Boolean).join("\n") + "\n",
    "text/plain;charset=utf-8"
  );
}
