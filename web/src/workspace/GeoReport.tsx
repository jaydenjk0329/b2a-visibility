import { useRef, useState, type ReactNode } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  CalendarPlus,
  BookOpenCheck,
  ChartNoAxesCombined,
  Check,
  ChevronRight,
  Download,
  Eye,
  Globe2,
  ListChecks,
  MessageSquarePlus,
  Quote,
  Repeat2,
  Search,
  Settings2,
  UsersRound,
} from "lucide-react";
import { discoveryReason, questionReasons } from "./intelligence";
import { outcomeSummary } from "./outcomes";
import { GeoOutcomes, OutcomeCard } from "./GeoOutcomes";
import { GeoDemand } from "./GeoDemand";
import { GeoIdentity } from "./GeoIdentity";
import { GeoCoverage } from "./GeoCoverage";
import { AddAnswer } from "./Answers";
import { Benchmark, type Seed } from "./Benchmark";
import { AnswerDialog, RoundForm, SourceReview } from "./GeoDialogs";
import { CopyButton, Notice, SourceLinks } from "./UI";
import {
  cohort,
  exportGeo,
  fraction,
  indicators,
  issue,
  latestRound,
  matchedRates,
  pageGroups,
  methods,
  pairs,
  rate,
  roles,
  sourceLabel,
  sourceSummary,
  summarize,
  type GeoProps,
  type Group,
  type Round,
} from "./geo";
import { dateText, reportLink, type Answer, type Report } from "./model";

type Open = (ids: string[]) => void;
type Test = (a: Answer | Seed | "specific") => void;
type Link = Answer["sources"][number];
const roundOf = (a: Answer) => a.round_id || "baseline";
const icons = [Eye, Globe2, Check, UsersRound];

function Metrics({ group }: { group: Group }) {
  return (
    <div className="geo-metrics">
      {indicators(group.totals).map((m, i) => {
        const Icon = icons[i];
        const unknown = !m.total
          ? i === 1
            ? "No known source lists"
            : i === 2
              ? "Review an answer"
              : "No replies"
          : null;
        return (
          <div className={"geo-stat stat-" + i} key={m.name}>
            <div className="sl-inline">
              <Icon size={16} />
              {m.name}
            </div>
            <div className="geo-stat-line">
              <strong>{rate(m.value, m.total)}</strong>
              <span>{unknown || fraction(m.value, m.total) + " " + m.unit}</span>
            </div>
            <div className="geo-track" aria-hidden>
              <i style={{ width: rate(m.value, m.total) === "—" ? "0" : rate(m.value, m.total) }} />
            </div>
            <p className="sl-small">{m.description}</p>
          </div>
        );
      })}
    </div>
  );
}

function Destinations({ group, report, open }: { group: Group; report: Report; open: Open }) {
  const data = group.destinations;
  if (!data) return null;
  return (
    <details className="geo-destinations">
      <summary>
        <span>
          <Globe2 size={16} aria-hidden />
          Audited page links
        </span>
        <b>{data.known ? fraction(data.target.length, data.known) + " known" : "Unknown"}</b>
        <span className="sl-link">
          Inspect links <ChevronRight size={16} />
        </span>
      </summary>
      <div className="sl-stack geo-destination-body">
        <div>
          <h3>Which page did they cite?</h3>
          <p className="sl-small">{report.url}</p>
        </div>
        <p className="sl-small">
          A link to another page on your site can be useful for a buyer. Check which question it supports
          before changing the product page.
        </p>
        <div className="geo-destination-links">
          {(Object.keys(pageGroups) as (keyof typeof pageGroups)[]).map((k) => (
            <button type="button" key={k} disabled={!data[k].length} onClick={() => open(data[k])}>
              <span>{pageGroups[k]}</span>
              <b>{data[k].length}</b>
              <ArrowUpRight size={15} />
            </button>
          ))}
        </div>
        {data.other_pages.length > 0 && (
          <div className="geo-destination-urls">
            <h4>Official pages linked instead</h4>
            {data.other_pages.map((item) => (
              <button key={item.url} className="sl-link" onClick={() => open(item.answers)}>
                <span>{item.url}</span>
                <span>
                  {item.answers.length} {item.answers.length === 1 ? "reply" : "replies"}{" "}
                  <ArrowRight size={13} />
                </span>
              </button>
            ))}
          </div>
        )}
        <p className="sl-small">
          Each reply counts once. A direct link takes priority. Unresolved citations stay unknown unless we
          found this page. Comparisons ignore fragments, UTM parameters and common ad click IDs. Check
          redirects and variant selections manually.
        </p>
      </div>
    </details>
  );
}

function CardTitle({ icon, children }: { icon: ReactNode; children: ReactNode }) {
  return (
    <div className="sl-inline geo-card-title">
      {icon}
      <h3>{children}</h3>
    </div>
  );
}

