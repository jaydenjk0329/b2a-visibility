import { useRef, useState, type FormEvent } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  Bot,
  Download,
  FilePenLine,
  FileText,
  Globe2,
  LoaderCircle,
  Search,
  Upload,
} from "lucide-react";
import { api, base, dateText, download, message } from "./model";
import { CopyButton, Notice, StatusPill } from "./UI";

interface Decision {
  agent: string;
  purpose: string;
  allowed: boolean;
  group: string;
  line: number | null;
  rule: string;
  reason: string;
  scored: boolean;
}
interface Result {
  target: string;
  path: string;
  location: string;
  resolved: string;
  mode: "live" | "preview";
  status: number | null;
  checked_at: string;
  warnings: string[];
  sitemaps: string[];
  rules: string;
  decisions: Decision[];
  error: string;
}
const sample = `User-agent: *
Disallow: /account/
Disallow: /shop/
Allow: /shop/bags/

User-agent: OAI-SearchBot
Disallow: /shop/

User-agent: GPTBot
Disallow: /`;
const docs = [
  ["OpenAI bots", "https://developers.openai.com/api/docs/bots"],
  ["Google rules", "https://developers.google.com/crawling/docs/robots-txt/robots-txt-spec"],
  ["Perplexity crawlers", "https://docs.perplexity.ai/docs/resources/perplexity-crawlers"],
  ["Robots standard", "https://www.rfc-editor.org/rfc/rfc9309.html"],
];

function DecisionList({ result, baseline }: { result: Result; baseline?: Result }) {
  const blocked = result.decisions.filter((d) => !d.allowed && d.scored).map((d) => d.agent);
  const compare =
    baseline?.target === result.target && result.mode === "preview" && !baseline.error ? baseline : undefined;
  return (
    <section className="sl-card sl-stack robot-decisions">
      <div>
        <div className="sl-between">
          <span className="kicker">
            {result.mode === "live" ? "Published file" : "Rules preview"}
            {result.status ? " · HTTP " + result.status : ""}
          </span>
          <span className="sl-small">{dateText(result.checked_at)}</span>
        </div>
        <h2>
          {result.error
            ? "Access unknown"
            : blocked.length
              ? "Search access restricted"
              : "Both scored search crawlers allowed"}
        </h2>
        <p className="sl-small">
          Testing <strong>{result.target}</strong>
        </p>
      </div>
      {result.error && <Notice error>{result.error}</Notice>}
      {(result.status === 404 || result.status === 410) && (
        <Notice>
          No file was found at this address. The checker applies no path restrictions. A site can still block
          visits through other controls.
        </Notice>
      )}
      {result.resolved !== result.location && (
        <p className="sl-small">
          File redirected to {result.resolved}. The rules apply to the original site.
        </p>
      )}
      {!!result.warnings.length && (
        <Notice>
          {result.warnings.map((w) => (
            <div key={w}>{w}</div>
          ))}
        </Notice>
      )}
      {compare && (
        <p className="sl-small">
          Comparing your preview with the published file checked at {dateText(compare.checked_at)}. Nothing
          was published.
        </p>
      )}
      {result.decisions.map((d) => {
        const before = compare?.decisions.find((b) => b.agent === d.agent);
        return (
          <div className="robot-decision" key={d.agent}>
            <div className="sl-between">
              <div>
                <strong>{d.agent}</strong>
                <p className="sl-small">
                  {d.purpose}
                  {!d.scored && " · unscored"}
                </p>
              </div>
              <div className="sl-inline">
                {before && before.allowed !== d.allowed && (
                  <span className="sl-small">Was {before.allowed ? "allowed" : "blocked"}</span>
                )}
                <StatusPill
                  status={d.scored ? (d.allowed ? "pass" : "gap") : "unknown"}
                  text={d.allowed ? "Allowed" : "Blocked"}
                />
              </div>
            </div>
            {d.rule && (
              <div className="robot-line">
                <span>{d.line ? "Line " + d.line : "Rule"}</span>
                <code>{d.rule}</code>
              </div>
            )}
            <p className="sl-small">
              {d.group && (
                <>
                  Group <code>{d.group}</code> ·{" "}
                </>
              )}
              {d.reason}
            </p>
          </div>
        );
      })}
      {blocked.length > 0 && (
        <Notice>
          Check the matching rules for {blocked.join(" and ")}. If this page should be public, test a narrow
          exception and recheck private paths before publishing a change.
        </Notice>
      )}
      {!!result.sitemaps.length && (
        <details>
          <summary>Sitemaps listed ({result.sitemaps.length})</summary>
          {result.sitemaps.map((url) => (
            <p className="sl-small" key={url}>
              {url}
            </p>
          ))}
        </details>
      )}
      {result.mode === "live" && (
        <a className="sl-link" href={result.location} rel="noopener noreferrer" target="_blank">
          Open published robots.txt <ArrowUpRight size={15} />
        </a>
      )}
    </section>
  );
}

