import { RevisionGuide } from "./workspace/Revision";
import { useState, type FormEvent } from "react";
import {
  ArrowRight,
  ChevronDown,
  ChevronRight,
  FileText,
  Globe2,
  Link2,
  LoaderCircle,
  ChartNoAxesCombined,
  SlidersHorizontal,
} from "lucide-react";
import {
  api,
  auditPath,
  emptyBrief,
  kinds,
  message,
  reportLink,
  useResource,
  type Brief,
  type Report,
  type Row,
} from "./workspace/model";
import { Loading, Notice, Score, StatusPill } from "./workspace/UI";
import { Backpack, Parcel } from "./workspace/Illustrations";
import { AuditRows } from "./workspace/History";

export function AuditForm({
  previous,
  initialURL = "",
  onBusy,
  mode,
  proposal,
}: {
  previous?: Report;
  proposal?: { description: string; prompt: string };
  initialURL?: string;
  onBusy?: (busy: boolean) => void;
  mode?: "revision" | "edit" | "published";
}) {
  const revision = mode === "revision";
  const published = mode === "published";
  const [brief, setBrief] = useState<Brief>(() => {
    if (!previous) return { ...emptyBrief, url: initialURL };
    if (published)
      return {
        ...emptyBrief,
        previous_id: previous.id,
        url: initialURL,
        kind: previous.kind,
        brand: previous.brand,
        category: previous.category,
        prompt: previous.brief.prompt,
      };
    if (!revision) return { ...previous.brief, previous_id: previous.id };
    const { data } = previous;
    return {
      ...emptyBrief,
      previous_id: previous.id,
      kind: previous.kind,
      name: previous.title.slice(0, 120),
      brand: previous.brand,
      category: previous.category,
      prompt: proposal?.prompt && proposal.prompt.length <= 450 ? proposal.prompt : previous.brief.prompt,
      description: proposal?.description || data.description || data.excerpt || "",
      price: data.price && data.currency ? (data.price + " " + data.currency).slice(0, 60) : "",
    };
  });
  const [draft, setDraft] = useState(revision || (!!previous && !previous.url && !published));
  const [options, setOptions] = useState(!!previous);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const field = (key: keyof Brief) => ({
    value: brief[key],
    onChange: (e: { target: { value: string } }) => setBrief((x) => ({ ...x, [key]: e.target.value })),
  });
  const rulesFile = !draft && !previous && /\/robots\.txt(?:[?#].*)?$/.test(brief.url.trim());
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (rulesFile) {
      location.hash = "#robots&url=" + encodeURIComponent(brief.url.trim());
      return;
    }
    setError("");
    setBusy(true);
    onBusy?.(true);
    const origin = location.hash;
    const body = draft
      ? { ...brief, url: "", source_url: "" }
      : { ...brief, description: "", name: "", price: "" };
    try {
      const audit = await api<Report>(auditPath(), { method: "POST", body });
      if (location.hash === origin) location.hash = reportLink(audit.id);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
      onBusy?.(false);
    }
  }
  const action = (
    <button className="sl-btn primary" type="submit" disabled={busy}>
      {busy ? (
        <>
          <LoaderCircle className="spin" size={18} />
          Checking…
        </>
      ) : (
        <>
          {rulesFile
            ? "Check rules"
            : revision
              ? "Test draft"
              : published
                ? "Check live page"
                : previous
                  ? "Run again"
                  : "Run audit"}
          <ArrowRight size={18} />
        </>
      )}
    </button>
  );
  return (
    <form onSubmit={submit} className="audit-form" aria-label="Run an audit">
      <fieldset disabled={busy}>
        {revision && (
          <p className="sl-small">
            Check the starting text and price before editing. Only include facts you can verify. This saves a
            separate draft and leaves the website untouched.
          </p>
        )}
        {published && (
          <p className="sl-small">
            Enter the public URL to compare what’s live with this draft. Shortlist only reads the page. It
            won’t publish or send your copy.
          </p>
        )}
        {!previous && (
          <div className="sl-switch" role="group" aria-label="Input type">
            <button
              type="button"
              aria-pressed={!draft}
              onClick={() => {
                setDraft(false);
                setError("");
              }}
            >
              <Globe2 size={16} /> Website
            </button>
            <button
              type="button"
              aria-pressed={draft}
              onClick={() => {
                setDraft(true);
                setError("");
              }}
            >
              <FileText size={16} /> Draft copy
            </button>
          </div>
        )}
        {!draft && (
          <div className="url-box">
            <Link2 size={21} />
            <input
              type="text"
              inputMode="url"
              aria-label="Website URL"
              autoComplete="url"
              placeholder="yourstore.com/product"
              spellCheck={false}
              maxLength={1500}
              required
              readOnly={!!previous && !published}
              {...field("url")}
            />
            {!previous && action}
          </div>
        )}
        {draft && (
          <div className="draft-box sl-stack">
            {previous && <RevisionGuide editing report={previous} />}
            <div className="sl-grid2 price-fields">
              <label>
                Product or business name
                <input required placeholder="Drift 22L Backpack" maxLength={120} {...field("name")} />
              </label>
              <label>
                Price <small>optional</small>
                <input placeholder="$98" maxLength={60} {...field("price")} />
              </label>
            </div>
            <label>
              Draft copy
              <textarea
                rows={5}
                required
                minLength={10}
                maxLength={8000}
                placeholder="Paste the description, features and policies a buyer would see."
                {...field("description")}
              />
            </label>
          </div>
        )}
        {!previous && (
          <div className="form-below sl-between">
            <button
              className="sl-link context-toggle"
              type="button"
              aria-expanded={options}
              aria-controls="buyer-context"
              onClick={() => setOptions(!options)}
            >
              <SlidersHorizontal size={16} /> Buyer context{" "}
              {brief.prompt ||
              brief.kind !== "auto" ||
              brief.brand ||
              brief.category ||
              (!draft && brief.source_url) ? (
                <i className="tiny-dot" aria-label="Added" />
              ) : (
                <small>Optional</small>
              )}{" "}
              <ChevronDown size={15} />
            </button>
            {draft && action}
          </div>
        )}
        <div className="sl-stack context-fields" id="buyer-context" hidden={!options}>
          <label>
            What would a buyer ask?
            <textarea
              rows={3}
              maxLength={450}
              {...field("prompt")}
              placeholder="Find a waterproof commuter backpack under $120 that fits a 16-inch laptop with free returns."
            />
            <span>We’ll look for evidence of these requirements in the copy.</span>
          </label>
          <div className="sl-grid2">
            <label>
              Page type
              <select {...field("kind")}>
                {Object.entries(kinds).map(([k, title]) => (
                  <option key={k} value={k}>
                    {title}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Brand
              <input maxLength={100} placeholder="Fieldwork" {...field("brand")} />
            </label>
          </div>
          <label>
            Category
            <input maxLength={100} placeholder="Commuter backpacks" {...field("category")} />
          </label>
          {!draft && (
            <label>
              Outside review URL
              <input
                inputMode="url"
                maxLength={1500}
                placeholder="reviewsite.com/article"
                {...field("source_url")}
              />
              <span>Check a public article on a different domain for the brand name.</span>
            </label>
          )}
          {!previous && options && (
            <button type="submit" className="sl-btn primary" disabled={busy}>
              Run audit with context <ArrowRight size={16} />
            </button>
          )}
        </div>
        {previous && (
          <div className="sl-between">
            <p className="sl-small">Saves a new report for comparison.</p>
            {action}
          </div>
        )}
      </fieldset>
      {busy && (
        <p className="sl-small progress-text" role="status">
          {draft
            ? "Checking your copy…"
            : "Fetching the page, checking crawler rules and comparing the rendered text. You can find the result in History."}
        </p>
      )}
      {error && (
        <Notice error>
          {error}{" "}
          {!draft && !previous && (
            <button
              type="button"
              className="sl-link"
              onClick={() => {
                setDraft(true);
                setError("");
              }}
            >
              Try draft copy
            </button>
          )}
        </Notice>
      )}
    </form>
  );
}

export function Sample() {
  const example = useResource<Report>(auditPath("example"));
  if (example.error)
    return (
      <Notice error>
        {example.error}{" "}
        <button className="sl-link" onClick={example.retry}>
          Try again
        </button>
      </Notice>
    );
  if (!example.data) return <Loading>Loading example…</Loading>;
  const { title, brand, summary } = example.data;
  return (
    <a href={reportLink("example")} className="sample-card sl-card">
      <div className="sample-product">
        <span className="product-icon">
          <Backpack />
        </span>
        <div>
          <span className="sl-small">{brand}</span>
          <h3>{title}</h3>
        </div>
      </div>
      <div className="sample-result">
        <Score score={summary.score} size={64} />
        <div>
          <strong>Page readiness</strong>
          <div className="sl-inline">
            <StatusPill status="pass" text={`${summary.pass} passed`} />
            <StatusPill status="partial" text={`${summary.partial} partial`} />
            <StatusPill status="gap" text={`${summary.gap} gap`} />
          </div>
        </div>
      </div>
      <span className="sl-btn">
        View report <ChevronRight size={17} />
      </span>
    </a>
  );
}

export function Start({ initialURL }: { initialURL?: string }) {
  const recent = useResource<Row[]>(auditPath());
  const [busy, setBusy] = useState(false);
  return (
    <div className="sl-width start-page">
      <div className="sl-hero">
        <section className="hero-copy">
          <div className="kicker">
            <ChartNoAxesCombined size={19} /> GEO · Generative engine optimization
          </div>
          <h1>
            Will AI recommend
            <br />
            <em>your product?</em>
          </h1>
          <p>
            Track the sources assistants cite and where competitors appear instead.{" "}
            <a href={reportLink("monitor-example", "monitor")}>Explore the daily monitor</a>.
          </p>
          <div className="sl-actions geo-home-actions">
            <a
              className="sl-btn primary"
              href={"#geo" + (initialURL ? "&url=" + encodeURIComponent(initialURL) : "")}
            >
              Track AI visibility <ArrowRight size={17} />
            </a>
            <a className="sl-link" href={reportLink("geo-example", "geo")}>
              View GEO example <ChevronRight size={16} />
            </a>
          </div>
          <div className="geo-divider">Check a single page</div>
          <AuditForm initialURL={initialURL} onBusy={setBusy} />
        </section>
        <div className="hero-art">
          <Parcel scanning={busy} />
        </div>
      </div>
      {recent.data?.length ? (
        <section className="home-section">
          <div className="sl-between">
            <h2>Recent audits</h2>
            <a className="sl-link" href="#history">
              View history <ArrowRight size={16} />
            </a>
          </div>
          <AuditRows rows={recent.data.slice(0, 3)} />
          <a className="sl-link" href={reportLink("example")}>
            Explore an example report <ArrowRight size={16} />
          </a>
        </section>
      ) : (
        <section className="home-section">
          <div className="sl-between">
            <h2>Example report</h2>
            <a className="sl-link muted" href="#method">
              How scoring works <ArrowRight size={15} />
            </a>
          </div>
          <Sample />
        </section>
      )}
    </div>
  );
}