function topics(group: Group, answers: Map<string, Answer>, filter: string, query: string) {
  return group.questions.filter(
    (q) =>
      (filter === "all" ||
        filter === q.intent ||
        (filter === "misses" && q.competing > 0) ||
        (filter === "unlinked" && q.unlinked > 0) ||
        (filter === "review" && q.graded < q.samples) ||
        (filter === "trials" && q.answers.some((id) => answers.get(id)?.trials?.length)) ||
        (filter === "edits" && q.answers.some((id) => answers.get(id)?.experiment))) &&
      [q.prompt, q.segment, ...q.rivals.map((n) => n.name)]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase())
  );
}
function Questions({ group, open, answers }: { group: Group; open: Open; answers: Map<string, Answer> }) {
  const [filter, choose] = useState("all");
  const [query, search] = useState("");
  const rows = topics(group, answers, filter, query);
  return (
    <section className="sl-card sl-stack geo-questions">
      <div className="sl-between">
        <CardTitle icon={<ListChecks size={19} />}>Buyer questions</CardTitle>
        <span className="sl-small">
          {rows.length} of {group.questions.length}
        </span>
      </div>
      <p className="sl-small">
        Negative reviews and competitor misses come first. Open a question to read the reply, verify sources
        or plan an edit.
      </p>
      <div className="geo-filter">
        <div className="search-field">
          <Search size={16} />
          <input
            type="search"
            aria-label="Search buyer questions"
            value={query}
            onChange={(e) => search(e.target.value)}
            placeholder="Question, segment or rival"
          />
        </div>
        <select aria-label="Filter buyer questions" value={filter} onChange={(e) => choose(e.target.value)}>
          <option value="all">All questions</option>
          <option value="broad">Broad</option>
          <option value="specific">Specific</option>
          <option value="misses">Competitor only</option>
          <option value="unlinked">Missing site link</option>
          <option value="review">Needs review</option>
          <option value="edits">Proposed edits</option>
          <option value="trials">Fixed source tests</option>
        </select>
      </div>
      <div className="geo-q-list">
        {rows.map((q) => {
          const pending = q.answers.filter(
            (id) => !answers.get(id)?.review || answers.get(id)?.review?.verdict === "unreviewed"
          );
          const saved = q.answers.filter((id) => answers.get(id)?.experiment);
          const trials = q.answers.filter((id) => answers.get(id)?.trials?.length);
          const ordered =
            filter === "trials"
              ? trials
              : filter === "edits"
                ? saved
                : filter === "review"
                  ? pending
                  : filter === "misses"
                    ? q.answers.filter((id) => {
                        const a = answers.get(id)!;
                        return !a.mentioned && Object.values(a.competitors).some(Boolean);
                      })
                    : filter === "unlinked"
                      ? q.answers.filter((id) => {
                          const a = answers.get(id)!;
                          return a.mentioned && a.cited === false;
                        })
                      : [];
          return (
            <button
              key={q.id}
              className="geo-q"
              onClick={() => open([...new Set([...ordered, ...q.answers])])}
            >
              <span className="geo-q-body">
                <span className="sl-inline">
                  <span
                    className="geo-tag"
                    data-tone={q.against || q.competing ? "alert" : q.recommended ? "good" : "neutral"}
                  >
                    {issue(q)}
                  </span>
                  <span className="sl-small">
                    {q.intent === "broad" ? "Broad" : "Specific"}
                    {q.segment && " · " + q.segment}
                  </span>
                  {!!trials.length && <span className="geo-tag">Source test</span>}
                  {!!saved.length && (
                    <span className="geo-tag" data-tone="good">
                      Edit saved
                    </span>
                  )}
                </span>
                <strong>{q.prompt}</strong>
                <span className="geo-q-stats">
                  <span>
                    Mentions <b>{fraction(q.mentions, q.samples)}</b>
                  </span>
                  <span>
                    Site links <b>{fraction(q.cited, q.known)}</b>
                  </span>
                  <span>
                    Recommended <b>{fraction(q.recommended, q.graded)}</b>
                  </span>
                </span>
                {!!q.rivals.length && (
                  <span className="sl-small">
                    Also named · {q.rivals.map((r) => r.name + " (" + r.hits + ")").join(" · ")}
                  </span>
                )}
              </span>
              <ChevronRight size={18} />
            </button>
          );
        })}
        {!rows.length && (
          <div className="geo-no-match">
            <p>No questions match these filters.</p>
            <button
              className="sl-link"
              onClick={() => {
                choose("all");
                search("");
              }}
            >
              Show all questions
            </button>
          </div>
        )}
      </div>
      <p className="sl-small">
        A dash means the denominator is unknown or empty. A label can reflect one of several replies.
      </p>
    </section>
  );
}

function BrandPresence({ group, explore }: { group: Group; explore: () => void }) {
  const [share, toggle] = useState(false);
  const ordered = [...group.names].sort((a, b) => b.hits - a.hits);
  return (
    <section className="sl-card sl-stack geo-presence">
      <CardTitle icon={<UsersRound size={18} />}>Brand presence</CardTitle>
      <div className="sl-switch" role="group" aria-label="Brand measure">
        <button aria-pressed={!share} onClick={() => toggle(false)}>
          Replies
        </button>
        <button aria-pressed={share} onClick={() => toggle(true)}>
          Share of mentions
        </button>
      </div>
      {ordered.map((n) => {
        const total = share ? group.mentions : group.samples;
        return (
          <div key={n.name} className="geo-brand" data-own={n.name === group.brand}>
            <div className="sl-between">
              <strong>
                {n.name}
                {n.name === group.brand && <span> · You</span>}
              </strong>
              <span>
                {fraction(n.hits, total)} {total > 0 && " · " + rate(n.hits, total)}
              </span>
            </div>
            <div className="geo-track" aria-hidden>
              <i style={{ width: total ? rate(n.hits, total) : 0 }} />
            </div>
          </div>
        );
      })}
      <p className="sl-small">
        {share
          ? "Each tracked name counts once per reply. Shares describe these names only."
          : "Each bar shows the replies naming that brand. One reply can mention several brands."}
      </p>
      <button type="button" className="sl-link" onClick={explore}>
        Buyer context and demand <ArrowRight size={15} />
      </button>
    </section>
  );
}

