import { useState, type FormEvent } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  ChevronDown,
  FileSearch,
  Globe2,
  LoaderCircle,
  Plus,
  ScanSearch,
  SlidersHorizontal,
  Sparkles,
} from "lucide-react";
import { dateText, message, reportLink, type Report, type Settings, type Status, type Update } from "./model";
import { lines, siteLabel, type PageReading, type Role, type Targets } from "./intelligence";
import { AddAnswer } from "./Answers";
import { CopyButton, Modal, Notice, SourceLinks, StatusPill } from "./UI";

type Props = { report: Report; settings: Settings; previous?: Report; busy: boolean; update: Update };
const labels: Record<Role, string> = {
  site: "Linked page",
  competitor: "Competing offer",
  source: "Outside source",
};
const states = { found: "Matched", conflict: "Conflict", review: "Check terms", missing: "Missing" };
const statusColors: Record<keyof typeof states, Status> = {
  found: "pass",
  conflict: "gap",
  review: "partial",
  missing: "unknown",
};

function Reference({ url, title, demo }: { url: string; title?: string; demo?: boolean }) {
  const label = title || siteLabel(url);
  return demo ? (
    <span>{label}</span>
  ) : (
    <a className="sl-link" href={url} title={url} rel="noopener noreferrer" target="_blank">
      {label} <ArrowUpRight size={14} />
    </a>
  );
}

