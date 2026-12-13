import { useState, type FormEvent } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  ChartNoAxesCombined,
  ChevronRight,
  FileText,
  Globe2,
  LoaderCircle,
  Search,
} from "lucide-react";
import {
  api,
  auditPath,
  base,
  dateText,
  emptyBrief,
  message,
  reportLink,
  useResource,
  type Report,
  type Row,
} from "./model";
import { indicators } from "./geo";
import { Loading, Notice } from "./UI";

function ProjectForm({ initialURL }: { initialURL: string }) {
  const [draft, toggle] = useState(false);
  const [busy, working] = useState(false);
  const [error, problem] = useState("");
  async function start(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    const form = new FormData(e.currentTarget);
    const read = (name: string) => String(form.get(name) ?? "").trim();
    const brief = {
      ...emptyBrief,
      brand: read("brand"),
      category: read("category"),
      url: read("url"),
      name: read("name"),
      description: read("description"),
      prompt: read("prompt"),
    };
    const competitors = read("competitors")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    if (competitors.length > 5) return problem("Choose up to five competitors.");
    const origin = location.hash;
    problem("");
    working(true);
    try {
      const item = await api<Report>(base + "/geo", { method: "POST", body: { brief, competitors } });
      if (location.hash === origin) location.hash = reportLink(item.id, "geo");
    } catch (e) {
      problem(message(e));
    } finally {
      working(false);
    }
  }
  return (
    <form className="sl-card sl-stack geo-setup" onSubmit={start} aria-label="Start tracking">
      <h2>Start tracking a brand</h2>
      <fieldset className="sl-stack" disabled={busy}>
        <div className="sl-grid2">
          <label>
            Brand
            <input name="brand" required maxLength={100} placeholder="Fieldwork" />
          </label>
          <label>
            Category
            <input name="category" required maxLength={100} placeholder="Commuter backpacks" />
          </label>
        </div>
        <div className="sl-switch" role="group" aria-label="Page type">
          <button
            type="button"
            aria-pressed={!draft}
            onClick={() => {
              toggle(false);
              problem("");
            }}
          >
            <Globe2 size={16} />
            Website
          </button>
          <button
            type="button"
            aria-pressed={draft}
            onClick={() => {
              toggle(true);
              problem("");
            }}
          >
            <FileText size={16} />
            Draft
          </button>
        </div>
        <fieldset disabled={draft} hidden={draft}>
          <label>
            Website URL
            <input
              required
              name="url"
              type="text"
              inputMode="url"
              maxLength={1500}
              defaultValue={initialURL}
              placeholder="yourstore.com/product"
            />
            <span>We’ll read the page and check citations against its domain.</span>
          </label>
        </fieldset>
        <fieldset disabled={!draft} hidden={!draft} className="sl-stack">
          <label>
            Product or business name
            <input required name="name" maxLength={120} placeholder="Drift 22L Backpack" />
          </label>
          <label>
            Draft copy
            <textarea
              name="description"
              required
              rows={4}
              minLength={10}
              maxLength={8000}
              placeholder="Paste your current copy."
            />
            <span>Drafts can track existing brand mentions. Site citations need a published URL.</span>
          </label>
        </fieldset>
        <label>
          Competitors <small>optional</small>
          <input name="competitors" maxLength={510} placeholder="Junction, Bridge" />
          <span>Up to five names separated by commas.</span>
        </label>
        <label>
          Buyer question <small>optional</small>
          <textarea
            name="prompt"
            maxLength={450}
            minLength={5}
            rows={2}
            placeholder="Which commuter bags fit a 16-inch laptop under $120?"
          />
          <span>Leave brand names out of discovery questions.</span>
        </label>
        {error && <Notice error>{error}</Notice>}
        <div className="sl-between">
          <button className="sl-btn primary" type="submit" disabled={busy}>
            {busy ? (
              <>
                <LoaderCircle size={16} className="spin" />
                Preparing questions…
              </>
            ) : (
              <>
                Create GEO project <ArrowRight size={16} />
              </>
            )}
          </button>
          <span className="sl-small">No model calls at setup</span>
        </div>
      </fieldset>
    </form>
  );
}