function CitationMix({
  group,
  answers,
  review,
  open,
}: {
  group: Group;
  answers: Map<string, Answer>;
  review: (link: Link) => void;
  open: Open;
}) {
  const [lost, pick] = useState(false);
  const selected = lost ? group.source_mix.competing : group.source_mix.all;
  const candidate = selected.next_url
    ? selected.roles
        .find((s) => s.role === "unknown")
        ?.answers.map((id) => answers.get(id)?.sources.find((s) => s.url === selected.next_url))
        .find((s) => s !== undefined)
    : undefined;
  if (!group.source_mix.all.linked) return null;
  return (
    <section className="sl-card sl-stack geo-mix">
      <CardTitle icon={<ChartNoAxesCombined size={18} />}>Citations by source type</CardTitle>
      {group.totals.competing > 0 && (
        <div className="sl-switch" role="group" aria-label="Source sample">
          <button aria-pressed={!lost} onClick={() => pick(false)}>
            All replies
          </button>
          <button aria-pressed={lost} onClick={() => pick(true)}>
            Competitor only
          </button>
        </div>
      )}
      <p className="sl-small">
        {lost && "These replies name a tracked competitor and omit " + group.brand + ". "}
        {selected.linked} of {selected.samples} {selected.samples === 1 ? "reply has" : "replies have"} URLs.{" "}
        {selected.linked > 0 && "Each type counts once per linked reply. A reply can include several types."}
      </p>
      <div>
        {selected.roles.map((row) => (
          <button key={row.role} className="geo-type" onClick={() => open(row.answers)}>
            <span>{sourceLabel(row.role)}</span>
            <b>{fraction(row.answers.length, selected.linked)}</b>
            <ArrowRight size={15} />
          </button>
        ))}
      </div>
      {selected.outside > 0 && (
        <p className="sl-small">
          {selected.labeled} of {selected.outside} outside {selected.outside === 1 ? "URL has" : "URLs have"}{" "}
          a manual classification. Community labels can come from a known domain. Verify ownership and
          funding.
        </p>
      )}
      {candidate && (
        <button className="sl-link" onClick={() => review(candidate)}>
          Review {candidate.domain}
          <ArrowRight size={14} />
        </button>
      )}
    </section>
  );
}

function SourceList({
  report,
  group,
  answers,
  review,
  open,
}: {
  report: Report;
  group: Group;
  answers: Map<string, Answer>;
  review: (link: Link) => void;
  open: Open;
}) {
  const [all, expand] = useState(false);
  const tally = group.totals;
  const list = all ? group.hosts : group.hosts.slice(0, 6);
  return (
    <section className="sl-card sl-stack geo-hosts">
      <CardTitle icon={<Quote size={17} />}>Cited domains</CardTitle>
      {!list.length ? (
        <p>No cited URLs in this group. Include the sources when you paste an answer.</p>
      ) : (
        <>
          <p className="sl-small">
            Each domain counts once per reply. Expand one to inspect its URLs and ownership.
          </p>
          <div>
            {list.map((h) => {
              const links = new Map<string, Link>();
              for (const id of h.answers)
                for (const link of answers.get(id)!.sources)
                  if (link.domain === h.domain) links.set(link.url, link);
              const rows = [...links.values()];
              const own = rows[0]?.group === "site";
              return (
                <details key={h.domain} className="geo-domain">
                  <summary>
                    <span>
                      {h.domain}
                      {own && <small> · Your site</small>}
                    </span>
                    <b>
                      {h.answers.length} {h.answers.length === 1 ? "reply" : "replies"}
                    </b>
                  </summary>
                  <p className="sl-small">
                    {h.questions} distinct {h.questions === 1 ? "question" : "questions"} · {h.misses}{" "}
                    {h.misses === 1 ? "reply" : "replies"} without a {group.brand} mention.
                  </p>
                  {rows.map((link) =>
                    own ? (
                      <p key={link.url} className="sl-small">
                        {report.demo ? (
                          link.url
                        ) : (
                          <a target="_blank" rel="noopener noreferrer" href={link.url}>
                            {link.url} <ArrowUpRight size={12} />
                          </a>
                        )}
                      </p>
                    ) : (
                      <button key={link.url} className="geo-source-pick" onClick={() => review(link)}>
                        <span>
                          {link.url}
                          <small>
                            {
                              roles[
                                report.source_notes?.[link.url]?.role ??
                                  (link.group === "community" ? "community" : "unknown")
                              ]
                            }
                          </small>
                        </span>
                        <ArrowRight size={15} />
                      </button>
                    )
                  )}
                  <button className="sl-link" onClick={() => open(h.answers)}>
                    View citing replies <ArrowRight size={14} />
                  </button>
                </details>
              );
            })}
          </div>
          {group.hosts.length > 6 && (
            <button className="sl-link" onClick={() => expand(!all)}>
              {all ? "Show fewer domains" : "View all " + group.hosts.length + " domains"}
            </button>
          )}
        </>
      )}
      <div className="geo-placement">
        <strong>Inline citation visibility</strong>
        {tally.inline ? (
          <>
            <div className="geo-share">
              <span>
                <b>{tally.word_share}%</b> Word share
              </span>
              <span>
                <b>{tally.weighted_share}%</b> Position adjusted
              </span>
            </div>
            <p className="sl-small">
              Mean across {tally.inline} {tally.inline === 1 ? "reply" : "replies"} with a positionable link
              to your site. Earlier citations get more weight.
            </p>
            <button
              className="sl-link"
              onClick={() =>
                open(group.questions.flatMap((q) => q.answers).filter((id) => answers.get(id)?.exposure))
              }
            >
              See linked sentences <ArrowRight size={14} />
            </button>
          </>
        ) : (
          <p className="sl-small">
            No inline links to your site could be located. A separate URL list has no sentence position.
          </p>
        )}
      </div>
    </section>
  );
}

