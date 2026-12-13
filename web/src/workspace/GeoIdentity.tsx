import { useState, type FormEvent } from "react";
import { Check } from "lucide-react";
import { Modal, Notice } from "./UI";
import type { GeoProps } from "./geo";
import { lines } from "./intelligence";
import { api, auditPath, message } from "./model";

type Preview = {
  changed: number;
  mentions: number;
  prompted: number;
  cited: number;
  examples: { id: string; prompt: string; engine: string; changes: string[] }[];
  preview: string;
};

function diff(n: number) {
  return n > 0 ? "+" + n : String(n).replace("-", "−");
}

export function GeoIdentity({
  report,
  update,
  busy,
  close,
  initial,
}: GeoProps & { close: () => void; initial?: string }) {
  const saved = report.identity;
  const [brand, track] = useState(
    saved?.brand || initial || report.benchmark?.brand || report.brand || report.answers[0]?.brand || ""
  );
  const [aliases, rename] = useState(saved?.aliases.join("\n") ?? "");
  const [domains, setSites] = useState(saved?.domains.join("\n") ?? "");
  const [preview, show] = useState<Preview>();
  const [loading, work] = useState(false);
  const [error, fail] = useState("");
  const frozen = busy || loading;
  const profile = { brand, aliases: lines(aliases), domains: lines(domains) };
  const reset = !profile.aliases.length && !profile.domains.length;
  const choices = [
    ...new Set(
      [saved?.brand, report.benchmark?.brand, report.brand, ...report.answers.map((a) => a.brand)].filter(
        (n): n is string => !!n
      )
    ),
  ];
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (frozen) return;
    fail("");
    if (preview) {
      try {
        await update("identity", { profile, preview: preview.preview }, "PUT");
        close();
      } catch (e) {
        fail(message(e));
        show(undefined);
      }
      return;
    }
    work(true);
    try {
      show(await api<Preview>(auditPath(report.id) + "/identity/preview", { method: "POST", body: profile }));
    } catch (e) {
      fail(message(e));
    } finally {
      work(false);
    }
  }
  return (
    <Modal title="Brand settings" close={close} busy={frozen}>
      <form
        className="sl-stack"
        onSubmit={submit}
        onChange={() => {
          show(undefined);
          fail("");
        }}
      >
        <p>
          Review how names and links are counted across all rounds of this project. Original replies and
          manual verdicts stay unchanged.
        </p>
        <label>
          Tracked brand
          {choices.length ? (
            <select value={brand} disabled={frozen} onChange={(e) => track(e.target.value)}>
              {choices.map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          ) : (
            <input
              value={brand}
              disabled={frozen}
              required
              maxLength={100}
              onChange={(e) => track(e.target.value)}
            />
          )}
        </label>
        <label>
          Other brand spellings
          <textarea
            value={aliases}
            maxLength={1010}
            rows={3}
            placeholder={"Field Work\nFieldwork Supply"}
            disabled={frozen}
            onChange={(e) => rename(e.target.value)}
          />
          <small>
            One per line, up to ten. Use specific names. Each reply counts once, even if it uses several
            spellings. These rules apply when this is the tracked brand.
          </small>
        </label>
        {report.domain ? (
          <label>
            Additional official sites
            <textarea
              value={domains}
              maxLength={1280}
              rows={2}
              autoCapitalize="off"
              spellCheck={false}
              placeholder="example.co.uk"
              disabled={frozen}
              onChange={(e) => setSites(e.target.value)}
            />
            <small>
              Include only domains you control, up to five, one per line. {report.domain} already counts. Each
              site includes subdomains for every reply in this project. Ownership is self-reported.
            </small>
          </label>
        ) : (
          <p className="sl-small">
            Drafts can track brand names. Use a public URL to measure official site citations.
          </p>
        )}
        <p className="sl-small">
          Prompts that include these names or sites leave the discovery sample. Comparisons require the same
          settings. A live recheck of the same URL carries these rules forward.
        </p>
        {saved && !reset && (
          <button
            className="sl-link"
            type="button"
            disabled={frozen}
            onClick={() => {
              rename("");
              setSites("");
              show(undefined);
              fail("");
            }}
          >
            Clear additional names and sites
          </button>
        )}
        {error && <Notice error>{error}</Notice>}
        {preview && (
          <div className="geo-identity-impact sl-stack" role="status">
            <h3>
              {preview.changed === 1
                ? "1 reply changes"
                : preview.changed
                  ? preview.changed + " replies change"
                  : "No recorded replies change"}
            </h3>
            <p>
              Net changes across all replies, including branded questions. Discovery rates use only eligible
              questions.
            </p>
            <div className="sl-between">
              <span>Brand mentions</span>
              <strong>{diff(preview.mentions)}</strong>
            </div>
            {report.domain && (
              <div className="sl-between">
                <span>Site citations</span>
                <strong>{diff(preview.cited)}</strong>
              </div>
            )}
            <div className="sl-between">
              <span>Prompts naming your brand or site</span>
              <strong>{diff(preview.prompted)}</strong>
            </div>
            {!!preview.examples.length && (
              <details>
                <summary>
                  Review affected replies ({preview.examples.length} of {preview.changed})
                </summary>
                {preview.examples.map((r) => (
                  <p key={r.id}>
                    <strong>{r.engine}</strong> · {r.prompt}
                    <br />
                    {r.changes.join(" / ")}
                  </p>
                ))}
              </details>
            )}
          </div>
        )}
        <div className="sl-actions">
          <button className="sl-btn primary" disabled={frozen || (reset && !saved)}>
            {preview && <Check size={16} />}
            {loading
              ? "Checking replies…"
              : preview
                ? reset
                  ? "Restore original matching"
                  : "Save brand settings"
                : "Preview changes"}
          </button>
          <button className="sl-btn" disabled={frozen} type="button" onClick={close}>
            Cancel
          </button>
        </div>
      </form>
    </Modal>
  );
}