export function Setup({
  report,
  previous,
  update,
  busy,
  close,
  seed,
}: Props & { close?: () => void; seed?: { url: string; role: "competitor" | "source" } }) {
  const last = report.research?.settings ?? previous?.research?.settings;
  const [count, setCount] = useState(report.url ? (last?.site_pages ?? (seed ? 0 : 5)) : 0);
  const initial = (role: "competitor" | "source", list: string[]) =>
    [...(seed?.role === role ? [seed.url] : []), ...list.filter((url) => url !== seed?.url)].join("\n");
  const [peers, setPeers] = useState(initial("competitor", last?.competitors || []));
  const [sources, setSources] = useState(
    initial("source", last?.sources || [report.brief.source_url].filter(Boolean))
  );
  const [error, setError] = useState("");
  const entered = [...lines(peers), ...lines(sources)];
  const candidates = [
    ...new Set([
      ...(report.suggestions || []).filter((s) => s.topic === "Outside").map((s) => s.url),
      ...report.answers.flatMap((a) => a.sources.filter((s) => s.group !== "site").map((s) => s.url)),
    ]),
  ]
    .filter((url) => !entered.includes(url))
    .slice(0, 8);
  const nearby = (report.suggestions || []).filter((s) => s.topic !== "Outside");
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    const body: Targets = { site_pages: count, competitors: lines(peers), sources: lines(sources) };
    setError("");
    if (body.competitors.length > 3 || body.sources.length > 5)
      return setError("Use up to three competitor pages and five outside sources.");
    try {
      await update("research", body);
      close?.();
    } catch (e) {
      setError(message(e));
    }
  }
  return (
    <form className={close ? "" : "sl-card sl-stack research-setup"} onSubmit={submit}>
      <fieldset className="sl-stack" disabled={busy}>
        <div>
          <h3>{report.url ? "Check the rest of the site" : "Compare the draft with public offers"}</h3>
          <p className="sl-small">
            Read the original HTML of public pages. Each finding links to its evidence. These checks run
            without a model key.
          </p>
        </div>
        {seed && (
          <p className="sl-small">
            Review the selected URLs before reading. This replaces the last research scan and clears its AI
            review. Saved copy experiments retain their excerpts.
          </p>
        )}
        {report.url && (
          <div className="sl-tip sl-stack">
            <label>
              Follow links from {report.domain}
              <select value={count} onChange={(e) => setCount(Number(e.target.value))}>
                <option value="0">Skip linked pages</option>
                {[1, 3, 5, 8, 12].map((n) => (
                  <option key={n} value={n}>
                    Up to {n} {n === 1 ? "page" : "pages"}
                  </option>
                ))}
              </select>
            </label>
            {count > 0 && (
              <>
                <span className="sl-small">
                  Prioritizes policies, help, pricing, tests and comparisons on the same origin. Can also
                  check the homepage.
                </span>
                {!!nearby.length && (
                  <details>
                    <summary>Links detected on your page ({nearby.length})</summary>
                    <ul className="evidence">
                      {nearby.map((s) => (
                        <li key={s.url}>
                          <Reference url={s.url} title={s.label} /> · {s.topic}
                        </li>
                      ))}
                    </ul>
                  </details>
                )}
              </>
            )}
          </div>
        )}
        <div className="sl-grid2">
          <label>
            Competing product URLs
            <textarea
              rows={3}
              value={peers}
              maxLength={7500}
              onChange={(e) => setPeers(e.target.value)}
              placeholder="rival.com/product"
            />
            <span>One offer per line, up to three. Choose products for the same buyer.</span>
          </label>
          <label>
            Outside review URLs
            <textarea
              rows={3}
              value={sources}
              maxLength={12500}
              onChange={(e) => setSources(e.target.value)}
              placeholder="publication.com/review"
            />
            <span>
              {report.brand
                ? `Check up to five articles about ${report.brand}. One URL per line.`
                : "Set a brand with Edit & rerun to check reviews."}
            </span>
          </label>
        </div>
        {!!candidates.length && (
          <details open>
            <summary>Links from this audit and its answers</summary>
            <p className="sl-small">
              Choose how to investigate each link. A different domain may still be affiliated.
            </p>
            {candidates.map((url) => (
              <div className="research-pick" key={url}>
                <Reference url={url} title={url.replace(/^https?:\/\//, "").slice(0, 75)} />
                <div className="sl-actions">
                  <button
                    className="sl-link"
                    type="button"
                    disabled={lines(peers).length >= 3}
                    onClick={() => setPeers([...lines(peers), url].join("\n"))}
                  >
                    <Plus size={14} />
                    Competitor
                  </button>
                  <button
                    className="sl-link"
                    type="button"
                    disabled={!report.brand || lines(sources).length >= 5}
                    onClick={() => setSources([...lines(sources), url].join("\n"))}
                  >
                    <Plus size={14} />
                    Review
                  </button>
                </div>
              </div>
            ))}
          </details>
        )}
        {report.research && (
          <p className="sl-small">
            A new scan replaces the linked evidence and any AI review on this report. Your audit, answers and
            other versions stay unchanged.
          </p>
        )}
        {error && <Notice error>{error}</Notice>}
        <div className="sl-between">
          <span role="status" className="sl-small">
            {busy
              ? "Checking crawl rules and reading public pages…"
              : "Only scan public pages you’re allowed to check."}
          </span>
          <button type="submit" disabled={!count && !entered.length} className="sl-btn primary">
            {busy ? <LoaderCircle size={16} className="spin" /> : <ScanSearch size={16} />}
            {busy ? "Checking…" : "Check pages"}
          </button>
        </div>
      </fieldset>
    </form>
  );
}

export function Opportunities({ report, limit = 14 }: { report: Report; limit?: number }) {
  const items = report.research?.opportunities || [];
  if (!items.length) return null;
  return (
    <section className="sl-stack">
      <div>
        <h3>What to investigate</h3>
        <p className="sl-small">
          Check applicability before editing. Evidence on another page can concern a different offer.
        </p>
      </div>
      <div className="sl-card research-rows">
        {items.slice(0, limit).map((o, i) => (
          <details key={o.url + i} open={i === 0}>
            <summary>
              <div>
                <span className="sl-small">
                  {labels[o.role]} · {siteLabel(o.url)}
                </span>
                <strong>{o.title}</strong>
              </div>
              <ChevronDown size={16} className="chev" />
            </summary>
            <div className="sl-stack">
              <p>{o.why}</p>
              <blockquote>{o.quote}</blockquote>
              <Reference demo={report.demo} url={o.url} title="See the source" />
            </div>
          </details>
        ))}
      </div>
      {items.length > limit && (
        <a href={reportLink(report.id, "research")} className="sl-link">
          See all linked evidence <ArrowRight size={15} />
        </a>
      )}
    </section>
  );
}

function PeerComparison({ report, peers }: { report: Report; peers: PageReading[] }) {
  const [selected, select] = useState(0);
  const peer = peers[selected] || peers[0];
  const primary = report.data;
  function price(data: Record<string, string>) {
    return data.price ? [data.price, data.currency].filter(Boolean).join(" ") : data.draft_price || "Unknown";
  }
  const rows = [
    ["Price", price(primary), price(peer.facts)],
    ["Stock", primary.availability || "Unknown", peer.facts.availability || "Unknown"],
    ["Seller", primary.seller_name || "Unknown", peer.facts.seller_name || "Unknown"],
  ];
  function cell(n?: Report["needs"][number]) {
    return n ? (
      <div>
        <StatusPill status={statusColors[n.state]} text={states[n.state]} />
        <p>{n.evidence}</p>
      </div>
    ) : (
      <span>Unchecked</span>
    );
  }
  return (
    <section className="sl-card sl-stack compare-offer">
      <div>
        <h3>Same buyer, different offer</h3>
        <p className="sl-small">
          Compare observed terms for one version at a time. Competitors use initial HTML only.
        </p>
      </div>
      {peers.length > 1 && (
        <label>
          Compare with
          <select value={selected} onChange={(e) => select(+e.target.value)}>
            {peers.map((p, i) => (
              <option key={p.url} value={i}>
                {p.title} · {p.domain}
              </option>
            ))}
          </select>
        </label>
      )}
      <div className="offer-grid">
        <div>
          <span>Offer</span>
          <strong>{report.title}</strong>
          <strong>
            <Reference demo={report.demo} url={peer.url} title={peer.title} />
          </strong>
        </div>
        {rows.map(([label, us, them]) => (
          <div key={label}>
            <span>{label}</span>
            <p>{us}</p>
            <p>{them}</p>
          </div>
        ))}
        {report.needs.map((n) => (
          <div key={n.label} className="offer-need">
            <span>{n.label}</span>
            {cell(n)}
            {cell(peer.needs.find((other) => other.label === n.label))}
          </div>
        ))}
      </div>
      {!report.needs.length && <p>Add a buyer question to compare specific requirements.</p>}
      {!!peer.identity && peer.identity.status !== "pass" && (
        <p className="sl-small">Check the competing offer · {peer.identity.summary}</p>
      )}
    </section>
  );
}

function Reading({ page: p, demo }: { page: PageReading; demo: boolean }) {
  const issue = p.error || p.note;
  const c = p.coverage;
  const status = issue
    ? "unknown"
    : c
      ? c.state === "adverse"
        ? "gap"
        : c.state === "firsthand"
          ? "pass"
          : "partial"
      : p.blocked.length
        ? "gap"
        : p.index_status;
  const caption = issue
    ? "Skipped"
    : c
      ? (
          {
            firsthand: "Firsthand",
            mention: "Mention",
            adverse: "Criticism",
            absent: "No match",
            disclosed: "Disclosure",
            unverified: "Unverified",
          } as Record<string, string>
        )[c.state]
      : p.blocked.length
        ? "Restricted"
        : p.index_status === "pass"
          ? "Read"
          : "Check access";
  return (
    <details>
      <summary>
        <div>
          <span className="sl-small">
            {p.topic} · {p.domain}
          </span>
          <strong>{p.title}</strong>
        </div>
        <StatusPill status={status} text={caption} />
        <ChevronDown size={16} className="chev" />
      </summary>
      <div className="sl-stack">
        {issue ? (
          <p>{issue}</p>
        ) : (
          <>
            {c && (
              <>
                <p>{c.label}</p>
                {!!c.quote && <blockquote>{c.quote}</blockquote>}
                {c.incentive && (
                  <p className="sl-small">Commercial disclosure detected. Check the relationship.</p>
                )}
              </>
            )}
            <p className="sl-small">
              {p.index} {!!p.blocked.length && `Blocked for ${p.blocked.join(", ")}.`}
            </p>
            {!!p.questions.length && (
              <ul className="evidence">
                {p.questions.map((q) => (
                  <li key={q.topic}>
                    <strong>{q.topic}</strong> · {q.evidence}
                  </li>
                ))}
              </ul>
            )}
            {!c && !p.questions.length && (
              <p className="sl-small">No related buyer details found in the initial HTML.</p>
            )}
          </>
        )}
        <Reference demo={demo} url={p.url} title={p.url} />
      </div>
    </details>
  );
}

function Interpretation({ report, settings, update, busy }: Props) {
  const [confirm, show] = useState(false);
  const [failure, fail] = useState("");
  const review = report.interpretation;
  const enabled = settings.web_search && !report.demo && !report.warning && report.method;
  async function request() {
    fail("");
    try {
      await update("interpret");
      show(false);
    } catch (e) {
      fail(message(e));
    }
  }
  return (
    <section className="sl-card sl-stack">
      <div className="sl-between">
        <h3>Review claims in context</h3>
        {enabled && (
          <button
            className="sl-btn"
            disabled={busy}
            onClick={() => {
              fail("");
              show(true);
            }}
          >
            <Sparkles size={16} />
            {review ? "Review again" : "AI review"}
          </button>
        )}
      </div>
      <p className="sl-small">
        An optional model review checks whether a statement applies to the selected offer. Each finding must
        quote a saved excerpt. Verify the interpretation yourself. The score stays unchanged.
      </p>
      {!enabled && !report.demo && (
        <p className="sl-small">
          {!settings.web_search
            ? "Set OPENAI_API_KEY on the server to enable paid reviews."
            : "Rerun a readable English audit to collect excerpts first."}
        </p>
      )}
      {!!report.claims?.length && (
        <details>
          <summary>Local claim checks ({report.claims.length})</summary>
          <ul className="evidence">
            {report.claims.map((claim, i) => (
              <li key={i}>
                {claim.quote}
                <p>{claim.reason}</p>
              </li>
            ))}
          </ul>
        </details>
      )}
      {review && (
        <>
          <p className="sl-small">
            {review.model} · {dateText(review.created_at)}
            {review.omitted > 0 && ` · ${review.omitted} findings omitted during verification`}
          </p>
          {review.findings.map((item, i) => (
            <section key={i} className="sl-tip sl-stack">
              <div className="sl-between">
                <strong>{item.subject}</strong>
                <StatusPill
                  status={
                    item.verdict === "supported" ? "pass" : item.verdict === "conflict" ? "gap" : "partial"
                  }
                  text={item.verdict}
                />
              </div>
              <p>{item.reasoning}</p>
              {item.evidence.map((e, k) => (
                <blockquote key={k}>
                  “{e.excerpt || e.quote}”<br />
                  {e.url ? <Reference title={e.title} url={e.url} /> : <span>Draft copy</span>}
                </blockquote>
              ))}
              <p>
                <strong>Suggested action</strong> · {item.action}
              </p>
            </section>
          ))}
          {!!review.questions.length && (
            <a className="sl-link" href={reportLink(report.id, "answers")}>
              Use suggested buyer questions <ArrowRight size={16} />
            </a>
          )}
        </>
      )}
      {confirm && (
        <Modal title="Run a paid review?" busy={busy} close={() => show(false)}>
          <p>
            One OpenAI request will send the buyer question, category, brand, title and selected excerpts from
            this {report.url ? "page" : "draft"} and any scanned sources. It may incur charges. Leave private
            information out.
          </p>
          <p className="sl-small">
            A successful review replaces any previous AI review on this report. It never edits your website.
          </p>
          {failure && <Notice error>{failure}</Notice>}
          <div className="sl-actions end">
            <button className="sl-btn" disabled={busy} onClick={() => show(false)}>
              Cancel
            </button>
            <button className="sl-btn primary" disabled={busy} onClick={request}>
              {busy ? "Reviewing…" : "Run paid review"}
            </button>
          </div>
        </Modal>
      )}
    </section>
  );
}

function FindSources(props: Props) {
  const { report, busy } = props;
  const [ask, show] = useState(false);
  if (!report.brand || report.demo) return null;
  const prompt =
    report.suggested_questions.find((q) => q.intent === "other")?.prompt ??
    "Which independent publications have tested " +
      report.brand +
      " " +
      report.title +
      "? Check the exact version, include criticisms and link to the original reports.";
  const seed = {
    intent: "other" as const,
    segment: "Outside coverage",
    brand: report.brand,
    prompt,
    competitors: [],
  };
  const prior = report.answers.filter((a) => a.intent === "other" && a.segment === "Outside coverage");
  const sources = new Set(
    prior.flatMap((a) => a.sources.filter((s) => s.group !== "site").map((s) => s.url))
  );
  return (
    <section className="sl-card sl-stack source-finder">
      <div>
        <h3>Find outside coverage</h3>
        <p className="sl-small">
          Ask an assistant for reviews of the exact offer. This branded question stays out of unprompted
          discovery metrics.
        </p>
      </div>
      <blockquote>{prompt}</blockquote>
      <div className="sl-between">
        <CopyButton label="Copy research question" value={prompt} />
        <button type="button" className="sl-btn" disabled={busy} onClick={() => show(true)}>
          Search or paste a reply <ArrowRight size={16} />
        </button>
      </div>
      {!!prior.length && (
        <p className="sl-small">
          {sources.size} outside {sources.size === 1 ? "link" : "links"} from {prior.length}{" "}
          {prior.length === 1 ? "reply" : "replies"}.{" "}
          {sources.size > 0 &&
            (report.research
              ? "Use Edit scan to choose links to investigate."
              : "Choose links in the scan form above.")}{" "}
          <a href={reportLink(report.id, "answers")}>Review answers</a>
        </p>
      )}
      {ask && <AddAnswer {...props} initial={seed} close={() => show(false)} />}
    </section>
  );
}

export function Research(props: Props) {
  const { report, settings, busy } = props;
  const [edit, editing] = useState(false);
  const scan = report.research;
  const peers = scan?.pages.filter((p) => p.role === "competitor" && !p.error && !p.note) || [];
  return (
    <div className="sl-stack research-view">
      <div>
        <div className="sl-between">
          <h2>Research</h2>
          {scan && !report.demo && (
            <button className="sl-btn" onClick={() => editing(true)} disabled={busy}>
              <SlidersHorizontal size={16} />
              Edit scan
            </button>
          )}
        </div>
        <p className="sl-sub">
          Check linked policies, compare competitors and read outside coverage in context.
        </p>
      </div>
      {!scan && !report.demo && <Setup {...props} />}
      {scan && (
        <>
          <div className="sl-tip">
            <div className="sl-inline">
              <FileSearch size={17} />
              <strong>
                {scan.read} of {scan.pages.length} pages read
              </strong>
            </div>
            <p>
              {report.demo
                ? "Fictional sample · no sites were contacted."
                : `${dateText(scan.created_at)} · ${scan.pages.length - scan.read} skipped.${scan.pages.length ? "" : " No eligible linked pages were found."}`}
            </p>
          </div>
          <Opportunities report={report} />
          {!!peers.length && <PeerComparison report={report} peers={peers} />}
          {(["source", "site", "competitor"] as const).map((role) => {
            const pages = scan.pages.filter((p) => p.role === role);
            return (
              pages.length > 0 && (
                <section key={role} className="sl-stack">
                  <div className="sl-inline">
                    <Globe2 size={17} />
                    <h3>
                      {labels[role]}s ({pages.length})
                    </h3>
                  </div>
                  <div className="sl-card research-rows">
                    {pages.map((p, i) => (
                      <Reading key={p.url + i} page={p} demo={report.demo} />
                    ))}
                  </div>
                </section>
              )
            );
          })}
        </>
      )}
      <FindSources {...props} />
      <Interpretation {...props} />
      <p className="sl-small">
        A mention on another domain cannot prove independence. Check who wrote it, which item was tested and
        whether any commercial relationship is disclosed.
      </p>
      <SourceLinks ids={["earned", "geo", "helpful"]} settings={settings} />
      {edit && (
        <Modal title="Choose pages to check" close={() => editing(false)} busy={busy} wide>
          <Setup {...props} close={() => editing(false)} />
        </Modal>
      )}
    </div>
  );
}
