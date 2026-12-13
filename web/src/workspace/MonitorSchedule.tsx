import { useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowRight, CalendarCheck, Clock3, LoaderCircle } from "lucide-react";
import { Modal, Notice } from "./UI";
import { api, auditPath, message, reportLink } from "./model";
import type { GeoProps } from "./geo";
import { providerKeys, providerLabel, questionReasons, type Provider } from "./intelligence";
import { stamp, type ScheduleDraft, type ScheduleReview } from "./monitor";

function toggle<T>(list: T[], item: T) {
  return list.includes(item) ? list.filter((v) => v !== item) : [...list, item];
}

export function MonitorSchedule({ report, settings, update, busy, close }: GeoProps & { close: () => void }) {
  const plan = report.benchmark;
  const flags = plan ? questionReasons(report, plan) : [];
  const saved = report.monitor?.draft;
  const available = settings.providers;
  const limit = Math.min(24, settings.monitor_daily_limit);
  const [draft, change] = useState<ScheduleDraft>(() => ({
    questions: flags.flatMap((reason, i) => (reason ? [] : [i])).slice(0, Math.min(limit, 4)),
    providers: saved ? saved.providers.filter((p) => available.includes(p)) : available.slice(0, 1),
    time: saved?.time ?? "08:00",
    zone: saved?.zone ?? (Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC"),
    days: 7,
    first: "next",
  }));
  const [review, setReview] = useState<ScheduleReview>();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [consent, approve] = useState(false);
  const section = useRef<HTMLDivElement>(null);
  const locked = busy || loading;
  const total = draft.questions.length * draft.providers.length;
  const zones =
    (Intl as typeof Intl & { supportedValuesOf?: (key: "timeZone") => string[] }).supportedValuesOf?.(
      "timeZone"
    ) ?? [];
  useEffect(() => {
    if (review) section.current?.focus();
  }, [review]);
  function patch(changes: Partial<ScheduleDraft>) {
    change({ ...draft, ...changes });
    setError("");
    setReview(undefined);
    approve(false);
  }
  async function preview(e: FormEvent) {
    e.preventDefault();
    if (!total || total > limit || locked) return;
    setLoading(true);
    setError("");
    try {
      setReview(
        await api<ScheduleReview>(auditPath(report.id) + "/monitor/preview", { method: "POST", body: draft })
      );
    } catch (e) {
      setError(message(e));
    } finally {
      setLoading(false);
    }
  }
  async function activate() {
    if (locked || !review || !consent) return;
    setError("");
    try {
      const { preview, reviewed_at, max_requests } = review;
      await update("monitor", { draft, preview, reviewed_at, max_requests }, "PUT");
      close();
    } catch (e) {
      setError(message(e));
    }
  }
  return (
    <Modal
      title={review ? "Review daily monitoring" : "Schedule daily monitoring"}
      close={close}
      busy={locked}
      wide
    >
      {review ? (
        <div ref={section} tabIndex={-1} className="sl-stack mo-form">
          <div className="mo-callout">
            <h3 className="sl-inline">
              <CalendarCheck size={18} />
              Up to {review.max_requests} paid API {review.max_requests === 1 ? "request" : "requests"}
            </h3>
            <p>
              {review.daily} per day × {draft.days} {draft.days === 1 ? "day" : "days"} · {draft.zone}
            </p>
            <p className="sl-small">
              Starts {draft.first === "now" ? "on approval" : stamp(review.first_at, draft.zone)}
              {draft.days > 1 && " · Last run " + stamp(review.last_at, draft.zone)}
            </p>
          </div>
          <div>
            <h3>Questions sent to each API</h3>
            <ol>
              {review.prompts.map((prompt, i) => (
                <li key={i}>{prompt}</li>
              ))}
            </ol>
            {draft.providers.map((p) => (
              <p key={p} className="sl-small">
                <strong>{providerLabel[p]}</strong> · {review.models[p]}
              </p>
            ))}
          </div>
          <p>
            Only use questions you can share with these providers. Results are API samples and can differ from
            consumer apps. Gemini runs without search and won’t supply citation data.
          </p>
          <p className="sl-small">
            The workspace allows {review.workspace_limit} scheduled requests per UTC day. Token and search
            fees vary. Keep the Shortlist server running. Missed dates are skipped, and an error pauses the
            schedule after the run.
          </p>
          <label className="mo-check">
            <input type="checkbox" checked={consent} onChange={(e) => approve(e.target.checked)} />I approve
            these requests. The request limit doesn’t cap provider charges.
          </label>
          {error && <Notice error>{error}</Notice>}
          <div className="sl-actions end">
            <button className="sl-btn" disabled={locked} onClick={() => patch({})}>
              Edit schedule
            </button>
            <button className="sl-btn primary" disabled={locked || !consent} onClick={activate}>
              Start daily monitoring <ArrowRight size={16} />
            </button>
          </div>
        </div>
      ) : (
        <form onSubmit={preview} className="sl-stack mo-form">
          {!limit && (
            <Notice>Daily monitoring is disabled on this server. Manual tracking is still available.</Notice>
          )}
          <fieldset disabled={locked}>
            <legend>Choose APIs</legend>
            <div className="sl-grid2">
              {(Object.keys(providerKeys) as Provider[]).map((p) => {
                const ready = available.includes(p);
                return (
                  <label className="mo-check" key={p}>
                    <input
                      type="checkbox"
                      disabled={!ready}
                      checked={draft.providers.includes(p)}
                      onChange={() => patch({ providers: toggle(draft.providers, p) })}
                    />
                    <span>
                      {providerLabel[p]}
                      <small>{ready ? settings.provider_models[p] : providerKeys[p] + " required"}</small>
                    </span>
                  </label>
                );
              })}
            </div>
          </fieldset>
          {available.length < 4 && (
            <p className="sl-small">
              To connect an API, set its key in the server environment and restart Shortlist. Keep keys out of
              questions. You can also paste answers for free in GEO.
            </p>
          )}
          {plan && flags.some((reason) => !reason) ? (
            <fieldset disabled={locked}>
              <legend>Buyer questions for {plan.brand}</legend>
              {plan.questions.map((q, i) => (
                <label key={i} className="mo-check">
                  <input
                    type="checkbox"
                    disabled={!!flags[i]}
                    checked={draft.questions.includes(i)}
                    onChange={() => patch({ questions: toggle(draft.questions, i) })}
                  />
                  <span>
                    {q.prompt}
                    {flags[i] && <small>Excluded · {flags[i]}</small>}
                  </span>
                </label>
              ))}
            </fieldset>
          ) : (
            <Notice>
              Save at least one question that doesn’t name your brand, site or competitors.{" "}
              <a href={reportLink(report.id, "geo")} className="sl-link">
                Set up GEO <ArrowRight size={15} />
              </a>
            </Notice>
          )}
          <fieldset disabled={locked}>
            <legend>Timing</legend>
            <div className="sl-grid2">
              <label>
                Daily time
                <input
                  type="time"
                  required
                  value={draft.time}
                  onChange={(e) => patch({ time: e.target.value })}
                />
              </label>
              <label>
                Time zone
                <input
                  required
                  list="mo-zones"
                  autoComplete="off"
                  placeholder="America/Chicago"
                  value={draft.zone}
                  onChange={(e) => patch({ zone: e.target.value })}
                />
              </label>
              <datalist id="mo-zones">
                <option value="UTC" />
                {zones.map((z) => (
                  <option key={z} value={z} />
                ))}
              </datalist>
              <label>
                First run
                <select
                  value={draft.first}
                  onChange={(e) => patch({ first: e.target.value as ScheduleDraft["first"] })}
                >
                  <option value="next">Next scheduled time</option>
                  <option value="now">On approval, then daily</option>
                </select>
              </label>
              <label>
                Days to run (1–30)
                <input
                  type="number"
                  min={1}
                  max={30}
                  required
                  value={draft.days || ""}
                  onChange={(e) => patch({ days: Number(e.target.value) })}
                />
              </label>
            </div>
          </fieldset>
          {total > limit && (
            <Notice>
              Choose fewer questions or providers. This project allows up to {limit} requests per day.
            </Notice>
          )}
          {error && <Notice error>{error}</Notice>}
          <div className="sl-between">
            <span className="sl-inline">
              <Clock3 size={16} />
              {total} requests/day · {total * draft.days} maximum
            </span>
            <button type="submit" className="sl-btn primary" disabled={!total || locked || total > limit}>
              Preview schedule{" "}
              {loading ? <LoaderCircle size={16} className="spin" /> : <ArrowRight size={16} />}
            </button>
          </div>
          <p className="sl-small">
            Previewing is free. No requests are sent before you approve the dates, prompts and paid request
            limit.
          </p>
        </form>
      )}
    </Modal>
  );
}
