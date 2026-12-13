import { useState, type FormEvent } from "react";
import { ArrowRight, Brain, Check, ChevronRight, FileText, Globe2, LoaderCircle } from "lucide-react";
import { Avatar } from "../Avatar";
import { type Run } from "../Timeline";
import { THEME, THEME_LIST, setTheme } from "../theme";
import {
  api,
  auditPath,
  dateText,
  message,
  reportLink,
  useResource,
  type Report,
  type Row,
  type Settings,
} from "./model";
import { Loading, Notice, Unavailable } from "./UI";

interface Props {
  id: string;
  settings: Settings;
}
const worlds = ["Normal conditions", "COVID-19 (2020)", "A recession", "Holiday rush"];
const example = {
  name: "Oat milk latte",
  price: "$5.50",
  description:
    "Our house oat milk latte pairs two shots of espresso with steamed oat milk. Available hot or iced in 12 oz or 16 oz. Add caramel for 75 cents. Order at the counter or ahead online for pickup.",
};

function ShopperForm({ report, settings }: { report?: Report; settings: Settings }) {
  const [draft, setDraft] = useState(false);
  const [url, setUrl] = useState("");
  const [copy, setCopy] = useState({ name: "", price: "", description: "" });
  const [prompt, setPrompt] = useState(report?.brief.prompt || "");
  const [context, setContext] = useState("");
  const [world, setWorld] = useState("");
  const [director, setDirector] = useState(false);
  const [model, setModel] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const models = useResource<string[]>(settings.shoppers ? "/api/models" : undefined);
  const audits = useResource<Row[]>(auditPath());
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    const origin = location.hash;
    try {
      if (!settings.shoppers) {
        if (report) {
          location.hash = reportLink(report.id, "answers");
          return;
        }
        const audit = await api<Report>(auditPath(), {
          method: "POST",
          body: { ...(draft ? copy : { url }), prompt },
        });
        if (location.hash === origin) location.hash = reportLink(audit.id);
        return;
      }
      const target = report ? { audit_id: report.id } : draft ? { ...copy, url } : { url };
      const data = await api<{ id: string }>("/api/sims", {
        method: "POST",
        body: {
          ...target,
          buyer_prompt: prompt,
          context,
          world,
          director,
          models: model ? [model] : [],
        },
      });
      if (location.hash === origin) location.hash = `#sim=${data.id}`;
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="sl-card sl-stack shopper-form" onSubmit={submit}>
      <h2>Set up a shopper test</h2>
      {!settings.shoppers && (
        <Notice>
          Shopper tests use paid models. Set <code>ANTHROPIC_API_KEY</code> on the server and restart it to
          run a panel. You can audit your offer and check pasted answers for free.
        </Notice>
      )}
      <fieldset className="sl-stack" disabled={busy}>
        {(report || !!audits.data?.length) && (
          <label>
            Start from an audit
            <select
              value={report?.id || ""}
              onChange={(e) => {
                location.hash = `#shoppers${e.target.value ? "=" + e.target.value : ""}`;
              }}
            >
              <option value="">Use another page or description</option>
              {(audits.data || []).map((a) => (
                <option key={a.id} value={a.id}>
                  {a.title} · {dateText(a.created_at)}
                </option>
              ))}
            </select>
          </label>
        )}
        {report ? (
          <div className="sl-tip">
            <h3>{report.title}</h3>
            <p>{report.url || "Shoppers will browse a local page made from the saved draft."}</p>
            <a className="sl-link" href={reportLink(report.id)}>
              Back to audit <ArrowRight size={14} />
            </a>
          </div>
        ) : (
          <>
            <div className="sl-switch" role="group" aria-label="Shopper test target">
              <button type="button" aria-pressed={!draft} onClick={() => setDraft(false)}>
                <Globe2 size={16} /> Website
              </button>
              <button type="button" aria-pressed={draft} onClick={() => setDraft(true)}>
                <FileText size={16} /> Description
              </button>
            </div>
            {draft && (
              <>
                <div className="sl-grid2 price-fields">
                  <label>
                    Name
                    <input
                      required={!settings.shoppers}
                      maxLength={120}
                      value={copy.name}
                      onChange={(e) => setCopy({ ...copy, name: e.target.value })}
                    />
                  </label>
                  <label>
                    Price
                    <input
                      maxLength={60}
                      value={copy.price}
                      onChange={(e) => setCopy({ ...copy, price: e.target.value })}
                    />
                  </label>
                </div>
                <div>
                  <div className="sl-between">
                    <label htmlFor="shop-desc">Description</label>
                    <button
                      className="sl-link"
                      type="button"
                      onClick={() => {
                        setCopy(example);
                        setUrl("");
                      }}
                    >
                      Use example
                    </button>
                  </div>
                  <textarea
                    id="shop-desc"
                    rows={4}
                    minLength={10}
                    maxLength={8000}
                    required
                    value={copy.description}
                    onChange={(e) => setCopy({ ...copy, description: e.target.value })}
                  />
                </div>
              </>
            )}
            {(!draft || settings.shoppers) && (
              <label>
                Website URL {draft && <small>optional</small>}
                <input
                  inputMode="url"
                  placeholder="yourstore.com/product"
                  required={!draft}
                  value={url}
                  maxLength={1500}
                  onChange={(e) => setUrl(e.target.value)}
                />
                {draft && (
                  <span>
                    Without a URL we may use web search to find the product. To test a draft exactly as
                    written, audit it first.
                  </span>
                )}
              </label>
            )}
            {!draft && settings.shoppers && (
              <button
                type="button"
                className="sl-link"
                onClick={() => setUrl("http://127.0.0.1:4620/api/product/B09LHS6RGF.html")}
              >
                Use the local sample listing
              </button>
            )}
          </>
        )}
        <label>
          Task for the AI shopping agents <small>optional</small>
          <textarea
            rows={3}
            maxLength={450}
            value={prompt}
            readOnly={!!report && !settings.shoppers}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Find a durable commuter backpack for less than $120."
          />
          <span>
            Keep the same question across models. Simulated customers also bring individual goals and budgets.
          </span>
        </label>
        {settings.shoppers && (
          <details>
            <summary>Models, scenario and test settings</summary>
            <div className="sl-stack">
              <div className="sl-grid2">
                <label>
                  Customer models
                  <select value={model} onChange={(e) => setModel(e.target.value)}>
                    <option value="">All configured</option>
                    {models.data?.map((m) => (
                      <option key={m}>{m}</option>
                    ))}
                  </select>
                </label>
                <label>
                  Scenario
                  <select value={world} onChange={(e) => setWorld(e.target.value)}>
                    {worlds.map((w, i) => (
                      <option key={w} value={i ? w : ""}>
                        {w}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              {models.error && <Notice error>{models.error}</Notice>}
              <label>
                What changed? <small>optional</small>
                <textarea
                  value={context}
                  onChange={(e) => setContext(e.target.value)}
                  rows={2}
                  maxLength={1000}
                  placeholder="We now offer a 30-day return window."
                />
              </label>
              <label className="sl-checkbox">
                <input type="checkbox" checked={director} onChange={(e) => setDirector(e.target.checked)} />
                Let the experimental director coordinate the test
              </label>
              <p className="sl-small">
                The customer model selector applies to simulated people. Shopping agents can use every
                configured model family. The director can make additional paid calls.
              </p>
            </div>
          </details>
        )}
        {settings.shoppers ? (
          <>
            <p className="sl-small">
              Building the panel uses paid model calls. Review and edit the panel before visits begin. Site
              content and screenshots may be sent to configured providers.
            </p>
            <button className="sl-btn primary" type="submit">
              {busy && <LoaderCircle className="spin" size={16} />}Build paid test panel{" "}
              <ArrowRight size={17} />
            </button>
          </>
        ) : report ? (
          <a className="sl-link" href={reportLink(report.id, "answers")}>
            Test pasted answers for free
            <ArrowRight size={16} />
          </a>
        ) : (
          <button type="submit" className="sl-btn primary">
            {busy && <LoaderCircle className="spin" size={16} />}
            {draft ? "Run a free draft audit" : "Run a free page audit"}
            <ArrowRight size={16} />
          </button>
        )}
      </fieldset>
      {error && <Notice error>{error}</Notice>}
    </form>
  );
}

function Runs() {
  const tests = useResource<(Run & { audit_id?: string })[]>("/api/sims");
  return (
    <div className="sl-stack">
      <div className="sl-between">
        <h2>Past tests</h2>
        <button className="sl-link" onClick={tests.retry}>
          Refresh
        </button>
      </div>
      {tests.error && <Notice error>{tests.error}</Notice>}
      {tests.data &&
        (tests.data.length ? (
          <div className="sl-card">
            {tests.data.map((r) => (
              <a key={r.id} href={`#sim=${r.id}`} className="test-row">
                <div>
                  <h3>{r.name || r.host}</h3>
                  <span className="sl-small">
                    Round {r.round + 1} ·{" "}
                    {r.status === "done"
                      ? `${r.bought}/${r.of} would buy · ${r.agents_bought || 0}/${r.agents_of || 0} agents`
                      : r.status.replace(/_/g, " ")}
                  </span>
                </div>
                <ChevronRight size={17} />
              </a>
            ))}
          </div>
        ) : (
          <p className="sl-small">Your first shopper test will appear here.</p>
        ))}
    </div>
  );
}

export default function Shoppers({ id, settings }: Props) {
  const audit = useResource<Report>(id ? auditPath(id) : undefined);
  if (audit.error || audit.data?.demo)
    return <Unavailable error={audit.error || "Use a saved audit to set up a test."} />;
  if (id && !audit.data) return <Loading />;
  return (
    <div className="sl-width sl-page sl-stack">
      <header className="sl-between">
        <div>
          <h1>Shopper tests</h1>
          <p className="sl-sub">
            Watch a simulated panel try your offer. Trace each decision back to the page.
          </p>
        </div>
        <a className="sl-btn" href="#memory">
          <Brain size={17} />
          Panel memory
        </a>
      </header>
      <div className="shopper-layout">
        <ShopperForm report={audit.data} settings={settings} />
        <div className="sl-stack">
          <section className="sl-card sl-stack how-panel">
            <div className="avatars" aria-hidden>
              {["price-sensitive", "skeptic", "enthusiast", "quality-first"].map((a, i) => (
                <Avatar
                  key={a}
                  seed={17 + i * 11}
                  archetype={a}
                  age={22 + i * 12}
                  size={53}
                  feeling={i === 2 ? "delighted" : "neutral"}
                />
              ))}
            </div>
            <h3>Review the panel before it browses</h3>
            <p>
              Edit customer profiles and agent instructions. Watch each visit, review moments of hesitation
              and test changes with the same group.
            </p>
            <p className="sl-small">
              Use simulated decisions to plan real experiments. No conversion rate can be inferred from this
              panel.
            </p>
          </section>
          <Runs />
          <div className="sl-between">
            <span className="sl-small">Test replay theme</span>
            <div className="sl-switch">
              {THEME_LIST.map((t) => (
                <button type="button" key={t.id} onClick={() => setTheme(t.id)} aria-pressed={THEME === t.id}>
                  {THEME === t.id && <Check size={14} />}
                  {t.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
