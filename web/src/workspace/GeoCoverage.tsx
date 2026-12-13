import { useState } from "react";
import { ArrowRight, ArrowUpRight, BookOpenCheck, ChevronRight, Download } from "lucide-react";
import { auditPath, download, reportLink, useResource, type Report } from "./model";
import type { Evidence, Group } from "./geo";
import type { Seed } from "./Benchmark";
import { CopyButton, Loading, Notice } from "./UI";

const state = {
  conflict: "Offer conflict",
  terms: "Check conditions",
  gap: "Topic gap",
  wording: "Check wording",
  evidence: "Evidence found",
  unknown: "Check manually",
};
const signal = { located: "Cue found", consider: "Consider", review: "Review" };
type Review = {
  prompt: string;
  intent?: "specific" | "broad";
  segment?: string;
  answers?: string[];
  state: keyof typeof state;
  action: string;
  original: boolean;
  needs: Report["needs"];
  topics: { topic: string; evidence: string }[];
  excerpts: Evidence[];
};
type Data = { planned: Review[]; observed: Review[]; omitted: number };
type Mode = "planned" | "observed" | "editorial";
const needs = {
  found: "Matched",
  missing: "No exact match",
  conflict: "Conflict",
  review: "Check conditions",
};
const labels = { planned: "Buyer questions", observed: "Reported searches", editorial: "Page evidence" };
function save(data: Data, report: Report, group?: Group) {
  const text = [
    "SHORTLIST   /   PAGE EVIDENCE",
    report.title,
    report.url || "Unpublished draft",
    report.demo
      ? "Fictional example"
      : "Check the original passages. These cues are independent of measured visibility and the readiness score.",
    "Buyer questions are planned tests. Reported searches are limited to queries supplied with eligible replies in the selected group.",
    ...(["planned", "observed"] as const).flatMap((section) => [
      "\n" +
        labels[section].toUpperCase() +
        (section === "observed" && group ? " · " + group.engine + " · " + group.context : ""),
      ...data[section].flatMap((q) => [
        "\n" + q.prompt,
        state[q.state] + " · " + q.action,
        ...q.needs.map((n) => n.label + " · " + n.state + " · " + n.evidence),
        ...q.topics.map((t) => t.topic + " · " + (t.evidence || "Check this topic manually.")),
        ...q.excerpts.map((e) => e.quote + " · " + (e.url || "Draft")),
      ]),
    ]),
    data.omitted ? data.omitted + " additional searches not displayed." : "",
    "\nEDITORIAL OBSERVATIONS",
    ...(report.publisher ?? []).flatMap((s) => [
      "\n" + s.title + " · " + signal[s.state],
      s.action,
      ...s.excerpts,
      ...s.links.map((l) => l.url),
    ]),
  ];
  download(
    "page-evidence-" + report.id + ".txt",
    text.filter(Boolean).join("\n") + "\n",
    "text/plain;charset=utf-8"
  );
}

function Editorial({ report }: { report: Report }) {
  return (
    <div className="geo-editorial">
      <p className="sl-small">
        Use the questions that fit this page. A byline can matter for a review while a shop may need a clear
        seller. These cues don’t establish credibility or affect the score.
      </p>
      {report.publisher?.length ? (
        report.publisher.map((s) => (
          <details key={s.id}>
            <summary>
              <span>{s.title}</span>
              <span className="geo-tag" data-tone={s.state === "review" ? "alert" : "neutral"}>
                {signal[s.state]}
              </span>
            </summary>
            <p>{s.action}</p>
            {s.excerpts.map((text, i) => (
              <blockquote key={i}>{text}</blockquote>
            ))}
            {s.links.map((l) =>
              report.demo ? (
                <p key={l.url}>{l.label}</p>
              ) : (
                <a
                  className="sl-link"
                  key={l.url + l.label}
                  href={l.url}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  {l.label} <ArrowUpRight size={13} />
                </a>
              )
            )}
            {!s.excerpts.length && !s.links.length && (
              <p className="sl-small">No matching cues in this snapshot. Check manually if relevant.</p>
            )}
          </details>
        ))
      ) : (
        <p>No editorial observations saved. Run a new audit with readable English copy.</p>
      )}
    </div>
  );
}