export default function Robots({ initialURL = "" }: { initialURL?: string }) {
  const [url, setURL] = useState(initialURL);
  const [path, setPath] = useState("");
  const [rules, setRules] = useState("");
  const [live, setLive] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<Result>();
  const [baseline, setBaseline] = useState<Result>();
  const editor = useRef<HTMLTextAreaElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  async function fromFile(file?: File) {
    if (!file) return;
    reset();
    if (file.size > 512000) {
      setError("Choose a robots.txt file up to 500 KiB.");
      return;
    }
    setBusy(true);
    try {
      preview(new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer()));
    } catch {
      setError("Couldn’t read that file. Use a plain UTF-8 text file or paste the rules.");
    } finally {
      setBusy(false);
    }
  }
  function reset() {
    setResult(undefined);
    setError("");
  }
  function preview(text: string) {
    reset();
    setLive(false);
    setRules(text);
    requestAnimationFrame(() => editor.current?.focus());
  }
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    reset();
    setBusy(true);
    try {
      const next = await api<Result>(base + "/robots", {
        method: "POST",
        body: { url, path: path.trim(), rules: live ? null : rules },
      });
      if (live) setBaseline(next);
      setResult(next);
      requestAnimationFrame(() => {
        if (matchMedia("(max-width: 830px)").matches)
          document.getElementById("robot-output")?.scrollIntoView({ block: "start" });
      });
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="sl-width sl-page sl-stack robots-page">
      <div>
        <div className="kicker">
          <Bot size={18} /> Crawler access
        </div>
        <h1>robots.txt checker</h1>
        <p className="sl-sub">
          See which crawlers can visit a page and the rule that decides it. Try edits without changing the
          live file.
        </p>
      </div>
      <div className="robot-layout">
        <div className="sl-stack">
          <form className="sl-card sl-stack" onSubmit={submit}>
            <fieldset disabled={busy} className="sl-stack">
              <div className="sl-switch" role="group" aria-label="Rules source">
                <button
                  type="button"
                  aria-pressed={live}
                  onClick={() => {
                    if (!live) {
                      setLive(true);
                      reset();
                    }
                  }}
                >
                  <Globe2 size={16} />
                  Live file
                </button>
                <button
                  type="button"
                  aria-pressed={!live}
                  onClick={() => {
                    if (live) preview(rules);
                  }}
                >
                  <FileText size={16} />
                  Paste rules
                </button>
              </div>
              <label>
                Page or robots.txt URL {!live && <small>optional</small>}
                <input
                  type="text"
                  inputMode="url"
                  autoCapitalize="none"
                  spellCheck={false}
                  value={url}
                  required={live}
                  maxLength={2500}
                  placeholder="example.com/shop/bags"
                  onChange={(e) => {
                    reset();
                    setURL(e.target.value);
                  }}
                />
              </label>
              <label>
                Path to test <small>optional</small>
                <input
                  value={path}
                  maxLength={2200}
                  placeholder="/shop/bags"
                  autoCapitalize="none"
                  spellCheck={false}
                  onChange={(e) => {
                    reset();
                    setPath(e.target.value);
                  }}
                />
                <span>
                  Leave blank to use the page path. A domain or robots.txt URL defaults to the homepage.
                </span>
              </label>
              {!live && (
                <div>
                  <div className="sl-between">
                    <label htmlFor="rules-editor">Rules to test</label>
                    <input
                      ref={picker}
                      type="file"
                      hidden
                      accept="text/plain,.txt"
                      aria-label="Choose rules file"
                      onChange={(e) => {
                        void fromFile(e.target.files?.[0]);
                        e.target.value = "";
                      }}
                    />
                    <button type="button" className="sl-link" onClick={() => picker.current?.click()}>
                      <Upload size={15} />
                      Load file
                    </button>
                  </div>
                  <textarea
                    id="rules-editor"
                    className="code-area"
                    ref={editor}
                    spellCheck={false}
                    autoCapitalize="none"
                    rows={8}
                    placeholder={"User-agent: *\nDisallow: /private/"}
                    maxLength={512000}
                    value={rules}
                    onChange={(e) => {
                      reset();
                      setRules(e.target.value);
                    }}
                  />
                  <p className="sl-small">
                    {rules.trim()
                      ? "Use the full file so all groups are included."
                      : "An empty file applies no restrictions."}
                  </p>
                </div>
              )}
              {error && <Notice error>{error}</Notice>}
              <div className="sl-between">
                <button className="sl-btn primary" type="submit">
                  {busy ? <LoaderCircle className="spin" size={16} /> : <Search size={16} />}
                  {busy ? "Checking…" : live ? "Check robots.txt" : "Test rules"}
                </button>
                {!rules && (!url || !live) && (
                  <button
                    type="button"
                    className="sl-link"
                    onClick={() => {
                      setURL("store.example/shop/bags/trail");
                      setPath("");
                      preview(sample);
                    }}
                  >
                    Load example
                  </button>
                )}
              </div>
              <p className="sl-small">
                {live
                  ? "Requests the public /robots.txt file only. The target page isn’t fetched."
                  : "Tested on this workspace server. No requests go to the site."}{" "}
                Checks stay out of audit history.
              </p>
            </fieldset>
          </form>
          {result && !result.error && (
            <div className="sl-card sl-stack robot-file">
              {live && result.rules && (
                <details>
                  <summary>View fetched rules</summary>
                  <pre>{result.rules}</pre>
                </details>
              )}
              <div className="sl-actions">
                {live && (
                  <button className="sl-link" onClick={() => preview(result.rules)}>
                    <FilePenLine size={16} />
                    Try edits
                  </button>
                )}
                {result.rules && <CopyButton value={result.rules} label="Copy rules" />}
                {result.rules && (
                  <button
                    className="sl-link"
                    onClick={() => download("robots.txt", result.rules, "text/plain")}
                  >
                    <Download size={15} />
                    Save file
                  </button>
                )}
              </div>
              {!result.target.startsWith("/") && (
                <a className="sl-link" href={"#new&url=" + encodeURIComponent(result.target)}>
                  Audit this page <ArrowRight size={15} />
                </a>
              )}
            </div>
          )}
        </div>
        <div className="sl-stack" id="robot-output" aria-live="polite">
          {result ? (
            <DecisionList result={result} baseline={baseline} />
          ) : (
            <section className="sl-card sl-stack robot-intro">
              <h2>What gets checked</h2>
              <div>
                <strong>Search visibility</strong>
                <p>
                  OAI-SearchBot and Googlebot count toward the page audit. PerplexityBot gets its own separate
                  result.
                </p>
              </div>
              <div>
                <strong>Training preferences</strong>
                <p>GPTBot is independent of ChatGPT search. Keep your preferred training policy.</p>
              </div>
              <div>
                <strong>Which rule wins</strong>
                <p>
                  The checker selects the matching crawler group, then tests the most specific path. An
                  equally specific Allow takes priority over Disallow.
                </p>
              </div>
            </section>
          )}
          <p className="sl-small">
            A robots.txt decision covers the path on this host and protocol. It can’t confirm a real visit,
            firewall access, indexing or a recommendation. Crawlers may cache rules.
          </p>
          <details className="sl-small">
            <summary>What can I confirm after a rule change?</summary>
            <p>
              OpenAI says search rule changes can take about 24 hours. A navigational link can still appear
              after a search opt-out. ChatGPT-User represents a user request and OAI-AdsBot checks submitted
              ads. Neither determines organic search permissions.
            </p>
            <p>
              Compare the time, path and response in your server or CDN logs with OpenAI’s published{" "}
              <a href="https://openai.com/searchbot.json" target="_blank" rel="noopener noreferrer">
                search crawler addresses
              </a>
              . A request for the rules file alone doesn’t show that the page was fetched.
            </p>
          </details>
          <div className="sl-source-links">
            {docs.map(([name, href]) => (
              <a key={name} href={href} target="_blank" rel="noopener noreferrer">
                {name}
                <ArrowUpRight size={14} />
              </a>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