function Comparison({
  group,
  prior,
  label,
  open,
}: {
  group: Group;
  prior: Group;
  label: string;
  open: Open;
}) {
  const matched = pairs(group, prior);
  if (!matched.length)
    return (
      <p className="sl-small">
        This model and watchlist match, but the exact questions, types or segments differ. Repeat a prior
        question to compare it.
      </p>
    );
  return (
    <section className="geo-compare sl-card sl-stack">
      <h3>
        Matched retest · {matched.length} {matched.length === 1 ? "question" : "questions"} vs {label}
      </h3>
      <div className="geo-trends">
        {matchedRates(group, prior).map(({ name, before, now, count, gains, losses }) => (
          <div key={name}>
            <span>{name}</span>
            {count ? (
              <>
                <div className="geo-delta">
                  <strong>{before}%</strong>
                  <ArrowRight size={17} />
                  <strong>{now}%</strong>
                </div>
                <p className="sl-small">
                  {count} {count === 1 ? "question" : "questions"} · {gains} up · {losses} down
                </p>
              </>
            ) : (
              <p className="sl-small">No matched data</p>
            )}
          </div>
        ))}
      </div>
      <p className="sl-small">
        Every matched question counts equally, even with different numbers of replies. Each rate requires data
        in both rounds.
      </p>
      <details>
        <summary>See before and after counts</summary>
        <p className="sl-small">
          Exact question, type, segment, tracked names, model, method, search setting and context. All repeats
          are shown as counts. Changes alone can’t explain why a model chose a brand.
        </p>
        {matched.map(({ before, now }) => (
          <button key={now.id} className="geo-comparison" onClick={() => open(now.answers)}>
            <strong>
              {now.prompt} <ChevronRight size={15} />
            </strong>
            <span className="geo-comparison-grid">
              <span></span>
              <span>Mentions</span>
              <span>Site links</span>
              <span>Recommended</span>
              {[before, now].map((t, i) => (
                <span key={i}>
                  <b>{i ? "Now" : "Prior"}</b>
                  <b>{fraction(t.mentions, t.samples)}</b>
                  <b>{fraction(t.cited, t.known)}</b>
                  <b>{fraction(t.recommended, t.graded)}</b>
                </span>
              ))}
            </span>
          </button>
        ))}
      </details>
    </section>
  );
}

function IntentTable({ group }: { group: Group }) {
  return (
    <section className="sl-card sl-stack geo-intent">
      <CardTitle icon={<ChartNoAxesCombined size={18} />}>Visibility by buyer intent</CardTitle>
      <div>
        <div className="geo-intent-line">
          <span>Segment</span>
          <span>Mentions</span>
          <span>Site links</span>
          <span>Recs</span>
        </div>
        {group.segments.map((s, i) => (
          <div key={i} className="geo-intent-line">
            <span>
              <b>{s.segment}</b>
              <small>{s.intent === "broad" ? "Broad" : "Specific"}</small>
            </span>
            <span>{fraction(s.mentions, s.samples)}</span>
            <span>{fraction(s.cited, s.known)}</span>
            <span>{fraction(s.recommended, s.graded)}</span>
          </div>
        ))}
      </div>
      <p className="sl-small">
        Recommendations use reviewed replies. Segment labels organize results and never change the prompt sent
        to a model.
      </p>
    </section>
  );
}

function OtherGroups({
  options,
  group,
  select,
}: {
  options: Group[];
  group: Group;
  select: (key: string) => void;
}) {
  return (
    <section className="sl-card sl-stack geo-others">
      <CardTitle icon={<ChartNoAxesCombined size={19} />}>Compare models and test settings</CardTitle>
      <p className="sl-small">
        These samples may cover different questions. Choose a group to inspect its results separately.
      </p>
      <div>
        {options.map((g) => (
          <button
            className="geo-other"
            key={g.key}
            aria-pressed={group.key === g.key}
            onClick={() => select(g.key)}
          >
            <span>
              <strong>{cohort(g)}</strong>
              <span className="sl-small">
                {g.names.map((n) => n.name).join(" · ")} · {g.questions.length}{" "}
                {g.questions.length === 1 ? "question" : "questions"}
              </span>
            </span>
            <span className="geo-q-stats">
              <span>
                Mentions <b>{fraction(g.totals.mentions, g.samples)}</b>
              </span>
              <span>
                Links <b>{fraction(g.totals.cited, g.totals.known)}</b>
              </span>
              <span>
                Recs <b>{fraction(g.totals.recommended, g.totals.graded)}</b>
              </span>
            </span>
            {group.key === g.key ? <Check size={16} /> : <ArrowRight size={16} />}
          </button>
        ))}
      </div>
    </section>
  );
}