type Props = {
  report: Report;
  group?: Group;
  active: boolean;
  test: (a: Seed) => void;
  open: (ids: string[]) => void;
};
function Item({ review: q, report, active, test, open }: Props & { review: Review }) {
  const plan = report.benchmark;
  return (
    <div className="geo-coverage-item">
      <div className="sl-between">
        <span
          className="geo-tag"
          data-tone={
            q.state === "conflict" || q.state === "terms"
              ? "alert"
              : q.state === "evidence"
                ? "good"
                : "neutral"
          }
        >
          {state[q.state]}
        </span>
        <CopyButton value={q.prompt} label={q.answers ? "Copy search" : "Copy prompt"} />
      </div>
      <h3>{q.prompt}</h3>
      <p>{q.action}</p>
      {q.excerpts.map((p) => (
        <blockquote key={p.id}>
          {p.quote}
          <footer>
            {p.role === "page" ? "Audited copy" : "Related page"} ·{" "}
            {p.url && !report.demo ? (
              <a href={p.url} rel="noopener noreferrer" target="_blank">
                {p.title} <ArrowUpRight size={12} />
              </a>
            ) : (
              p.title
            )}
          </footer>
        </blockquote>
      ))}
      {(q.needs.length > 0 || q.topics.length > 0) && (
        <details>
          <summary>See wording and topic checks</summary>
          <p className="sl-small">
            {q.original
              ? "Buyer requirements from the original audit."
              : "Wording checks use saved excerpts and offer data. Other wording may appear on the full page."}{" "}
            A topic cue alone cannot verify a specific claim.
          </p>
          {q.needs.map((n, i) => (
            <div className="geo-need" key={i}>
              <strong>
                {n.label} · {needs[n.state]}
              </strong>
              <p>{n.evidence}</p>
            </div>
          ))}
          {q.topics.map((t) => (
            <div className="geo-need" key={t.topic}>
              <strong>{t.topic} · Topic cue</strong>
              <p>{t.evidence || "No cue found in the page audit."}</p>
            </div>
          ))}
        </details>
      )}
      <div className="sl-actions">
        {q.answers ? (
          <button className="sl-link" onClick={() => open(q.answers!)}>
            See associated replies <ArrowRight size={15} />
          </button>
        ) : (
          active &&
          !report.demo && (
            <button
              className="sl-link"
              onClick={() =>
                test({
                  prompt: q.prompt,
                  segment: q.segment ?? "",
                  intent: q.intent ?? "specific",
                  brand: plan?.brand ?? report.brand,
                  competitors: plan?.competitors ?? [],
                })
              }
            >
              Test this question <ArrowRight size={15} />
            </button>
          )
        )}
        <a className="sl-link" href={reportLink(report.id, "research")}>
          Inspect supporting pages
        </a>
      </div>
    </div>
  );
}

export function GeoCoverage(props: Props) {
  const { report, group } = props;
  const [mode, view] = useState<Mode>("planned");
  const [selection, pick] = useState(0);
  const { data, error, retry } = useResource<Data>(
    auditPath(report.id) +
      "/coverage?" +
      new URLSearchParams({
        v: report.coverage_version,
        ...(group ? { group: group.key, round_id: group.round_id } : {}),
      })
  );
  if (error)
    return (
      <Notice error>
        {error}{" "}
        <button className="sl-link" onClick={retry}>
          Retry evidence check
        </button>
      </Notice>
    );
  if (!data) return <Loading>Checking the page against your questions…</Loading>;
  const items = mode === "editorial" ? [] : data[mode];
  const row = items[selection] ?? items[0];
  return (
    <section className="sl-card sl-stack geo-coverage">
      <div className="sl-between">
        <div className="sl-inline geo-card-title">
          <BookOpenCheck size={19} />
          <h3>What can your page answer?</h3>
        </div>
        <button className="sl-link" onClick={() => save(data, report, group)}>
          <Download size={15} />
          Export evidence
        </button>
      </div>
      <div className="sl-switch" role="group" aria-label="Page evidence view">
        {(["planned", "observed", "editorial"] as const).map((name) => (
          <button
            key={name}
            aria-pressed={mode === name}
            onClick={() => {
              view(name);
              pick(0);
            }}
          >
            {labels[name]}
          </button>
        ))}
      </div>
      {mode === "editorial" ? (
        <Editorial report={report} />
      ) : (
        <>
          <p className="sl-small">
            {mode === "planned"
              ? "These are planned buyer tests. Compare the wording with excerpts from the audited page and supporting pages."
              : "Only searches included with this model’s replies are shown. Search systems can run other queries that aren’t reported here."}{" "}
            {mode === "observed" &&
              data.omitted > 0 &&
              "Showing the 20 most frequent. " + data.omitted + " more were omitted."}
          </p>
          {row ? (
            <div className="geo-coverage-grid">
              <div role="group" aria-label="Choose a question or search" className="geo-coverage-list">
                {items.map((q, i) => (
                  <button key={q.prompt} aria-pressed={q === row} onClick={() => pick(i)}>
                    <span>
                      <strong>{q.segment || q.prompt}</strong>
                      <span>
                        {q.answers
                          ? q.answers.length + " " + (q.answers.length === 1 ? "reply" : "replies") + " · "
                          : ""}
                        {state[q.state]}
                      </span>
                    </span>
                    <ChevronRight size={15} />
                  </button>
                ))}
              </div>
              <Item key={row.prompt} {...props} review={row} />
            </div>
          ) : (
            <p>
              {mode === "planned"
                ? "Save a broad or specific buyer question to see its page evidence."
                : "No reported searches for this group. You can include the exact searches shown by an assistant when pasting a reply."}
            </p>
          )}
        </>
      )}
    </section>
  );
}

export function TopicEvidence({
  report,
  id,
  active,
  test,
}: {
  report: Report;
  id: string;
  active: boolean;
  test: (a: Seed) => void;
}) {
  const item = useResource<Review>(auditPath(report.id) + "/outcomes/" + id + "/topic");
  if (item.error)
    return (
      <Notice error>
        {item.error}{" "}
        <button className="sl-link" onClick={item.retry}>
          Try again
        </button>
      </Notice>
    );
  if (!item.data) return <Loading>Checking the page for this topic…</Loading>;
  return <Item review={item.data} report={report} active={active} test={test} open={() => {}} />;
}