function Example() {
  const example = useResource<Report>(auditPath("geo-example"));
  const group = example.data?.metrics.groups[0];
  if (example.error)
    return (
      <Notice error>
        {example.error}{" "}
        <button className="sl-link" onClick={example.retry}>
          Retry
        </button>
      </Notice>
    );
  if (!group) return <Loading>Loading example…</Loading>;
  return (
    <a className="geo-example" href={reportLink("geo-example", "geo")}>
      <span className="sl-between">
        <span className="kicker">Fictional example</span>
        <ArrowUpRight size={19} />
      </span>
      <h2>
        Fieldwork <span>· {group.engine}</span>
      </h2>
      <div className="geo-example-chart">
        {indicators(group.totals)
          .slice(0, 3)
          .map((m) => (
            <div key={m.name}>
              <span>{m.name}</span>
              <span className="geo-blocks" aria-hidden>
                {Array.from({ length: m.total }, (_, i) => (
                  <i key={i} className={i < m.value ? "filled" : ""} />
                ))}
              </span>
              <span>
                {m.value}/{m.total}
              </span>
            </div>
          ))}
      </div>
      <span className="sl-between">
        <span>Explore this GEO report</span>
        <ArrowRight size={18} />
      </span>
    </a>
  );
}

function Projects() {
  const recent = useResource<Row[]>(auditPath());
  const [query, search] = useState("");
  if (recent.error)
    return (
      <Notice error>
        {recent.error}{" "}
        <button className="sl-link" onClick={recent.retry}>
          Retry
        </button>
      </Notice>
    );
  if (!recent.data?.length) return null;
  const rows = recent.data.filter((r) =>
    [r.brand, r.title, r.domain, r.prompt].join(" ").toLowerCase().includes(query.trim().toLowerCase())
  );
  return (
    <section className="sl-stack geo-project-list">
      <div className="sl-between">
        <div>
          <h2>Continue tracking</h2>
          <p className="sl-small">Open GEO for any saved page or draft.</p>
        </div>
        <div className="search-field">
          <Search size={17} />
          <input
            type="search"
            placeholder="Find a brand or page"
            aria-label="Find a brand or page"
            value={query}
            onChange={(e) => search(e.target.value)}
          />
        </div>
      </div>
      <div className="sl-card">
        {rows.map((r) => (
          <a className="geo-project-row" key={r.id} href={reportLink(r.id, r.monitor ? "monitor" : "geo")}>
            <div>
              <h3>
                {r.brand && r.brand !== r.title ? r.brand + " · " : ""}
                {r.title}
              </h3>
              <span className="sl-small">
                {r.domain || "Draft"} · {dateText(r.created_at)}
                {r.monitor && " · Monitor " + (r.monitor.running ? "running" : r.monitor.state)}
                {!!r.monitor?.unread && (
                  <strong className="geo-alert-count">
                    {r.monitor.unread} unread {r.monitor.unread === 1 ? "alert" : "alerts"}
                  </strong>
                )}
              </span>
            </div>
            <span>
              {r.answers
                ? `${r.answers} ${r.answers === 1 ? "answer" : "answers"} · ${r.rounds || 1} ${(r.rounds || 1) === 1 ? "round" : "rounds"}`
                : r.tracked
                  ? r.tracked + " questions ready"
                  : "Set up GEO"}
            </span>
            <ChevronRight size={16} />
          </a>
        ))}
        {!rows.length && <p>No saved project matches this search.</p>}
      </div>
    </section>
  );
}

export default function GeoStart({ initialURL }: { initialURL: string }) {
  return (
    <div className="sl-width sl-page sl-stack geo-home">
      <div className="geo-onboard">
        <section className="geo-opening">
          <div className="kicker">
            <ChartNoAxesCombined size={18} /> Generative engine optimization
          </div>
          <h1>
            Who makes the <em>AI shortlist?</em>
          </h1>
          <p className="sl-sub">
            See which buyer questions bring up your brand, which sources earn links and where a competitor
            appears instead.
          </p>
          <Example />
          <a className="sl-link geo-monitor-link" href={reportLink("monitor-example", "monitor")}>
            Explore seven days of daily monitoring <ArrowRight size={16} />
          </a>
          <p className="sl-small">
            Paste replies from any assistant for free. Connect OpenAI, Perplexity or Claude for paid web
            searches, or test Gemini with search off.
          </p>
        </section>
        <ProjectForm initialURL={initialURL} />
      </div>
      <Projects />
    </div>
  );
}
