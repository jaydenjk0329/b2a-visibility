import { dateText } from "./model";

export const versions = {
  named_original: "Real name · Original",
  named_revision: "Real name · Revision",
  masked_original: "Stand-in · Original",
  masked_revision: "Stand-in · Revision",
};
export const effects = {
  wording_named: "Revision with the real name",
  wording_masked: "Revision with the stand-in",
  name_original: "Real name with the original",
  name_revision: "Real name with the revision",
  interaction: "Difference between revision gains",
};
export type Arm = keyof typeof versions;
export type Effect = keyof typeof effects;
export const arms = Object.keys(versions) as Arm[];
export const changes = Object.keys(effects) as Effect[];
export type Study = {
  id: string;
  created_at: string;
  version: number;
  engine: string;
  context: string;
  brand: string;
  alias: string;
  terms: string[];
  original: string[];
  revision: string;
  warnings: string[];
  blocks: {
    order: number[];
    target: number;
    arms: Arm[];
    rankings?: Record<Arm, number[]>;
    ranks?: Record<Arm, number>;
    recorded?: string;
  }[];
  summary: null | ({ means: Record<Arm, number> } & Record<Effect, number>);
};
export const signed = (n: number) => (n > 0 ? "+" + n : String(n).replace("-", "−"));
export function rankSummary(study: Study) {
  const result = study.summary;
  return [
    "NAME AND WORDING TEST · SUPPLIED OFFERS ONLY",
    [study.engine, study.context, dateText(study.created_at)].filter(Boolean).join(" · "),
    "Real name · " + study.brand + " · Stand-in · " + study.alias,
    countText(study),
    ...(result
      ? [
          "Mean ranks · First place is 1",
          ...arms.map((k) => versions[k] + " · " + result.means[k]),
          "Positions gained · Positive means the first condition ranked higher",
          ...changes.map((k) => effects[k] + " · " + signed(result[k])),
        ]
      : ["Incomplete rotation. No combined comparison."]),
    "A fictional name may carry associations. Product details can reveal a brand. This local preference task cannot establish a search ranking or market-wide effect.",
  ];
}
export function countText(study: Study) {
  const total = study.blocks.length;
  const done = study.blocks.filter((b) => b.rankings).length;
  return done + " of " + total + " orders completed · " + 4 * done + " rankings";
}
export function rankRecord(study: Study) {
  return [
    "\n" + rankSummary(study).join("\n"),
    "Extra terms masked · " + (study.terms.join(", ") || "None"),
    ...study.warnings,
    ...study.original.map((quote, i) => "Excerpt " + (i + 1) + " · " + quote),
    "Revision · " + study.revision,
    ...study.blocks.flatMap((b, i) => [
      "\nOrder " +
        (i + 1) +
        " · Excerpts " +
        b.order.map((n) => n + 1).join(", ") +
        " · Target option " +
        b.target,
      b.recorded ? dateText(b.recorded) : "Awaiting rankings",
      ...b.arms.map(
        (arm, k) =>
          "ABCD"[k] +
          " · " +
          versions[arm] +
          " · " +
          (b.rankings ? JSON.stringify(b.rankings[arm]) + " · Target rank " + b.ranks![arm] : "Pending")
      ),
    ]),
  ];
}
