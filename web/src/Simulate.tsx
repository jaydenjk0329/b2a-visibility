import { useEffect, useState } from "react";
import { safeReport } from "./markdown";
import { api, message } from "./workspace/model";
import { isOwnPage } from "./pretty";
import { Avatar, SHIRT, type Feeling } from "./Avatar";
import { C, PANEL } from "./theme";
import { SiteMap, ThoughtStream, ThoughtCard, outcome, outcomeDetail } from "./SiteMap";
import { Timeline } from "./Timeline";
import { Lens } from "./Lens";
import { PersonaEditor, blankPersona } from "./PersonaEditor";
import { CastingLive, ThinkingFeed, type ThinkEvent } from "./CastingLive";
import { Accuracy, Learned, WordOfMouth } from "./Extras";
import type { SimExtras } from "./sim-extras";

export interface Persona { id: string; name: string; age: number; occupation: string; archetype: string; segment: string; share: number; goal: string; budget: string; voice: string; avatar: { seed: number }; model?: string; memory?: string; inherited?: boolean; kind?: "agent"; played_by?: string; model_note?: string; instructions?: string; custom?: boolean; why?: string }
interface SimStep { n: number; url: string; title: string; shot: string | null; blocked?: boolean; cart?: boolean; ordered?: boolean; point?: [number, number]; clicked?: string; thought: string; feeling: Feeling; action: string; target: string }
interface Suggestion { change: string; why: string; where: string; impact: "would make me buy" | "nice to have" }
interface Decision {
  decision: string; rating: number; feeling: Feeling; quote: string; reasons: string[]; missing: string;
  // newer fields (older sims don't have them)
  confidence?: number; first_impression?: string; review?: string; liked?: string[]; disliked?: string[]; would_pay?: string;
  suggestions?: Suggestion[]; stars_after_use?: number | null; memory_version?: number;
  deciding_moment?: string; deciding_step?: number; reconsidered?: string;
  outcome?: "bought" | "bought_unhappy" | "abandoned_cart" | "maybe" | "left"; ordered_step?: number; order_possible?: boolean;
}
export interface Sim extends Partial<SimExtras> {
  id: string; input: { audit_id?: string; buyer_prompt?: string; url: string; name: string; category: string; context: string; world: string; customers: string; director?: boolean };
  thinking?: ThinkEvent[];
  status: "casting" | "awaiting_approval" | "browsing" | "talking" | "analyzing" | "done" | "error"
    | "briefing" | "resuming" | "approved" | "base_models" | "scoring" | "evolving" | "social" | "summarizing"; error: string | null;  // second row: director statuses
  personas: Persona[]; live: Record<string, SimStep[]>; decisions: Record<string, Decision>;
  summary: { agents?: { persona: string; model: string; bought: boolean; decision: string; missing: string; quote: string }[]; buy_rate: number; by_model?: Record<string, { bought: number; of: number }>; rating: number; decisions: Record<string, number>; missing: { persona: string; text: string }[] } | null;
  report: string; steps: { t: string; kind: string; note: string }[]; memory: Record<string, string>; round?: number; parent?: string | null;
  director?: { t: string; tool: string; reason: string; result: string }[]; todos?: { content: string; status: string }[];
  actions?: { fix: string; why: string; audience: "people" | "AI agents" | "both"; who: string[]; page: string; effort: "small" | "medium" | "big" }[];
}

const DEC_COLOR: Record<string, string> = { buy: C.win, "would recommend": C.win, "maybe later": C.mid, "not buy": C.loss, "would complain": C.loss };