function RetestQueue({
  reference,
  baseline,
  test,
  active,
}: {
  reference: Report;
  baseline: Round;
  test: Test;
  active: Group[];
}) {
  const matched = new Set(active.flatMap((g) => g.questions.map((q) => g.key + q.id)));
  const answers = new Map(reference.answers.map((a) => [a.id, a]));
  const previous = reference.metrics.groups
    .filter((g) => g.round_id === baseline.id)
    .flatMap((g) =>
      g.questions.filter((q) => !matched.has(g.key + q.id)).map((q) => answers.get(q.answers[0])!)
    );
  if (!previous.length) return null;
  return (
    <section className="sl-card sl-stack geo-queue">
      <h3>Repeat a previous question</h3>
      <p className="sl-small">
        Keep the model and settings the same. Each repeat needs a new answer. Paste a reply or choose a paid
        provider explicitly.
      </p>
      <div>
        {previous.map((a) => (
          <div className="geo-repeat" key={a.id}>
            <div>
              <span className="sl-small">
                {a.engine} · {a.context || a.segment || a.intent}
              </span>
              <p>{a.prompt}</p>
            </div>
            <button className="sl-link" onClick={() => test(a)}>
              Repeat <Repeat2 size={14} />
            </button>
          </div>
        ))}
      </div>
    </section>
  );
}

function Empty({
  report,
  round,
  recorded,
  test,
}: {
  report: Report;
  round: Round;
  recorded: Answer[];
  test: Test;
}) {
  const plan = report.benchmark;
  const reasons = plan ? questionReasons(report, plan) : [];
  const first = plan
    ? plan.questions.find((_, i) => !reasons[i])
    : report.suggested_questions.find((q) => !discoveryReason(report, report.brand, [], q));
  const starter = first && {
    ...first,
    brand: plan?.brand || report.brand,
    competitors: plan?.competitors || [],
  };
  return (
    <div className="sl-card geo-empty">
      <div>
        <div className="kicker">Generative engine optimization</div>
        <h2>
          {recorded.length
            ? "Collect an unprompted reply"
            : round.id === "baseline"
              ? "Measure your first AI answer"
              : "Retest the same questions"}
        </h2>
        <p>
          {plan && !first
            ? "Edit the question set and add a broad or specific question that leaves out tracked names and sites."
            : recorded.length
              ? "These questions name a tracked brand, competitor or site, or use the Other category. Keep them for research and test a neutral question here."
              : "Ask an assistant in a fresh chat. Save its full answer and sources, then review whether it recommended your brand."}
        </p>
        {starter && round.id === "baseline" && (
          <div className="geo-first">
            <p>{starter.prompt}</p>
            <div className="sl-actions">
              <CopyButton value={starter.prompt} label="Copy question" />
              <button className="sl-link" onClick={() => test(starter)}>
                Add reply <ArrowRight size={14} />
              </button>
            </div>
          </div>
        )}
      </div>
      <div className="geo-null">
        <span>What you’ll measure</span>
        {["Brand mentions", "Site citations", "Reviewed recommendations", "Competitor misses"].map((n) => (
          <div className="sl-between" key={n}>
            {n}
            <strong>—</strong>
          </div>
        ))}
        <a className="sl-link" href={reportLink("geo-example", "geo")}>
          View a fictional report <ArrowRight size={14} />
        </a>
      </div>
    </div>
  );
}

