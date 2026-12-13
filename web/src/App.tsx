import { Suspense, lazy, useEffect, useState } from "react";
import {
  ChartNoAxesCombined,
  BookOpen,
  History as HistoryIcon,
  ScanLine,
  UsersRound,
  Bot,
} from "lucide-react";
import type { Job } from "./types";
import { Start } from "./Start";
import { ZoomRoot } from "./Lightbox";
import { base, useResource, type Settings } from "./workspace/model";
import { Loading, Unavailable } from "./workspace/UI";
import { History } from "./workspace/History";
import { Method } from "./workspace/Method";

const GeoStart = lazy(() => import("./workspace/GeoStart"));
const Robots = lazy(() => import("./workspace/Robots"));
const Audit = lazy(() => import("./workspace/Audit"));
const Shoppers = lazy(() => import("./workspace/Shoppers"));
const Dashboard = lazy(() => import("./Dashboard").then((m) => ({ default: m.Dashboard })));
const SimView = lazy(() => import("./Simulate").then((m) => ({ default: m.SimView })));
const Memory = lazy(() => import("./Memory").then((m) => ({ default: m.Memory })));
const PrintReport = lazy(() => import("./Print").then((m) => ({ default: m.PrintReport })));
const PersonaPage = lazy(() => import("./PersonaPage").then((m) => ({ default: m.PersonaPage })));

function getRoute() {
  const params = new URLSearchParams(location.hash.slice(1));
  const key = [...params.keys()][0] || "new";
  const id = params.get(key) || "";
  const pid = params.get("p") || "";
  const valid = /^[\w-]{0,100}$/;
  return {
    key: valid.test(id) && valid.test(pid) ? key : "invalid",
    id,
    pid,
    tab: params.get("tab") || "",
    url: params.get("url") || "",
  };
}
const nav = [
  { id: "geo", label: "GEO", icon: ChartNoAxesCombined },
  { id: "new", label: "New audit", icon: ScanLine },
  { id: "history", label: "History", icon: HistoryIcon },
  { id: "robots", label: "robots.txt", icon: Bot },
  { id: "shoppers", label: "Shopper tests", icon: UsersRound },
];

function Header({ page }: { page: string }) {
  const active = ["sim", "memory", "job"].includes(page) ? "shoppers" : page;
  return (
    <header className="top-bar">
      <div className="sl-width">
        <a href="#new" className="brand">
          <img src="/icon.svg" alt="" width="36" height="36" />
          Shortlist
        </a>
        <nav aria-label="Main">
          {nav.map(({ id, label, icon: Icon }) => (
            <a href={`#${id}`} key={id} aria-current={active === id ? "page" : undefined}>
              <Icon size={17} />
              {label}
            </a>
          ))}
        </nav>
        <a href="#method" className="guide-link" aria-current={page === "method" ? "page" : undefined}>
          <BookOpen size={17} />
          How it works
        </a>
      </div>
    </header>
  );
}

function JobView({ id }: { id: string }) {
  const job = useResource<Job>(`/api/jobs/${id}`);
  if (job.error) return <Unavailable error={job.error} retry={job.retry} />;
  return job.data ? <Dashboard job={job.data} /> : <Loading />;
}

export function App() {
  const [route, setRoute] = useState(getRoute);
  const settings = useResource<Settings>(base + "/settings");
  const { key, id, pid, tab, url } = route;
  useEffect(() => {
    const change = () => setRoute(getRoute());
    addEventListener("hashchange", change);
    return () => removeEventListener("hashchange", change);
  }, []);
  useEffect(() => {
    document.title = `Shortlist · ${({ geo: "Generative engine optimization", new: "AI visibility audit", method: "How it works", robots: "robots.txt checker", history: "History", audit: "Audit report", memory: "Panel memory" } as Record<string, string>)[key] || "Shopper tests"}`;
    window.scrollTo(0, 0);
  }, [key, id, pid]);

  if (key === "print" && id)
    return (
      <Suspense fallback={<Loading />}>
        <PrintReport id={id} />
      </Suspense>
    );
  const legacy = ["sim", "memory", "job"].includes(key);
  const config = settings.data;
  function content() {
    if (key === "new") return <Start key={url} initialURL={url} />;
    if (key === "geo") return <GeoStart key={url} initialURL={url} />;
    if (key === "robots") return <Robots key={url} initialURL={url} />;
    if (key === "history") return <History />;
    if (key === "memory") return <Memory />;
    if (key === "job" && id) return <JobView id={id} />;
    if (key === "sim" && id)
      return pid ? <PersonaPage key={id + pid} simId={id} pid={pid} /> : <SimView key={id} id={id} />;
    if (!config)
      return settings.error ? <Unavailable error={settings.error} retry={settings.retry} /> : <Loading />;
    if (key === "method") return <Method settings={config} />;
    if (key === "audit" && id) return <Audit key={id} id={id} tab={tab} settings={config} />;
    if (key === "shoppers") return <Shoppers key={id} id={id} settings={config} />;
    return <Unavailable error="This view is unavailable. Check the link or start a new audit." />;
  }
  return (
    <>
      <div className="workspace">
        <Header page={key === "audit" && (tab === "geo" || tab === "monitor") ? "geo" : key} />
      </div>
      <main className={legacy ? "legacy-view" : "workspace sl-main"}>
        <Suspense fallback={<Loading />}>{content()}</Suspense>
        {legacy && <ZoomRoot />}
      </main>
    </>
  );
}
