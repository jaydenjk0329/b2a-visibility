import { ArrowRight, Download } from "lucide-react";
import { dateText, download, priorities, reportLink, type Report } from "./model";

type Item = { title: string; body: string; source?: string; tab?: "fit" | "feed" | "research" | "answers" };
type Part = { name: string; items: Item[]; reference?: boolean };

function brief(report: Report) {
  const sections: Part[] = [];
  function add(name: string, items: Item[], reference = false) {
    if (items.length) sections.push({ name, items, reference });
  }
  const tasks = priorities(report);
  add(
    "Check before publishing",
    tasks.filter((c) => c.hold).map((c) => ({ title: c.title, body: [c.hold, c.how].join(" ") }))
  );
  add(
    "Resolve the buyer’s questions",
    report.needs
      .filter((n) => n.state !== "found")
      .map((n) => ({
        title: n.label,
        body:
          (n.state === "conflict"
            ? "The current offer conflicts with this requirement. State the limit or direct the buyer to a qualifying option. "
            : n.state === "review"
              ? "Verify the selected option and any exclusions. "
              : "Confirm this detail before adding it. ") + n.evidence,
        tab: "fit",
      }))
  );
  add(
    "Compare with linked evidence",
    (report.research?.opportunities ?? []).map((o) => ({
      title: o.title,
      body: o.why + (o.quote ? " “" + o.quote + "”" : ""),
      source: o.url,
      tab: "research",
    }))
  );
  add(
    "Verify the AI review",
    (report.interpretation?.findings ?? []).map((f) => ({
      title: f.subject,
      body: [
        f.reasoning,
        f.action,
        ...f.evidence.map((e) => "“" + (e.excerpt || e.quote) + "” " + (e.url || "Draft")),
      ].join("\n"),
      tab: "research",
    }))
  );
  const misses = report.metrics.groups.flatMap((g) =>
    g.misses.map((m) => {
      const a = report.answers.find((a) => a.id === m.answer_id);
      return {
        title: m.prompt,
        body: `${g.engine} mentioned ${m.others.join(", ")} without ${g.brand}. Check which requirements and sources the answer used. Repeat the same question after publishing.`,
        source: a?.sources[0]?.url,
        tab: "answers" as const,
      };
    })
  );
  const reviewed = report.answers
    .filter((a) => a.review?.verdict === "against")
    .map((a) => ({
      title: a.prompt,
      body: `Your review marked ${a.engine} as advising against ${a.brand}. ${a.review?.note || "Verify the stated objection against the current offer."}`,
      source: a.sources[0]?.url,
      tab: "answers" as const,
    }));
  add(
    "Investigate missed recommendations",
    [...reviewed, ...misses]
      .filter((x, i, all) => i === all.findIndex((y) => y.title === x.title && y.body === x.body))
      .slice(0, 10)
  );
  add(
    "Reconcile the product feed",
    (report.feed_warnings || []).map((w) => ({ title: w.field, body: w.message, tab: "feed" }))
  );
  add(
    "Page checklist",
    tasks.map((c) => ({
      title: `[${report.completed.includes(c.id) ? "x" : " "}] ${c.action}`,
      body: [c.how, ...c.evidence.slice(0, 2)].join("\n"),
    })),
    true
  );
  const set =
    report.benchmark?.questions ?? report.suggested_questions.filter((q) => q.intent !== "other").slice(0, 3);
  add(
    report.benchmark ? "Repeat the saved questions" : "Suggested retests",
    set.map((q) => ({
      title: q.segment || q.intent,
      body: q.prompt,
      tab: "answers",
    })),
    true
  );
  return sections;
}

function downloadBrief(report: Report, sections: Part[]) {
  const content = [
    "REVISION BRIEF · " + report.title,
    report.demo ? "Fictional example" : dateText(report.created_at),
    report.url || "Unpublished draft",
    report.brief.prompt && "Buyer request · " + report.brief.prompt,
    "Confirm the exact version and eligibility before editing. Treat quotes and model observations as leads for verification.",
    ...sections.map(
      (s) =>
        s.name.toUpperCase() +
        "\n\n" +
        s.items.map((i) => [i.title, i.body, i.source].filter(Boolean).join("\n")).join("\n\n")
    ),
    "RECHECK\n\nRerun the public URL. Compare the same buyer request, model, tracked brands and questions. Changes in responses alone cannot establish why a product was selected.",
  ]
    .filter(Boolean)
    .join("\n\n");
  download("revision-" + report.id + ".txt", content + "\n", "text/plain;charset=utf-8");
}

export function BriefButton({ report }: { report: Report }) {
  return (
    <button type="button" className="sl-link" onClick={() => downloadBrief(report, brief(report))}>
      <Download size={15} />
      Download revision brief
    </button>
  );
}

export function RevisionGuide({ report, editing = false }: { report: Report; editing?: boolean }) {
  const parts = brief(report).filter((p) => !p.reference);
  if (!parts.length) return null;
  return (
    <details className="revision-guide">
      <summary>
        {editing ? "Show evidence while editing" : "Evidence to verify"} (
        {parts.reduce((n, p) => n + p.items.length, 0)})
      </summary>
      <p className="sl-small">
        Resolve conflicting facts before changing the copy. Confirm prices, restrictions and firsthand results
        with the owner.
      </p>
      {parts.map((part) => (
        <section key={part.name}>
          <h3>{part.name}</h3>
          {part.items.map((item, i) => (
            <div key={i}>
              <strong>{item.title}</strong>
              <p>{item.body}</p>
              <div className="sl-actions">
                {item.source && !report.demo && (
                  <a className="sl-link" href={item.source} rel="noopener noreferrer" target="_blank">
                    Check source
                  </a>
                )}
                {item.tab && !editing && (
                  <a className="sl-link" href={reportLink(report.id, item.tab)}>
                    View {item.tab === "fit" ? "buyer fit" : item.tab}
                    <ArrowRight size={14} />
                  </a>
                )}
              </div>
            </div>
          ))}
        </section>
      ))}
    </details>
  );
}