function GeoPrint({
  report,
  round,
  group,
  prior,
  label,
  answers,
  siteTotals,
}: {
  siteTotals: string[];
  report: Report;
  round: Round;
  group?: Group;
  prior?: Group;
  label: string;
  answers: Map<string, Answer>;
}) {
  return (
    <div className="print-only geo-print">
      <h2>Generative engine optimization · {round.name}</h2>
      {report.demo && <p>Fictional sample. No live model results.</p>}
      {round.note && <p>{round.note}</p>}
      {report.identity && (
        <p>
          Brand settings ·{" "}
          {[report.identity.brand, ...report.identity.aliases, ...report.identity.domains].join(" · ")}
        </p>
      )}
      {group ? (
        <>
          <section>
            <h3>
              {group.brand} · {cohort(group)}
            </h3>
            <p>{summarize(group.totals)}</p>
            <p>
              Site links use replies with a known result. Recommendations use human reviews. A dash means no
              eligible replies. This sample cannot establish cause or market share.
            </p>
            <p>
              {group.names
                .map((n) => n.name + " · " + fraction(n.hits, group.samples) + " replies")
                .join(" / ")}
            </p>
            {prior &&
              matchedRates(group, prior).map(
                (m) =>
                  m.count > 0 && (
                    <p key={m.name}>
                      {m.name} · {m.before}% → {m.now}% across {m.count} matched questions, weighted equally
                    </p>
                  )
              )}
            {sourceSummary(group).map((line) => (
              <p key={line}>{line}</p>
            ))}
            {!!group.hosts.length && (
              <p>
                Cited domains · {group.hosts.map((h) => h.domain + " (" + h.answers.length + ")").join(", ")}
              </p>
            )}
          </section>
          {group.questions.map((q) => {
            const before = prior?.questions.find((p) => p.id === q.id);
            return (
              <section key={q.id}>
                <h3>{q.prompt}</h3>
                <p>
                  {issue(q)} · {summarize(q)}
                </p>
                {before && (
                  <p>
                    {label} · {summarize(before)}
                  </p>
                )}
                {q.answers.map((id) => {
                  const a = answers.get(id)!;
                  return (
                    <div key={id}>
                      <p>{a.text}</p>
                      <p>{a.sources.map((s) => s.url).join(" · ")}</p>
                      {a.trials?.map((t) => (
                        <p key={t.id}>
                          Separate test with fixed sources · {t.runs.length} paired comparisons. Excluded from
                          discovery.{" "}
                          {!!t.rankings?.length &&
                            "Name and wording tests · " +
                              t.rankings.length +
                              ". See the test export for rankings."}
                        </p>
                      ))}
                      {a.experiment && (
                        <p>
                          Proposed change · {methods[a.experiment.method]} · {a.experiment.proposal}{" "}
                          {a.experiment.warnings.join(" ")}
                        </p>
                      )}
                    </div>
                  );
                })}
              </section>
            );
          })}
        </>
      ) : (
        <p>No eligible answers recorded for this round.</p>
      )}
      {!!siteTotals.length && (
        <>
          <h3>Site outcomes</h3>
          {siteTotals.map((line, i) => (
            <p key={i}>{line}</p>
          ))}
        </>
      )}
      {report.benchmark && (
        <section>
          <h3>Saved buyer questions</h3>
          {report.benchmark.questions.map((q) => (
            <p key={q.prompt}>{q.prompt}</p>
          ))}
        </section>
      )}
    </div>
  );
}