const host = (u: string) => u.replace(/^https?:\/\//, "").replace(/\/.*$/, "");

export function SimView({ id }: { id: string }) {
  const [sim, setSim] = useState<Sim | null>(null);
  const [missing, setMissing] = useState(false);
  const [cast, setCast] = useState<Persona[] | null>(null);
  const [editing, setEditing] = useState<{ p: Persona; isNew: boolean } | null>(null);
  const [showWhy, setShowWhy] = useState(false);
  useEffect(() => { if (sim?.status === "awaiting_approval") window.scrollTo({ top: 0, behavior: "smooth" }); }, [sim?.status]);  // the live feed scrolled down
  const [models, setModels] = useState<string[]>([]);
  useEffect(() => { fetch("/api/models").then((r) => r.json()).then(setModels).catch(() => {}); }, []);
  const saveEdit = (p: Persona) => {
    setCast((c) => (c ?? []).some((x) => x.id === p.id) ? (c ?? []).map((x) => (x.id === p.id ? p : x)) : [...(c ?? []), p]);
    setEditing(null);
  };
  const openPersona = (p: Persona) => { location.hash = `#sim=${id}&p=${p.id}`; };
  const [reading, setReading] = useState<string | null>(null);  // whose thought card is open
  const [fix, setFix] = useState("");
  const [tab, setTab] = useState("map");
  const [truth, setTruth] = useState("");
  const [change, setChange] = useState("");
  const [teaching, setTeaching] = useState(false);
  const [taught, setTaught] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  useEffect(() => {
    let alive = true;
    let loading = false;
    const tick = async () => {
      if (!alive || loading) return;
      loading = true;
      try {
        const response = await fetch(`/api/sims/${id}`);
        if (alive && response.status === 404) { setMissing(true); alive = false; return; }
        if (!response.ok) throw new Error("Couldn’t load this test. Retrying…");
        const s: Sim = await response.json();
        if (alive) {
          setSim(s);
          if (s.status === "awaiting_approval") setCast(prev => prev ?? s.personas);
          setError(prev => prev.endsWith("Retrying…") ? "" : prev);
        }
      } catch {
        if (alive) setError("Couldn’t load this test. Retrying…");
      } finally { loading = false; }
    };
    tick();
    const building = !sim || ["casting", "briefing", "resuming"].includes(sim.status);  // stream the agent's reasoning smoothly
    const t = setInterval(() => { if (!sim || !["done", "error"].includes(sim.status)) tick(); }, building ? 600 : 1500);
    return () => { alive = false; clearInterval(t); };
  }, [id, sim?.status]); // eslint-disable-line

  if (missing) return <div className="grid h-[60vh] place-items-center text-center text-white/60"><div><p className="text-[18px]">This test isn't here anymore.</p><a href="#shoppers" className="mt-3 inline-block underline">Start a new test</a></div></div>;
  if (!sim) return <div className="grid h-[60vh] place-items-center font-mono text-white/40">{error || "Loading shopper test…"}</div>;

  async function action<T>(path: string, body: unknown, done: (data: T) => void) {
    if (pending) return;
    setPending(true);
    setError("");
    try {
      const result = await api<T>(`/api/sims/${id}/${path}`, {method: "POST", body});
      done(result);
    } catch (e) { setError(message(e)); }
    finally { setPending(false); }
  }

  function recast() {
    return action("recast", {feedback: fix.trim()}, () => {
      setFix(""); setCast(null); setSim({ ...sim!, status: "casting" });
    });
  }
  async function teach() {
    setTeaching(true);
    await action<{changes: NonNullable<Sim["persona_changes"]>}>("teach", {truth: truth.trim()}, ({changes}) => {
      setTaught(changes.length); setTruth("");
      setSim({ ...sim!, persona_changes: [...(sim!.persona_changes ?? []), ...changes] });
    });
    setTeaching(false);
  }
  function rerun() {
    return action<{id: string}>("rerun", {change: change.trim()}, data => {location.hash = `#sim=${data.id}`;});
  }
  function approve() {
    return action("approve", {personas: cast}, () => setSim({ ...sim!, status: "browsing", personas: cast ?? sim!.personas }));
  }

  const name = sim.input.name || host(sim.input.url);
  const humans = sim.personas.filter((p) => p.kind !== "agent");
  const bots = sim.personas.filter((p) => p.kind === "agent");
  const decided = humans.filter((p) => sim.decisions[p.id]).length;
  const buyers = humans.filter((p) => outcome(sim, p.id) === "bought").length;
  const botsDone = bots.filter((p) => sim.decisions[p.id]).length;
  const botsBought = bots.filter((p) => outcome(sim, p.id) === "bought").length;
  const live = ["browsing", "talking", "analyzing", "done"].includes(sim.status);
  const x = { ...Object.fromEntries(Object.entries({ social: sim.social, evals: sim.evals, persona_changes: sim.persona_changes }).filter(([, v]) => v && (!Array.isArray(v) || v.length))) } as Partial<SimExtras>;
  const unconvinced = humans.filter((p) => sim.decisions[p.id] && outcome(sim, p.id) !== "bought" && sim.decisions[p.id].missing);

  return (
    <div className="mx-auto max-w-[1400px] px-4 pb-16 sm:px-6">
      <div className="flex flex-wrap items-center gap-3 pt-5 text-sm text-white/70">
        <a href="#shoppers" className="hover:underline">← Shopper tests</a>
        {sim.input.audit_id ? <a href={`#audit=${sim.input.audit_id}`} className="underline">View page audit</a>
          : !isOwnPage(sim.input.url) && <a href={`#new&url=${encodeURIComponent(sim.input.url)}`} className="underline">Audit this page</a>}
        {sim.input.buyer_prompt && <span className="max-w-2xl break-words">Buyer request · {sim.input.buyer_prompt}</span>}
      </div>
      {error && <div role="alert" className="sticky top-3 z-40 mt-4 rounded-lg bg-red-50 p-3 text-sm text-red-900">{error}</div>}
      {/* one headline that always says what is happening; once done, the receipt below says it */}
      {sim.status !== "done" && <div className="pt-6 text-center">
        <div className="on-brain font-mono text-[12px] text-white/40">{sim.round ? <span className="mr-2 rounded-full px-2 py-0.5 font-semibold text-black" style={{ background: C.brain }}>round {sim.round + 1} · they remember round {sim.round}</span> : null}{/\/api\/product\//.test(sim.input.url) ? "Amazon listing, rebuilt from the public Amazon Reviews 2023 dataset" : isOwnPage(sim.input.url) ? "Generated product page" : host(sim.input.url)}{sim.input.context ? ` · ${sim.input.context}` : ""}{sim.input.world ? ` · ${sim.input.world}` : ""}</div>
        <h1 className="mt-2 font-serif text-[40px] leading-tight">
          {["casting", "briefing"].includes(sim.status) && <>Casting customers for {name}<span className="animate-pulse">…</span></>}
          {sim.status === "awaiting_approval" && <>Review your test panel</>}
          {sim.status === "browsing" && <>{decided + botsDone} of {sim.personas.length} have decided<span className="animate-pulse">…</span></>}
          {sim.status === "talking" && <><span style={{ color: buyers ? C.win : C.loss }}>{buyers} of {decided}</span> would buy · <span className="text-white/50">now they're posting about it<span className="animate-pulse">…</span></span></>}
          {sim.status === "analyzing" && <><span style={{ color: buyers ? C.win : C.loss }}>{buyers} of {decided}</span> would buy · <span className="text-white/50">writing up why<span className="animate-pulse">…</span></span></>}
          {sim.status === "error" && <span style={{ color: C.loss }}>Something broke</span>}
        </h1>
        {bots.length > 0 && botsDone > 0 && ["talking", "analyzing", "done"].includes(sim.status) && (
          <div className="mt-2 text-[17px]">
            <span className="font-semibold" style={{ color: botsBought / botsDone >= 0.5 ? C.win : botsBought ? C.mid : C.loss }}>{botsBought} of {botsDone} AI shopping agents</span>
            <span className="text-white/60"> would buy for their user</span>
          </div>
        )}
        {sim.summary?.by_model && Object.keys(sim.summary.by_model).length > 1 && (
          <div className="mt-3 flex justify-center gap-2 font-mono text-[12px]">
            {Object.entries(humans.reduce((acc, p) => { const m = p.played_by || p.model || "Claude"; const v = (acc[m] ??= { bought: 0, of: 0 }); if (sim.decisions[p.id]) { v.of++; if (outcome(sim, p.id) === "bought") v.bought++; } return acc; }, {} as Record<string, { bought: number; of: number }>)).filter(([, v]) => v.of).map(([m, v]) => <span key={m} className="rounded-full border border-white/15 px-3 py-1 text-white/70">{m} customers: <b className="text-white">{v.bought}/{v.of}</b> bought</span>)}
          </div>
        )}
        {sim.error && <p className="mt-2 text-[13px]" style={{ color: C.loss }}>{sim.error}</p>}
        <Timeline url={sim.input.url} current={sim.id} />
      </div>}

      {(["casting", "briefing"].includes(sim.status) || (sim.status === "resuming" && !sim.steps.some((x) => x.kind === "approved"))) && (
        <CastingLive events={sim.thinking ?? []} personas={sim.personas} director={!!sim.input.director} />
      )}

      {sim.status === "awaiting_approval" && cast && (
        <div className="mt-10 text-center">
          {!!sim.thinking?.length && (
            <div className="mx-auto mb-8 max-w-3xl text-left">
              <button onClick={() => setShowWhy(!showWhy)} className="flex w-full items-center justify-between rounded-xl border border-white/10 bg-white/[0.03] px-4 py-3 text-[14px] transition hover:border-white/25">
                <span><span className="font-semibold">How these customers were chosen</span><span className="ml-2 text-white/45">the agent's reasoning, step by step</span></span>
                <span className="font-mono text-[12px] text-white/50">{showWhy ? "hide" : "show"}</span>
              </button>
              {showWhy && <div className="rise mt-5"><ThinkingFeed events={sim.thinking} personas={sim.personas} follow={false} /></div>}
            </div>
          )}
          <div className="flex flex-wrap justify-center gap-6">
            {cast.filter((p) => p.kind !== "agent").map((p, i) => (
              <div key={p.id} className="rise group relative w-[164px]" style={{ animationDelay: `${i * 0.06}s` }}>
                <div className="absolute right-2 top-0 z-10 hidden gap-1 group-hover:flex">
                  <button onClick={() => setEditing({ p, isNew: false })} aria-label={`edit ${p.name}`} title="Edit"
                    className="grid h-7 w-7 place-items-center rounded-full border border-white/15 bg-[var(--card)] text-[12px] text-white/70 shadow transition hover:text-white">✎</button>
                  <button onClick={() => setCast(cast.filter((x) => x.id !== p.id))} aria-label={`remove ${p.name}`} title="Remove"
                    className="grid h-7 w-7 place-items-center rounded-full border border-white/15 bg-[var(--card)] text-[14px] text-white/70 shadow transition hover:border-[#f2675b] hover:bg-[#f2675b] hover:text-white">×</button>
                </div>
                <button onClick={() => setEditing({ p, isNew: false })} className="block w-full rounded-2xl px-2 pb-3 pt-1 transition hover:bg-white/[0.04]">
                  <div className="mx-auto w-fit rounded-full transition group-hover:scale-[1.03]" style={{ boxShadow: `0 0 0 3px ${SHIRT[p.archetype] ?? "#8a93b8"}` }}><Avatar seed={p.avatar.seed} archetype={p.archetype} model={p.model} age={p.age} size={96} /></div>
                  <div className="mt-3 text-[15px] font-semibold">{p.name}, {p.age}</div>
                  <div className="font-mono text-[11px]" style={{ color: SHIRT[p.archetype] }}>{p.archetype} · {Math.round(p.share * 100)}%</div>
                  <div className="mt-1 flex flex-wrap justify-center gap-1">
                    {p.model && <span className="rounded-full border border-white/15 px-2 py-0.5 font-mono text-[10px] text-white/60">played by {p.model}</span>}
                    {p.custom && <span className="rounded-full px-2 py-0.5 font-mono text-[10px] font-semibold" style={{ background: `${C.win}22`, color: C.win }}>{p.instructions ? "custom prompt" : "edited"}</span>}
                  </div>
                  {p.inherited && <div title={p.memory} className="on-brain mt-1 inline-block cursor-help rounded-full px-2 py-0.5 font-mono text-[10px] font-semibold text-black" style={{ background: C.brain }}>prior memory</div>}
                  <p className="mt-1 line-clamp-3 text-[12px] leading-snug text-white/50">{p.goal}</p>
                </button>
              </div>
            ))}
            <div className="rise w-[164px]" style={{ animationDelay: `${cast.length * 0.06}s` }}>
              <button onClick={() => setEditing({ p: blankPersona(), isNew: true })}
                className="group block w-full rounded-2xl px-2 pb-3 pt-1 transition hover:bg-white/[0.04]">
                <div className="mx-auto grid h-[96px] w-[96px] place-items-center rounded-full border-2 border-dashed border-white/20 text-[34px] font-light text-white/40 transition group-hover:border-[#4ade9a] group-hover:text-[#4ade9a]">+</div>
                <div className="mt-3 text-[15px] font-semibold text-white/80">Add customer</div>
                <div className="font-mono text-[11px] text-white/40">your own persona</div>
              </button>
            </div>
          </div>
          {cast.some((p) => p.kind === "agent") && (
            <div className="mx-auto mt-10 max-w-3xl">
              <div className="font-mono text-[11px] uppercase tracking-[0.25em] text-white/45">plus AI shopping agents, sent by a user</div>
              <p className="mt-1 text-[14px] text-white/70">{cast.find((p) => p.kind === "agent")!.goal}</p>
              <div className="mt-4 flex flex-wrap justify-center gap-6">
                {cast.filter((p) => p.kind === "agent").map((p) => (
                  <div key={p.id} className="group relative w-[120px]">
                    <button onClick={() => setCast(cast.filter((x) => x.id !== p.id))} className="absolute right-2 top-0 z-10 hidden h-6 w-6 place-items-center rounded-full bg-white/15 text-white/70 hover:bg-[#f2675b] hover:text-white group-hover:grid" aria-label={`remove ${p.name}`}>×</button>
                    <div className="mx-auto w-fit"><Avatar seed={p.avatar.seed} archetype={p.archetype} model={p.model} size={76} feeling="neutral" /></div>
                    <div className="mt-2 text-[14px] font-semibold">{p.name}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
          <button disabled={pending || !cast.length} onClick={approve} className="on-brain mt-10 rounded-2xl px-10 py-4 text-[17px] font-semibold text-black disabled:opacity-40" style={{ background: C.win }}>Start the test →</button>
          <p className="mt-3 text-[12px] text-white/35">click anyone to edit their profile, model or persona prompt · shares rebalance to 100% when the test starts</p>
          <form onSubmit={(e) => { e.preventDefault(); if (fix.trim().length > 1) recast(); }} className="mx-auto mt-6 flex max-w-xl gap-2">
            <input value={fix} onChange={(e) => setFix(e.target.value)} placeholder="Anything off? e.g. my customers are older than that"
              className="min-w-0 flex-1 rounded-xl border border-white/15 bg-white/[0.04] px-4 py-2.5 text-[14px] outline-none focus:border-[#4ade9a]" />
            <button disabled={pending} className="rounded-xl border border-white/20 px-4 text-[14px] hover:border-white/50">Recast</button>
          </form>
          {editing && (
            <PersonaEditor key={editing.p.id} initial={editing.p} isNew={editing.isNew} models={models} simId={id}
              onSave={saveEdit} onClose={() => setEditing(null)}
              onRemove={() => { setCast(cast.filter((x) => x.id !== editing.p.id)); setEditing(null); }} />
          )}
        </div>
      )}

      {live && (
        <>
          {sim.status === "done" && <Receipt sim={sim} name={name} buyers={buyers} decided={decided} botsBought={botsBought} botsDone={botsDone} goto={setTab} />}
          <Tabs tab={tab} setTab={setTab} items={[
            { id: "map", label: "Sessions", show: true },
            { id: "fixes", label: "Recommendations", show: !!sim.actions?.length },
            { id: "agents", label: "Agent decisions", show: sim.status === "done" && !!sim.summary?.agents?.length },
            { id: "lens", label: "Friction hotspots", show: sim.status === "done" },
            { id: "talk", label: "Word of mouth", show: !!x.social },
            { id: "director", label: "Director", show: !!sim.director?.length },
            { id: "voices", label: "Objections", show: sim.status === "done" && unconvinced.length > 0 },
            { id: "learned", label: "Panel memory", show: !!x.persona_changes?.length },
            { id: "accuracy", label: "Accuracy", show: !!x.evals?.length },
            { id: "next", label: "Re-test", show: sim.status === "done" },
            { id: "report", label: "Report", show: !!sim.report },
          ]} />
          {tab === "map" && <>
            <ThoughtStream sim={sim} onOpen={(p) => setReading(p.id)} />
            <SiteMap sim={sim} onOpen={openPersona} onThought={(p) => setReading(p.id)} />
            {reading && <ThoughtCard sim={sim} pid={reading} onClose={() => setReading(null)} onOpen={openPersona} />}
            <p className="mt-3 text-center text-[12px] text-white/35">click a thought to read it in full, a page to enlarge it, or anyone to open their full profile</p>
          </>}
          {tab === "fixes" && sim.actions && sim.actions.length > 0 && <DoThese actions={sim.actions} />}
          {tab === "agents" && sim.summary?.agents && sim.summary.agents.length > 0 && <AgentsPanel sim={sim} />}

          {tab === "lens" && <Lens simId={sim.id} />}
          {tab === "director" && sim.director && <DirectorLog sim={sim} />}
          {tab === "talk" && x.social && <WordOfMouth social={x.social} personas={sim.personas} />}
          {tab === "accuracy" && x.evals && x.evals.length > 0 && <Accuracy evals={x.evals} />}
          {tab === "learned" && x.persona_changes && x.persona_changes.length > 0 && <Learned changes={x.persona_changes} personas={sim.personas} />}

          {tab === "voices" && sim.status === "done" && unconvinced.length > 0 && (
            <section className="mx-auto mt-10 max-w-6xl">
              <Eyebrow n="05" label="objections" color={C.mid} />
              <h2 className="text-center font-serif text-[30px]">What would have converted them</h2>
              <div className="mt-6 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                {unconvinced.map((p, i) => { const d = sim.decisions[p.id]; return (
                  <div key={p.id} onClick={() => openPersona(p)} className={`${PANEL} rise relative cursor-pointer p-5 transition hover:-translate-y-0.5`} style={{ animationDelay: `${i * 0.06}s` }}>
                    <div className="flex items-center gap-3">
                      <div className="rounded-full" style={{ boxShadow: `0 0 0 3px ${SHIRT[p.archetype] ?? C.brain}` }}><Avatar seed={p.avatar.seed} archetype={p.archetype} model={p.model} age={p.age} size={56} feeling={d.feeling} /></div>
                      <div><div className="text-[16px] font-semibold">{p.name}{p.kind !== "agent" && `, ${p.age}`}</div>
                        <div className="font-mono text-[11px]" style={{ color: SHIRT[p.archetype] }}>{p.kind === "agent" ? `${p.model} agent` : p.archetype} · <span style={{ color: DEC_COLOR[d.decision] ?? C.mid }}>{d.decision}</span> · {"★".repeat(d.rating)}<span className="opacity-30">{"★".repeat(5 - d.rating)}</span></div></div>
                    </div>
                    <p className="mt-4 font-serif text-[18px] leading-snug">“{d.missing}”</p>
                  </div>
                ); })}
              </div>
            </section>
          )}

          {tab === "next" && sim.status === "done" && (
            <section className="relative mx-auto mt-10 max-w-6xl overflow-hidden rounded-[28px] p-8 text-left" style={{ background: `linear-gradient(135deg, ${C.brain}26, ${C.win}1f)`, border: `1px solid ${C.brain}55` }}>
              <Eyebrow n="06" label="iterate" color={C.brain} />
              <h2 className="text-center font-serif text-[30px]">Re-test</h2>
              <div className="mt-6 grid gap-5 md:grid-cols-2">
              <div className={`${PANEL} p-5 text-left`}>
                <div className="font-serif text-[22px]">Teach them what real customers do</div>
                <p className="mt-1 text-[13px] text-white/50">Real people beat our guesses. Tell them what actually happens and every persona it applies to updates its memory before the next round.</p>
                <form onSubmit={(e) => { e.preventDefault(); teach(); }} className="mt-3 flex gap-2">
                  <input value={truth} onChange={(e) => setTruth(e.target.value)} disabled={teaching} placeholder="e.g. most of our buyers are over 50 and call to order, nobody reads the science page"
                    className="min-w-0 flex-1 rounded-xl border border-white/15 bg-white/[0.04] px-4 py-2.5 text-[14px] outline-none focus:border-[#a78bfa]" />
                  <button disabled={teaching || truth.trim().length < 3} className="on-brain rounded-xl px-4 text-[14px] font-semibold text-black disabled:opacity-40" style={{ background: C.brain }}>{teaching ? "Teaching…" : "Teach"}</button>
                </form>
                {taught != null && <p className="mt-2 text-[13px]" style={{ color: C.brain }}>{taught === 0 ? "That didn't change anyone's memory." : `${taught} persona${taught > 1 ? "s" : ""} updated their memory. See "What they learned" above.`}</p>}
              </div>
              <div className={`${PANEL} flex flex-col p-5 text-left`}>
                <div className="font-serif text-[22px]">Changed your site? Test it</div>
                <p className="mt-1 text-[13px] text-white/50">Invite the same simulated customers back. Memories from earlier visits may affect their decisions.</p>
                <input value={change} onChange={(e) => setChange(e.target.value)} placeholder="What did you change? e.g. added prices to the Nocturne page (optional)"
                  className="mt-3 w-full rounded-xl border border-white/15 bg-white/[0.04] px-4 py-2.5 text-[14px] outline-none focus:border-[#a78bfa]" />
                <button disabled={pending} onClick={rerun} className="on-brain mt-4 rounded-2xl px-6 py-3.5 text-[16px] font-semibold text-black" style={{ background: C.brain }}>{change.trim() ? "Test the change →" : `Run round ${(sim.round ?? 0) + 2} →`}</button>
              </div>
              </div>
            </section>
          )}

          {tab === "report" && sim.report && (
            <div className="mt-8 text-center">
              {<article className={`${PANEL} report mx-auto mt-4 max-w-4xl p-8 text-left`} dangerouslySetInnerHTML={{ __html: safeReport(sim.report) }} />}
            </div>
          )}
        </>
      )}
    </div>
  );
}

// ---------- the owner's to-do list ----------
const AUD: Record<string, string> = { people: "for people", "AI agents": "for AI agents", both: "for people + agents" };
function DoThese({ actions }: { actions: NonNullable<Sim["actions"]> }) {
  return (
    <section className="mx-auto mt-12 max-w-4xl">
      <Eyebrow n="02" label="prioritized by impact" color={C.win} />
      <h2 className="text-center font-serif text-[30px]">Recommendations</h2>
      <div className="mt-6 space-y-3">
        {actions.map((a, i) => (
          <div key={i} className={`${PANEL} rise flex gap-4 p-5`} style={{ animationDelay: `${i * 0.08}s` }}>
            <div className="grid h-10 w-10 shrink-0 place-items-center rounded-full font-mono text-[18px] font-bold text-black" style={{ background: i === 0 ? C.win : i === 1 ? C.mid : C.brain }}>{i + 1}</div>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[17px] font-semibold">{a.fix}</span>
                <span className={`rounded-full px-2 py-0.5 font-mono text-[10px] font-semibold text-black ${a.audience === "AI agents" ? "" : "on-brain"}`} style={{ background: a.audience === "AI agents" ? "#9aa4b8" : a.audience === "both" ? C.brain : C.win }}>{AUD[a.audience]}</span>
                <span className="rounded-full border border-white/15 px-2 py-0.5 font-mono text-[10px] text-white/60">{a.effort} fix</span>
              </div>
              <p className="mt-1 text-[14px] text-white/70">{a.why}</p>
              <p className="mt-1 font-mono text-[11px] text-white/40">wins back: {a.who.join(", ")}{a.page ? ` · on ${a.page}` : ""}</p>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}

// ---------- layer 1: can AI shopping agents buy here? ----------
function AgentsPanel({ sim }: { sim: Sim }) {
  const rows = sim.summary!.agents!;
  return (
    <section className="mx-auto mt-12 max-w-4xl">
      <Eyebrow n="03" label="agent readiness" color="#9aa4b8" />
      <h2 className="text-center font-serif text-[30px]">Would the agents choose this offer?</h2>
      <p className="mt-2 text-center text-[14px] text-white/55">Agents look for the exact product, price, terms and a way to proceed. Public tests stop before a purchase.</p>
      <div className="mt-6 grid gap-3 md:grid-cols-3">
        {rows.map((r) => { const p = sim.personas.find((x) => x.id === r.persona)!; const ok = outcome(sim, r.persona) === "bought"; return (
          <div key={r.persona} onClick={() => { location.hash = `#sim=${sim.id}&p=${r.persona}`; }} className={`${PANEL} cursor-pointer p-4 transition hover:-translate-y-0.5`}>
            <div className="flex items-center gap-3">
              <Avatar seed={p.avatar.seed} archetype={p.archetype} model={p.model} size={48} feeling={sim.decisions[p.id]?.feeling ?? "neutral"} />
              <div><div className="text-[15px] font-semibold">{p.name}</div>
                <div className="font-mono text-[12px] font-semibold" style={{ color: ok ? C.win : C.loss }}>{ok ? "✓ would buy" : "✗ would pass"}</div></div>
            </div>
            <p className="mt-3 text-[13px] text-white/75">“{r.quote}”</p>
            {!ok && r.missing && <p className="mt-2 text-[12px] text-white/50"><span className="text-white/70">Needed:</span> {r.missing}</p>}
          </div>
        ); })}
      </div>
    </section>
  );
}

function Eyebrow({ n, label, color }: { n: string; label: string; color: string }) {
  return (
    <div className="mb-2 flex items-center justify-center gap-2 font-mono text-[11px] font-semibold uppercase tracking-[0.3em]" style={{ color }}>
      <span className="h-2 w-2 rounded-full" style={{ background: color }} data-n={n} />{label}
    </div>
  );
}
export { Eyebrow };

// ---------- the one-screen summary ----------
function downloadReport(sim: Sim) {
  const name = sim.input.name || sim.input.url;
  const lines = [`# Customer test: ${name}`, `${sim.input.url} · test ${sim.id}${sim.input.context ? ` · change tested: ${sim.input.context}` : ""}`, ""];
  if (sim.actions?.length) {
    lines.push("## Recommendations", "");
    sim.actions.forEach((a, i) => lines.push(`${i + 1}. **${a.fix}** (${a.audience}, ${a.effort} effort). ${a.why} Wins back: ${a.who.join(", ")}.`));
    lines.push("");
  }
  lines.push("## Panel", "", "| Panelist | Type | Model | Decision | Rating | Would have converted them |", "|---|---|---|---|---|---|");
  for (const p of sim.personas) {
    const d = sim.decisions[p.id];
    if (d) lines.push(`| ${p.name} | ${p.kind === "agent" ? "AI agent" : p.archetype} | ${p.model ?? ""} | ${outcome(sim, p.id) === "bought" ? "bought" : d.decision} | ${d.rating}/5 | ${(d.missing || "").replace(/\|/g, "/")} |`);
  }
  if (sim.report) lines.push("", "## Analyst report", "", sim.report);
  lines.push("", "_Simulated customers, a fast first pass before testing with real people._");
  const url = URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/markdown" }));
  const a = document.createElement("a");
  a.href = url; a.download = `customer-test-${(sim.input.name || "site").replace(/[^a-z0-9]+/gi, "-").toLowerCase()}-${sim.id}.md`; a.click();
  URL.revokeObjectURL(url);
}

// The finished test as a receipt: what happened in dotted-leader rows, what to fix first, earlier tests.
function Receipt({ sim, name, buyers, decided, botsBought, botsDone, goto }: { sim: Sim; name: string; buyers: number; decided: number; botsBought: number; botsDone: number; goto: (t: string) => void }) {
  const people = sim.personas.filter((p) => p.kind !== "agent" && sim.decisions[p.id]);
  const count = (o: string) => people.filter((p) => outcomeDetail(sim, p.id) === o).length;
  const rows: [string, number, string][] = [
    ["Would buy", count("bought") + count("bought_unhappy"), C.win],
    ["Added to cart, then left", count("abandoned_cart"), C.mid],
    ["Maybe later", count("maybe"), C.mid],
    ["Left without buying", count("left"), C.loss],
  ];
  const byModel = Object.entries(people.reduce((acc, p) => { const m = p.played_by || p.model || "Claude"; const v = (acc[m] ??= { b: 0, n: 0 }); v.n++; if (outcome(sim, p.id) === "bought") v.b++; return acc; }, {} as Record<string, { b: number; n: number }>));
  const top = sim.social?.top_influencers?.[0];
  const star = top ? sim.personas.find((p) => p.id === top) : undefined;
  // first sentence of the word-of-mouth summary, without splitting at abbreviations like "vs." or "e.g."
  const spread = sim.social?.summary?.replace(/\*\*/g, "").match(/^.*?(?<!\b(?:vs|e\.g|i\.e|etc|approx))[.!?](?=\s+[A-Z“"]|$)/)?.[0] ?? sim.social?.summary?.replace(/\*\*/g, "");
  const when = `${sim.id.slice(0, 2)}/${sim.id.slice(2, 4)} ${sim.id.slice(5, 7)}:${sim.id.slice(7, 9)}`;
  const where = /\/api\/product\//.test(sim.input.url) ? "Amazon listing, rebuilt from the public Amazon Reviews 2023 dataset" : isOwnPage(sim.input.url) ? "Generated product page" : host(sim.input.url);
  return (
    <div className="mx-auto mt-8 grid max-w-6xl gap-8 lg:grid-cols-[1.05fr_1fr]">
      <section className="stub rise px-8 pb-7 pt-6">
        <div className="flex justify-between font-mono text-[11px] uppercase tracking-[0.18em] text-white/50"><span>Customer test · No. {sim.id.slice(-4)}</span><span>{when}{sim.round ? ` · re-test ${sim.round}` : ""}</span></div>
        <div className="mt-1 font-mono text-[11px] text-white/40">{name} · {where}{sim.input.context ? ` · change tested: ${sim.input.context}` : ""}</div>
        <h1 className="mt-5 font-serif text-[46px] leading-[1.02]"><span style={{ color: C.accent }}>{buyers} of {decided}</span> customers<br />would buy.</h1>
        <div className="rule mt-5" />
        <div className="mt-4 space-y-1.5 font-mono text-[14px]">
          {rows.map(([l, n, c]) => <div key={l} className="leader"><span className="uppercase tracking-wide text-white/75">{l}</span><span className="dots" /><span className="font-semibold" style={{ color: n ? c : undefined }}>{n}</span></div>)}
        </div>
        <div className="rule mt-4" />
        <div className="mt-4 space-y-1.5 font-mono text-[14px]">
          {botsDone > 0 && <button onClick={() => goto("agents")} className="leader w-full text-left"><span className="uppercase tracking-wide text-white/75">AI agents would buy</span><span className="dots" /><span className="font-semibold" style={{ color: botsBought ? C.win : C.loss }}>{botsBought}/{botsDone}</span></button>}
          {byModel.length > 1 && byModel.map(([m, v]) => <div key={m} className="leader text-[12.5px] text-white/55"><span>customers played by {m}</span><span className="dots" /><span>{v.b}/{v.n} would buy</span></div>)}
        </div>
        <div className="rule mt-4" />
        <div className="mt-5 flex flex-wrap gap-2">
          <a href={`/api/sims/${sim.id}/report.pdf`} className="on-brain rounded-md px-4 py-2 text-[13px] font-semibold text-[#ffffff]" style={{ background: C.brain }}>Download PDF report</a>
          <button onClick={() => downloadReport(sim)} className="rounded-md border border-white/20 px-4 py-2 text-[13px] font-semibold hover:border-white/50">Markdown</button>
          <button onClick={() => goto("map")} className="rounded-md border border-white/20 px-4 py-2 text-[13px] font-semibold hover:border-white/50">Watch them shop ↓</button>
        </div>
      </section>
      <div className="rise flex flex-col gap-6" style={{ animationDelay: ".1s" }}>
        <section>
          <div className="font-mono text-[11px] uppercase tracking-[0.18em] text-white/50">Fix first</div>
          <ol className="mt-3 space-y-4">
            {(sim.actions ?? []).slice(0, 3).map((a, i) => (
              <li key={i} className="flex gap-4">
                <span className="font-serif text-[30px] leading-none" style={{ color: C.accent }}>{i + 1}</span>
                <div><button onClick={() => goto("fixes")} className="text-left text-[16px] font-semibold leading-snug hover:underline">{a.fix}</button>
                  <div className="mt-1 font-mono text-[11px] uppercase tracking-wide text-white/50">for {a.audience === "AI agents" ? "AI agents" : a.audience === "both" ? "people and agents" : "people"} · {a.effort} effort · wins back {a.who.length}</div></div>
              </li>
            ))}
            {!sim.actions?.length && <li className="text-[14px] text-white/50">Writing recommendations…</li>}
          </ol>
        </section>
        {spread && (
          <button onClick={() => goto("talk")} className="rule pt-5 text-left">
            <div className="font-mono text-[11px] uppercase tracking-[0.18em] text-white/50">What's spreading{star ? ` · started by ${star.name}` : ""}</div>
            <p className="mt-2 font-serif text-[19px] italic leading-snug">“{spread}”</p>
          </button>
        )}
        <div className="rule pt-4">
          <div className="font-mono text-[11px] uppercase tracking-[0.18em] text-white/50">Earlier tests of this site</div>
          <div className="-mx-1"><Timeline url={sim.input.url} current={sim.id} /></div>
        </div>
      </div>
    </div>
  );
}

function Tabs({ tab, setTab, items }: { tab: string; setTab: (t: string) => void; items: { id: string; label: string; show: boolean }[] }) {
  return (
    <nav className="sticky top-2 z-30 mx-auto mt-8 flex w-fit max-w-full gap-1 overflow-x-auto rounded-full border border-white/15 bg-[var(--card)] p-1 shadow-xl panel">
      {items.filter((t) => t.show).map((t) => (
        <button key={t.id} onClick={() => setTab(t.id)} className={`whitespace-nowrap rounded-full px-4 py-2 text-[13px] font-semibold transition ${tab === t.id ? "text-white" : "text-white/60 hover:text-white"}`}
          style={tab === t.id ? { background: C.brain, color: "#fff" } : undefined}>{t.label}</button>
      ))}
    </nav>
  );
}

// Jayden's director agent (b2a/director.py): its live plan and the reason behind every decision it made.
function DirectorLog({ sim }: { sim: Sim }) {
  return (
    <section className="mx-auto mt-10 grid max-w-6xl gap-5 lg:grid-cols-[320px_1fr]">
      <div className={`${PANEL} h-fit p-5`}>
        <div className="text-[13px] font-semibold">The director's plan</div>
        <ol className="mt-3 space-y-2">
          {(sim.todos ?? []).map((t, i) => (
            <li key={i} className="flex gap-2 text-[13.5px]"><span className="mt-0.5 font-mono text-[12px]" style={{ color: t.status === "completed" ? C.win : t.status === "in_progress" ? C.mid : "rgba(127,127,127,.7)" }}>{t.status === "completed" ? "✓" : t.status === "in_progress" ? "●" : "○"}</span><span className={t.status === "completed" ? "text-white/55 line-through" : ""}>{t.content}</span></li>
          ))}
          {!sim.todos?.length && <li className="text-[13px] text-white/50">No plan recorded.</li>}
        </ol>
      </div>
      <div className={`${PANEL} p-5`}>
        <div className="text-[13px] font-semibold">Every decision, with its reason</div>
        <ol className="mt-3 space-y-3">
          {(sim.director ?? []).map((d, i) => (
            <li key={i} className="border-l-2 pl-3" style={{ borderColor: C.brain }}>
              <div className="font-mono text-[11px] text-white/45">{d.t} · {d.tool}</div>
              <div className="text-[14px]">{d.reason}</div>
              {d.result && <div className="mt-0.5 line-clamp-2 text-[12.5px] text-white/50">{d.result}</div>}
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
