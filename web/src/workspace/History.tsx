import { useState } from "react";
import {
  ArrowRight,
  ChevronRight,
  FileText,
  Globe2,
  History as Clock,
  MessageSquareText,
  Plus,
  Search,
  Trash2,
} from "lucide-react";
import { api, auditPath, dateText, kinds, message, reportLink, useResource, type Row } from "./model";
import { Loading, Modal, Notice, Score, Unavailable } from "./UI";

export function AuditRows({ rows, remove }: { rows: Row[]; remove?: (row: Row) => void }) {
  return (
    <div className="sl-card audit-rows">
      {rows.map((row) => (
        <div key={row.id} className="audit-row">
          <a href={reportLink(row.id)}>
            <Score score={row.summary.score} size={52} />
            <div className="row-owner">
              <h3>{row.title}</h3>
              <span className="sl-small">
                {row.url ? <Globe2 size={13} /> : <FileText size={13} />}
                {row.domain || "Draft"} · {kinds[row.kind]}
              </span>
            </div>
            <span className="row-checks">
              {row.summary.pass}/{row.summary.assessed} passed
            </span>
            <span className="row-answers">
              <MessageSquareText size={15} />
              {row.answers} {row.answers === 1 ? "answer" : "answers"}
            </span>
            <span className="row-when sl-small">{dateText(row.created_at)}</span>
            <ChevronRight size={17} />
          </a>
          {remove && (
            <button
              className="sl-icon delete"
              aria-label={`Delete audit for ${row.title}`}
              onClick={() => remove(row)}
            >
              <Trash2 size={16} />
            </button>
          )}
        </div>
      ))}
    </div>
  );
}

export function History() {
  const { data, error, retry } = useResource<Row[]>(auditPath());
  const [removing, remove] = useState<Row>();
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");
  const [filter, setFilter] = useState("");
  const [type, setType] = useState("all");
  if (error) return <Unavailable error={error} retry={retry} />;
  if (!data) return <Loading />;
  const filtered = data.filter(
    (row) =>
      (type === "all" || !!row.url === (type === "pages")) &&
      [row.title, row.prompt, row.url].join(" ").toLowerCase().includes(filter.toLowerCase().trim())
  );
  async function confirm() {
    if (!removing) return;
    setBusy(true);
    try {
      await api(auditPath(removing.id), { method: "DELETE" });
      remove(undefined);
      retry();
    } catch (e) {
      setFailure(message(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="sl-width sl-page sl-stack">
      <div className="sl-between">
        <div>
          <h1>Audit history</h1>
          <p className="sl-sub">Reports, saved answers and action plans on this server.</p>
        </div>
        <a className="sl-btn primary" href="#new">
          <Plus size={17} /> New audit
        </a>
      </div>
      {data.length > 0 ? (
        <>
          <div className="sl-between history-filter">
            <div className="search-field">
              <Search size={18} />
              <input
                type="search"
                aria-label="Search audits"
                placeholder="Find a page, draft or buyer question"
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
              />
            </div>
            <select aria-label="Filter audits" value={type} onChange={(e) => setType(e.target.value)}>
              <option value="all">All audits</option>
              <option value="pages">Web pages</option>
              <option value="drafts">Drafts</option>
            </select>
          </div>
          <h2 className="sr-only">Saved reports</h2>
          {filtered.length ? (
            <AuditRows
              rows={filtered}
              remove={(row) => {
                setFailure("");
                remove(row);
              }}
            />
          ) : (
            <div className="sl-empty sl-card">
              <h3>No matching audits</h3>
              <button
                className="sl-link"
                onClick={() => {
                  setFilter("");
                  setType("all");
                }}
              >
                Clear filters
              </button>
            </div>
          )}
        </>
      ) : (
        <div className="sl-empty sl-card">
          <Clock size={30} />
          <h2>No audits yet</h2>
          <p>Run a page or draft through the ten checks to save your first report.</p>
          <a href={reportLink("example")} className="sl-link">
            Explore an example <ArrowRight size={16} />
          </a>
        </div>
      )}
      {removing && (
        <Modal title="Delete this audit?" close={() => remove(undefined)} busy={busy}>
          <p>
            This permanently removes <strong>{removing.title}</strong>, its saved answers and its action plan.
            Other audits and shopper tests stay in your workspace.
          </p>
          {failure && <Notice error>{failure}</Notice>}
          <div className="sl-actions end">
            <button className="sl-btn" disabled={busy} onClick={() => remove(undefined)}>
              Cancel
            </button>
            <button className="sl-btn danger" disabled={busy} onClick={confirm}>
              Delete audit
            </button>
          </div>
        </Modal>
      )}
    </div>
  );
}