export function Geo(props: GeoProps) {
  const { report, previous, busy } = props;
  const [collection, selectRound] = useState("");
  const [refId, compare] = useState("");
  const [key, select] = useState("");
  const [newRound, start] = useState(false);
  const [identity, configure] = useState(false);
  const [demand, showDemand] = useState(false);
  const [outcomes, showOutcomes] = useState(false);
  const [sharedPeriods, includePeriods] = useState("");
  const periodList = [report.id, ...(report.outcomes ?? []).map((r) => r.id)].join("/");
  const siteTotals = sharedPeriods === periodList ? outcomeSummary(report) : [];
  const [add, test] = useState<Parameters<Test>[0]>();
  const [inspect, view] = useState<string[]>([]);
  const [source, review] = useState<Link>();
  const controls = useRef<HTMLDivElement>(null);
  const tests = useRef<HTMLDivElement>(null);
  const sources = useRef<HTMLDivElement>(null);
  const evidence = useRef<HTMLDivElement>(null);
  function jump(panel: HTMLElement | null) {
    panel?.focus({ preventScroll: true });
    panel?.scrollIntoView({ block: "start" });
  }
  const latest = latestRound(report);
  const round = report.rounds.find((r) => r.id === collection) ?? report.rounds[report.rounds.length - 1];
  const current = latest === round;
  const options = report.metrics.groups.filter((g) => g.round_id === round.id);
  const group = options.find((g) => g.key === key) ?? options[0];
  const eligibleIds = new Set(options.flatMap((g) => g.questions.flatMap((q) => q.answers)));
  const eligible = eligibleIds.size;
  const recorded = report.answers.filter((a) => roundOf(a) === round.id);
  const answers = new Map(report.answers.map((a) => [a.id, a]));
  const shown = inspect.flatMap((id) => answers.get(id) ?? []);
  const baselines = report.rounds
    .slice(0, report.rounds.indexOf(round))
    .reverse()
    .map((r) => ({ reference: report, round: r, label: r.name, value: r.id }));
  if (previous && report.url && previous.url === report.url && previous.answers.length) {
    baselines.push(
      ...[...previous.rounds].reverse().map((r) => ({
        reference: previous,
        round: r,
        label: "Previous audit · " + r.name,
        value: "prior-" + r.id,
      }))
    );
  }
  const baseline = baselines.find((b) => b.value === refId) ?? baselines[0];
  const prior = baseline?.reference.metrics.groups.find(
    (g) => g.key === group?.key && g.round_id === baseline.round.id
  );
  const plan = report.benchmark;
  const reasons = plan ? questionReasons(report, plan) : [];
  const neutralQuestions = plan?.questions.filter((_, i) => !reasons[i]);
  const next =
    neutralQuestions?.find(
      (q) =>
        !recorded.some(
          (a) =>
            a.prompt === q.prompt &&
            a.intent === q.intent &&
            a.segment === q.segment &&
            a.brand === plan?.brand
        )
    ) ?? neutralQuestions?.[0];
  const seed = plan
    ? {
        ...(next ?? { intent: "specific" as const, segment: "", prompt: "" }),
        brand: plan.brand,
        competitors: plan.competitors,
      }
    : undefined;
  function active() {
    selectRound("");
    select("");
    compare("");
  }
  function choose(next: string) {
    select(next);
    controls.current?.scrollIntoView({ block: "start" });
  }
  function startAnswer(a: Parameters<Test>[0]) {
    view([]);
    test(a);
  }
  const focus = shown[0];
  const shortcuts = (
    <div className="sl-actions geo-shortcuts">
      <a className="sl-link" href={reportLink(report.id, "monitor")}>
        <ChartNoAxesCombined size={16} /> Daily monitor
        {report.trends.unread > 0 ? " · " + report.trends.unread + " unread" : ""}
      </a>
      {report.url && (!report.demo || !!report.outcomes?.length) && (
        <button className="sl-link" onClick={() => showOutcomes(true)}>
          <ChartNoAxesCombined size={16} />
          Site outcomes
        </button>
      )}
      {group && (
        <button className="sl-link" onClick={() => jump(sources.current)}>
          <Quote size={15} />
          Cited sources
        </button>
      )}
      <button className="sl-link" onClick={() => jump(evidence.current)}>
        <BookOpenCheck size={16} />
        Check page evidence
      </button>
      {!report.demo && current && (
        <button className="sl-link" onClick={() => jump(tests.current)}>
          <ListChecks size={16} />
          Questions &amp; imports
        </button>
      )}
    </div>
  );
  return (
    <>
      <div className="geo-display sl-stack">
        <div className="sl-between geo-toolbar" ref={controls}>
          <div>
            <h2>AI visibility</h2>
            <p className="sl-small">
              {report.demo
                ? "Fictional replies and reviews"
                : group
                  ? "Observed answers · Separate from page readiness"
                  : plan
                    ? "Tracking " + [plan.brand, ...plan.competitors].join(" · ")
                    : "Generative engine optimization · Recorded answers"}
            </p>
          </div>
          <div className="sl-actions">
            {!report.demo && (
              <button className="sl-link" disabled={busy} onClick={() => configure(true)}>
                <Settings2 size={15} />
                Brand settings
              </button>
            )}
            {group && (
              <button
                className="sl-link"
                onClick={() => exportGeo(report, round, group, prior, baseline?.label, siteTotals)}
              >
                <Download size={15} />
                Export GEO
              </button>
            )}
            {!report.demo && current && (
              <>
                {recorded.length > 0 && (
                  <button className="sl-btn" disabled={busy} onClick={() => start(true)}>
                    <CalendarPlus size={16} />
                    New round
                  </button>
                )}
                <button
                  className="sl-btn primary"
                  disabled={busy}
                  onClick={() => startAnswer(seed ?? "specific")}
                >
                  <MessageSquarePlus size={16} />
                  Add answer
                </button>
              </>
            )}
            {!current && !(report.demo && round.scheduled) && (
              <button
                className="sl-btn"
                onClick={() => {
                  active();
                  selectRound(latest.id);
                }}
              >
                {round.scheduled ? "Manual tests" : "Back to active round"} <ArrowRight size={15} />
              </button>
            )}
          </div>
        </div>
        {!report.url && (
          <Notice>
            This draft stays local. Answers measure the existing brand. An unpublished draft has no official
            domain for citation checks.
          </Notice>
        )}
        {group && (
          <div className="sl-card geo-board">
            <div className="sl-between">
              <h3>
                {group.brand} <span>· {group.engine}</span>
              </h3>
              <span className="sl-small">
                {round.name} · {group.samples}{" "}
                {group.samples === 1 ? "unprompted reply" : "unprompted replies"} · {group.questions.length}{" "}
                {group.questions.length === 1 ? "question" : "questions"}
              </span>
            </div>
            <Metrics group={group} />
            <Destinations key={group.round_id + group.key} report={report} group={group} open={view} />
          </div>
        )}
        {(report.rounds.length > 1 || group || baseline) && (
          <div className="geo-controls">
            <label>
              Round
              <select
                value={round.id}
                onChange={(e) => {
                  selectRound(e.target.value);
                  compare("");
                }}
              >
                {[...report.rounds].reverse().map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name}
                    {r.id === latest.id ? " · Active" : ""}
                  </option>
                ))}
              </select>
            </label>
            {group && (
              <label>
                Model and test settings
                <select value={group.key} onChange={(e) => select(e.target.value)}>
                  {options.map((g) => (
                    <option key={g.key} value={g.key}>
                      {cohort(g)}
                      {options.some((other) => other.engine === g.engine && other.key !== g.key)
                        ? " · " + g.names.map((n) => n.name).join(", ")
                        : ""}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {baseline && (
              <label>
                Compare with
                <select value={baseline.value} onChange={(e) => compare(e.target.value)}>
                  {baselines.map((b) => (
                    <option key={b.value} value={b.value}>
                      {b.label}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
        )}
        {report.identity && (
          <div className="sl-small geo-round-note">
            <strong>{report.identity.brand} matching</strong>
            {!!report.identity.aliases.length &&
              " · Alternate spellings for this brand · " + report.identity.aliases.join(", ")}
            {!!report.identity.domains.length &&
              " · Additional project sites · " + report.identity.domains.join(", ")}
          </div>
        )}
        {round.note && (
          <p className="sl-small geo-round-note">
            <strong>{round.name}</strong> · {round.note}
          </p>
        )}
        {group ? (
          <>
            <div className="sl-between geo-context">
              <p className="sl-small">
                Tracked names · {group.names.map((n) => n.name).join(", ")}. Small samples vary.
              </p>
              {shortcuts}
            </div>
            {baseline &&
              (prior ? (
                <Comparison group={group} prior={prior} label={baseline.label} open={view} />
              ) : (
                <p className="sl-small">
                  No matching group in {baseline.label}. Check the model, search setting, context, method and
                  tracked names, including alternate spellings and sites.
                </p>
              ))}
            <div className="geo-work">
              <div className="sl-stack">
                <Questions key={group.round_id + group.key} group={group} open={view} answers={answers} />
                {options.length > 1 && <OtherGroups options={options} group={group} select={choose} />}
                <IntentTable group={group} />
              </div>
              <div className="sl-stack">
                <BrandPresence group={group} explore={() => showDemand(true)} />
                <div ref={sources} tabIndex={-1} className="geo-jump">
                  <SourceList
                    key={group.round_id + group.key}
                    report={report}
                    group={group}
                    answers={answers}
                    review={review}
                    open={view}
                  />
                </div>
                <CitationMix
                  key={"mix-" + group.round_id + group.key}
                  group={group}
                  answers={answers}
                  review={review}
                  open={view}
                />
              </div>
            </div>
          </>
        ) : (
          <>
            <Empty report={report} round={round} recorded={recorded} test={startAnswer} />
            {shortcuts}
          </>
        )}
        {recorded.length > eligible && (
          <div className="sl-small">
            {recorded.length - eligible}{" "}
            {recorded.length - eligible === 1 ? "reply excluded" : "replies excluded"} from discovery in this
            round. Questions naming the brand, site or a tracked competitor and Other questions stay in{" "}
            <a className="sl-link" href={reportLink(report.id, "answers")}>
              Answers
            </a>
            .{" "}
            <button
              className="sl-link"
              onClick={() => view(recorded.filter((a) => !eligibleIds.has(a.id)).map((a) => a.id))}
            >
              Review excluded replies
            </button>
          </div>
        )}
        <OutcomeCard
          report={report}
          open={() => showOutcomes(true)}
          included={!!siteTotals.length}
          share={(checked) => includePeriods(checked ? periodList : "")}
        />
        <div ref={evidence} tabIndex={-1} className="geo-jump">
          <GeoCoverage
            key={round.id + (group?.key || "")}
            report={report}
            group={group}
            active={current}
            open={view}
            test={startAnswer}
          />
        </div>
        {!report.demo && current && baseline && (
          <RetestQueue
            reference={baseline.reference}
            baseline={baseline.round}
            test={startAnswer}
            active={options}
          />
        )}
        {!report.demo && current && (
          <div ref={tests} tabIndex={-1} className="geo-benchmark geo-jump">
            <Benchmark {...props} test={startAnswer} />
          </div>
        )}
        <div className="sl-between">
          <a className="sl-link" href={reportLink(report.id, "answers")}>
            All answers &amp; reviews <ArrowRight size={15} />
          </a>
          <a className="sl-link" href={reportLink(report.id, "research")}>
            Inspect outside sources <ArrowRight size={15} />
          </a>
        </div>
        <details className="geo-method">
          <summary>How GEO is measured</summary>
          <p>
            Each reply counts once, including repeats. We separate models, collection methods, search
            settings, test contexts and tracked names. An unknown setting means the person importing it didn’t
            specify. Use a consistent label for every test.
          </p>
          <p>
            A mention is a name in the prose. A citation links the audited domain. Only a human review can
            mark a recommendation. We exclude questions that already name the brand, official domain or
            tracked rival, plus Other questions. Unknown site-link results and unreviewed recommendations have
            no effect on those rates.
          </p>
          <p>
            Inline sentence words are split between the linked URLs. Position weighting gives earlier
            sentences more credit. This estimates the amount of linked text and cannot tell whether the source
            is correct or caused a recommendation.
          </p>
          <SourceLinks ids={["geo", "earned", "bias"]} settings={props.settings} />
        </details>
        {outcomes && (
          <GeoOutcomes {...props} close={() => showOutcomes(false)} active={current} test={startAnswer} />
        )}
        {identity && <GeoIdentity {...props} initial={group?.brand} close={() => configure(false)} />}
        {newRound && (
          <RoundForm
            {...props}
            close={() => {
              start(false);
              active();
            }}
          />
        )}
        {add && (
          <AddAnswer
            {...props}
            initial={add}
            close={() => {
              test(undefined);
              active();
              selectRound(latest.id);
            }}
          />
        )}
        {focus && (
          <AnswerDialog
            {...props}
            key={inspect.join("-")}
            answers={shown}
            repeat={startAnswer}
            close={() => view([])}
          />
        )}
        {source && <SourceReview {...props} link={source} close={() => review(undefined)} />}
      </div>
      {demand && group && <GeoDemand {...props} group={group} open={view} close={() => showDemand(false)} />}
      <GeoPrint
        report={report}
        round={round}
        group={group}
        prior={prior}
        label={baseline?.label || ""}
        siteTotals={siteTotals}
        answers={answers}
      />
    </>
  );
}
