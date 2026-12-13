import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import {
  ArrowLeft,
  ArrowUpRight,
  Check,
  CircleAlert,
  CircleCheck,
  CircleDashed,
  CircleMinus,
  Copy,
  LoaderCircle,
  X,
} from "lucide-react";
import { statuses, type Settings, type Status } from "./model";

export function Loading({ children = "Loading workspace…" }: { children?: ReactNode }) {
  return (
    <div className="sl-loading" role="status">
      <LoaderCircle className="spin" size={20} />
      {children}
    </div>
  );
}
export function Notice({ children, error = false }: { children: ReactNode; error?: boolean }) {
  return (
    <div className={error ? "sl-notice error" : "sl-notice"} role={error ? "alert" : "status"}>
      <CircleAlert size={18} />
      <div>{children}</div>
    </div>
  );
}
export function Unavailable({ error, retry }: { error: string; retry?: () => void }) {
  return (
    <div className="sl-width sl-page narrow">
      <Notice error>{error}</Notice>
      <div className="sl-actions">
        {retry && (
          <button className="sl-btn" onClick={retry}>
            Try again
          </button>
        )}
        <a href="#new" className="sl-link">
          <ArrowLeft size={16} />
          New audit
        </a>
      </div>
    </div>
  );
}

export function Score({ score, size = 76 }: { score: number | null; size?: number }) {
  return (
    <div
      className="score-ring"
      style={{ width: size, height: size, fontSize: size * 0.3 }}
      aria-label={score === null ? "Unscored" : `${score} out of 100 points`}
    >
      <svg viewBox="0 0 100 100" aria-hidden>
        <circle cx="50" cy="50" r="45" fill="none" stroke="#e4ebe4" strokeWidth="8" />
        {score !== null && (
          <circle
            className="arc"
            cx="50"
            cy="50"
            r="45"
            fill="none"
            stroke="currentColor"
            strokeWidth="8"
            strokeLinecap="round"
            pathLength="100"
            strokeDasharray={`${score} 100`}
            transform="rotate(-90 50 50)"
          />
        )}
      </svg>
      <strong>{score ?? "–"}</strong>
      {size > 95 && <small> / 100</small>}
    </div>
  );
}

export function StatusPill({ status, text }: { status: Status; text?: string }) {
  const Icon = { pass: CircleCheck, gap: CircleAlert, partial: CircleMinus, unknown: CircleDashed }[status];
  return (
    <span className={`sl-status ${status}`}>
      <Icon size={15} />
      {text || statuses[status]}
    </span>
  );
}

export function SourceLinks({ ids, settings }: { ids: string[]; settings: Settings }) {
  return (
    <div className="sl-source-links">
      {ids.map((key) => {
        const source = settings.sources[key];
        return (
          source && (
            <a key={key} href={source.url} target="_blank" rel="noopener noreferrer">
              {source.title}
              <ArrowUpRight size={13} />
            </a>
          )
        );
      })}
    </div>
  );
}

export function CopyButton({ value, label = "Copy" }: { value: string; label?: string }) {
  const [state, setState] = useState("");
  useEffect(() => {
    if (!state) return;
    const id = setTimeout(() => setState(""), 2300);
    return () => clearTimeout(id);
  }, [state]);
  return (
    <button
      type="button"
      className="sl-link"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(value);
          setState("Copied");
        } catch {
          setState("Select the text to copy");
        }
      }}
      disabled={!value}
    >
      {state === "Copied" ? <Check size={15} /> : <Copy size={15} />}
      <span aria-live="polite">{state || label}</span>
    </button>
  );
}

// Native modal focus trapping, escape handling and focus restoration.
export function Modal({
  title,
  children,
  close,
  busy = false,
  wide = false,
}: {
  title: string;
  children: ReactNode;
  close: () => void;
  busy?: boolean;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      ref={ref}
      className={wide ? "sl-modal wide" : "sl-modal"}
      aria-labelledby={titleId}
      onCancel={(e) => {
        // Escape dismisses only the top dialog when an evidence view opens another review.
        e.stopPropagation();
        e.preventDefault();
        if (!busy) close();
      }}
      onClick={(e) => {
        if (e.target === ref.current && !busy) close();
      }}
    >
      <div className="sl-stack">
        <div className="sl-between">
          <h2 id={titleId}>{title}</h2>
          <button className="sl-icon" type="button" aria-label="Close" disabled={busy} onClick={close}>
            <X size={19} />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}
