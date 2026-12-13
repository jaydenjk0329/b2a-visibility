"""API.  .venv/bin/uvicorn server:app --port 4620"""
from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError

from b2a import agent, personas, scan as scanner, sim
from b2a.models import shoppers
from b2a.presets import PRESETS

from b2a.visibility.monitor import lifespan as monitor_lifespan

app = FastAPI(title="Shortlist", lifespan=monitor_lifespan)
DEV_ORIGINS = ("http://localhost:4621", "http://127.0.0.1:4621")


@app.exception_handler(RequestValidationError)
async def validation_failure(request: Request, exc: RequestValidationError):
    # The default error body includes the submitted value, sometimes an entire
    # order export. Return only the validation message for these two endpoints.
    if request.url.path.startswith("/api/visibility/audits/") and request.url.path.endswith(
        ("/revenue", "/revenue/preview")
    ):
        error = exc.errors()[0]
        message = error["msg"] if error["type"] == "value_error" else "Check the dates, currency and order file."
        return JSONResponse({"detail": message.removeprefix("Value error, ")}, status_code=422)
    return await request_validation_exception_handler(request, exc)


@app.middleware("http")
async def private_workspace(request: Request, call_next):
    # Browsers can send some cross-origin form requests even when CORS hides
    # the response. Don't let another page mutate data or start a paid job.
    origin = request.headers.get("origin")
    if request.method not in {"GET", "HEAD", "OPTIONS"} and origin:
        if origin not in DEV_ORIGINS and origin != f"{request.url.scheme}://{request.url.netloc}":
            return JSONResponse({"detail": "Open Shortlist locally to make changes."}, status_code=403)
    response = await call_next(request)
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


app.add_middleware(CORSMiddleware, allow_origins=DEV_ORIGINS, allow_methods=["*"], allow_headers=["*"])
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

from b2a.product_page import router as product_router  # description mode: browsable pages for products without a website
app.include_router(product_router)


@app.get("/api/health")
def health():
    return {"status": "ok", "app": "shortlist"}


class Start(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category: str = Field(min_length=1, max_length=160)
    listing: str = Field(min_length=5, max_length=1500)
    facts: list[str] = Field(min_length=1, max_length=40)
    competitors: list[str] = Field(min_length=1, max_length=8)
    customers: str = Field(min_length=5, max_length=20000, description="plain description or CSV text")
    customers_csv: bool = False
    competitor_meta: list[dict] | None = None


class ScanIn(BaseModel):
    query: str = Field(min_length=3, max_length=300)


@app.post("/api/scan")
def scan(body: ScanIn):
    try:
        return scanner.scan(body.query)
    except Exception as e:
        raise HTTPException(502, f"Couldn't read that business: {type(e).__name__}. Try the website URL, or a demo.")


@app.get("/api/presets")
def presets():
    return PRESETS


@app.get("/api/shoppers")
def list_shoppers():
    return list(shoppers().keys())


@app.post("/api/jobs")
def start(body: Start):
    inp = body.model_dump()
    if inp.pop("customers_csv"):
        inp["customers"] = personas.summarize_csv(inp["customers"])
    return {"id": agent.start(inp).id}


@app.get("/api/jobs")
def jobs():
    return agent.list_jobs()


@app.get("/api/jobs/{job_id}")
def job(job_id: str):
    d = agent.get(job_id)
    if not d:
        raise HTTPException(404, "no such job")
    return d


@app.get("/api/lessons")
def lessons():
    return agent.lessons()


# ---------- customer simulation (personas browse the real product) ----------
from fastapi.responses import FileResponse
from b2a.visibility import storage as audits
from b2a.visibility.api import router as visibility_router
from b2a.visibility.network import InvalidURL, normalize_url
from fastapi.staticfiles import StaticFiles

app.include_router(visibility_router)
sim.SIMS.mkdir(parents=True, exist_ok=True)


@app.get("/api/shots/{sim_id}/shots/{shot:path}")
def screenshot(sim_id: str, shot: str):
    """Only captured image files. The parent also contains prompts, sessions and notes."""
    import re
    root = (sim.SIMS / sim_id / "shots").resolve()
    path = (root / shot).resolve()
    if (not re.fullmatch(r"[\w-]+", sim_id) or not path.is_relative_to(root)
            or path.suffix.lower() not in {".jpeg", ".jpg", ".png", ".webp"} or not path.is_file()):
        raise HTTPException(404, "No such screenshot.")
    return FileResponse(path)


(sim.RUNS / "amazon" / "pages").mkdir(parents=True, exist_ok=True)
# Amazon eval product pages: freshly built ones in runs/, then the committed demo listing in data/, so a deploy whose
# runs/ volume has an empty pages folder still serves the demo listing.
_PAGE_DIRS = [sim.RUNS / "amazon" / "pages", __import__("pathlib").Path(__file__).parent / "data" / "amazon_pages"]


@app.get("/api/product/{name}")
def amazon_product_page(name: str):
    from fastapi.responses import FileResponse
    import re as _re
    if not _re.fullmatch(r"[A-Za-z0-9_-]+\.html", name):
        raise HTTPException(404, "no such page")
    for d in _PAGE_DIRS:
        f = d / name
        if f.is_file():
            return FileResponse(f, media_type="text/html")
    raise HTTPException(404, "no such page")


class SimIn(BaseModel):
    description: str = Field("", max_length=8000, description="the product, as the owner describes it; we turn it into a page the customers browse")
    url: str = Field("", max_length=1500, description="optional: a real website instead of a description")
    audit_id: str = Field("", pattern=r"^(?:[a-f0-9]{32})?$")
    buyer_prompt: str = Field("", max_length=450)
    name: str = Field("", max_length=120)
    price: str = Field("", max_length=60)
    category: str = Field("", max_length=200)
    customers: str = Field("", max_length=20000)
    context: str = Field("", max_length=1000, description="what changed about the product")
    world: str = Field("", max_length=300, description="the world the customers live in")
    models: list[str] = Field(default_factory=list, description="model families to play customers (GET /api/models); empty = all keyed")
    world_preset: str | None = Field(None, description="a key of GET /api/worlds")
    case_id: str | None = Field(None, description="backtest case in data/ to score against (b2a/evals.py)")
    director: bool = Field(False, description="the director agent runs the simulation (also on with DIRECTOR=1)")
    stub: bool = Field(False, description="director stub mode: no browsers, fixture results")


@app.get("/api/models")
def list_models():
    """Model families that can play customers (only those with an API key)."""
    from b2a.models import persona_models
    return list(persona_models().keys())


@app.get("/api/worlds")
def list_worlds():
    """One-click world presets for the director (put the key in world_preset)."""
    from b2a.director import WORLDS
    return WORLDS


def _name_from(description: str) -> str:
    """Name for a described product when the owner gave none: its first sentence if short, else the first few words."""
    import re
    first = re.split(r"(?<=[.!?:])\s|\n", description.strip(), maxsplit=1)[0].strip(" .!?:-#*")
    name = first if len(first) <= 60 else " ".join(first.split()[:6])
    return name or "Your product"  # e.g. a description that is only punctuation


@app.post("/api/sims")
def sim_start(body: SimIn):
    import os
    import re
    d = body.model_dump()
    # Director stubs replace visits, but the director itself still uses a model.
    if not os.getenv("ANTHROPIC_API_KEY"):
        raise HTTPException(503, "Shopper tests need ANTHROPIC_API_KEY on the server. Page audits work without a key.")
    if body.audit_id:
        audit = audits.get(body.audit_id)
        if not audit:
            raise HTTPException(404, "The selected audit no longer exists.")
        original = audit["brief"]
        d.update(url=audit["url"], description=original["description"], name=audit["title"][:120],
                 price=original["price"], category=audit["category"],
                 buyer_prompt=d["buyer_prompt"].strip() or original["prompt"])
    d["buyer_prompt"] = d["buyer_prompt"].strip()
    desc, url = d["description"].strip(), d["url"].strip()
    if not body.audit_id and len(url) < 4 and (m := re.search(r"https?://[^\s)>\]]+", desc)):
        # a link pasted into the description is the product's website
        url, desc = m.group(0).rstrip(".,;"), (desc[:m.start()] + desc[m.end():]).strip()
    if not body.audit_id and len(url) < 4 and len(desc) >= 10:
        # no website given: search the web for the described product and use the top product page.
        # Nothing found (or no key) → the generated page below.
        url = scanner.find_product_url(desc)
    if len(url) >= 4:
        # a real website: customers browse it. A description (if any) is context for casting and the report.
        if not re.fullmatch(r"http://(?:127\.0\.0\.1|localhost):4620/api/product/B09LHS6RGF\.html", url):
            try:
                url = normalize_url(url)
            except InvalidURL as exc:
                raise HTTPException(422, str(exc)) from exc
        d["url"], d["description"] = url, desc
        if len(desc) >= 10:
            d["name"] = d["name"] or _name_from(desc)
            d["offer"] = (desc + (f" Price: {d['price']}." if d["price"] else ""))[:2000]
    elif len(desc) >= 10:
        # description mode: render the owner's own words as a product page (b2a/product_page.py); customers browse that
        from b2a import product_page
        d["name"] = d["name"] or _name_from(desc)
        page = product_page.create(product_page.Product(name=d["name"], description=desc, price=d["price"], changes=d["context"],
                                                       business=audit["brand"] if body.audit_id else ""), base_url="http://127.0.0.1:4620")
        d["url"], d["product_id"], d["offer"] = page["url"], page["id"], desc[:2000]
    else:
        raise HTTPException(422, "Describe your product (or give a website).")
    # "localhost" can reach a different server over IPv6 on this machine; our own pages live on 127.0.0.1
    d["url"] = d["url"].replace("://localhost:", "://127.0.0.1:")
    return {"id": sim.start(d).id}


@app.get("/api/sims")
def sim_list(host: str | None = None):
    return sim.list_sims(host)


@app.get("/api/sims/{sim_id}")
def sim_get(sim_id: str):
    d = sim.get(sim_id)
    if not d:
        raise HTTPException(404, "no such simulation")
    return d


class Approve(BaseModel):
    personas: list[dict] | None = None


@app.post("/api/sims/{sim_id}/approve")
def sim_approve(sim_id: str, body: Approve):
    from b2a.persona_edit import normalize_cast
    run_model = ((sim.get(sim_id) or {}).get("input", {}).get("models") or [""])[0]  # "Auto" = the run's model
    personas = normalize_cast(body.personas, run_model) if body.personas else body.personas  # edited/added customers: safe to run
    if not sim.approve(sim_id, personas):
        raise HTTPException(409, "This simulation isn't waiting for approval.")
    return {"ok": True}


class DraftIn(BaseModel):
    text: str = Field(min_length=3, max_length=500, description="the customer in the owner's words")
    sim_id: str = Field("", max_length=60)


@app.post("/api/personas/draft")
def persona_draft(body: DraftIn):
    """One sentence -> a full customer persona the owner can tweak in the editor."""
    from b2a.persona_edit import draft
    product = ""
    if body.sim_id and (v := sim.get(body.sim_id)):
        i = v.get("input") or {}
        product = " · ".join(x for x in (i.get("name"), i.get("category"), (i.get("offer") or "")[:200]) if x)
    try:
        return draft(body.text, product)
    except Exception as e:
        raise HTTPException(502, f"Couldn't draft that customer ({type(e).__name__}). Fill the fields in by hand.")


class Recast(BaseModel):
    feedback: str = Field(min_length=2, max_length=500)


@app.post("/api/sims/{sim_id}/recast")
def sim_recast(sim_id: str, body: Recast):
    if not sim.recast(sim_id, body.feedback):
        raise HTTPException(409, "This simulation isn't waiting for approval.")
    return {"ok": True}


class Teach(BaseModel):
    truth: str = Field(min_length=3, max_length=2000, description="what real customers actually did or said")


@app.post("/api/sims/{sim_id}/teach")
def sim_teach(sim_id: str, body: Teach):
    out = sim.teach(sim_id, body.truth)
    if out is None:
        raise HTTPException(409, "Only a finished simulation can learn.")
    return {"changes": out}


class Rerun(BaseModel):
    change: str = Field("", max_length=500, description="what the owner changed on the site since this run")


@app.post("/api/sims/{sim_id}/rerun")
def sim_rerun(sim_id: str, body: Rerun | None = None):
    job = sim.rerun(sim_id, (body.change if body else "").strip())
    if not job:
        raise HTTPException(409, "Only a finished simulation can run again.")
    return {"id": job.id}


@app.post("/api/sims/{sim_id}/evals")
def sim_add_eval(sim_id: str, body: dict):
    """Attach an accuracy score (b2a/contract.py EvalScore)."""
    from b2a.contract import EvalScore
    try:
        data = EvalScore(**body).model_dump()
    except ValidationError as e:
        raise HTTPException(422, str(e)[:500])
    if not sim.add_eval(sim_id, data):
        raise HTTPException(404, "no such simulation")
    return {"ok": True}


@app.post("/api/sims/{sim_id}/social")
def sim_set_social(sim_id: str, body: dict):
    """Attach the social layer (b2a/contract.py Social)."""
    from b2a.contract import Social
    try:
        data = Social(**body).model_dump()
    except ValidationError as e:
        raise HTTPException(422, str(e)[:500])
    if not sim.set_social(sim_id, data):
        raise HTTPException(404, "no such simulation")
    return {"ok": True}


@app.get("/api/insights")
def insights():
    """Across every simulation (MongoDB aggregation pipelines when Atlas is connected): buy rate by model family,
    accuracy by evolve round, customer types."""
    from b2a import mongo
    return mongo.insights()


@app.get("/api/storage")
def storage():
    """Is MongoDB Atlas connected, is vector search on, and how much is stored."""
    from b2a import mongo
    return mongo.status()


@app.get("/api/memory/search")
def memory_search(q: str):
    """Vector search over long-term customer memory: which past customers learned something relevant to this one."""
    from b2a import memory
    return memory.similar(q, k=5, min_score=0.0)


@app.get("/api/sims/{sim_id}/report.pdf")
def sim_report_pdf(sim_id: str, request: Request):
    """The report as a PDF: our own browser opens the print layout (web/src/Print.tsx) and saves it."""
    import os
    from fastapi.responses import Response
    from playwright.sync_api import sync_playwright
    if not sim.get(sim_id):
        raise HTTPException(404, "no such simulation")
    # Prefer the exact bundle serving the workspace. A different process
    # listening on the usual development port should not get the report.
    port = (request.scope.get("server") or ("", 4620))[1]
    default = f"http://127.0.0.1:{port}" if _WEB.is_dir() else "http://localhost:4621"
    front = (os.getenv("FRONTEND_URL") or default).rstrip("/")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--disable-gpu", "--use-gl=swiftshader", "--disable-dev-shm-usage"])
        pg = b.new_page(viewport={"width": 900, "height": 1200})
        pg.goto(f"{front}/#print={sim_id}", wait_until="networkidle", timeout=30000)
        pg.wait_for_selector("#print-ready", timeout=20000)
        pg.evaluate("document.fonts.ready")
        pdf = pg.pdf(format="Letter", print_background=True, margin={"top": "14mm", "bottom": "14mm", "left": "0", "right": "0"})
        b.close()
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="customer-test-{sim_id}.pdf"'})


@app.get("/api/sims/{sim_id}/persona/{pid}")
def sim_persona(sim_id: str, pid: str):
    """Everything behind one customer: how it was created, every step it took and the prompt behind it, its decision,
    suggestions, what it posted, what it learned, and where Gemini boxed its friction."""
    import json as _json
    from pathlib import Path as _P
    from b2a import session as _s
    view = sim.get(sim_id)
    if not view:
        raise HTTPException(404, "no such simulation")
    p = next((x for x in view["personas"] if x["id"] == pid), None)
    if not p:
        raise HTTPException(404, "no such persona")
    d = sim.SIMS / _P(sim_id).name
    read = lambda f: (d / f).read_text() if (d / f).exists() else ""
    sess = _json.loads(read(f"sessions/{pid}.json") or "{}")
    i = view["input"]
    filled = {**p, "memory": p.get("memory") or "nothing yet", "instructions": _s.instructions(p)}
    cast_prompt = _s.CAST.format(name=i.get("name", ""), category=i.get("category", ""), context=i.get("context") or "none",
                                 world=i.get("world") or "today, normal times", customers=i.get("customers", ""), offer=i.get("offer") or "see the website")
    rebuilt = not sess.get("prompts")
    persona_prompt = (sess["prompts"][0]["prompt"] if sess.get("prompts") else
                      _s.STEP.split("\nYou are looking at")[0].format(**filled, world=i.get("world") or "today, normal times", context=i.get("context") or "none")) if p.get("kind") != "agent" or True else ""
    decide_prompt = sess.get("decide_prompt") or ""
    if not decide_prompt and sess.get("steps"):
        hist = "\n".join(f"step {x['n']} [{x['url']}] thought: {x['thought']} ({x['feeling']}) → {x['action']} {x['target']}" for x in sess["steps"])
        decide_prompt = _s.DECIDE.format(**filled, world=i.get("world") or "today, normal times", product=i["url"], history=hist,
                                         did="(not recorded: this test ran before purchases were tracked)")
    lens = _json.loads(read("lens.json") or "{}")
    social = view.get("social") or {}
    from b2a import outcome as _o
    steps = sess.get("steps") or (view.get("live") or {}).get(pid, [])
    decision = sess.get("decision") or (view.get("decisions") or {}).get(pid)
    return {"persona": p, "persona_file": read(f"personas/{pid}.md"), "cast_prompt": cast_prompt, "prompts_rebuilt": rebuilt,
            "persona_prompt": persona_prompt, "step_prompts": sess.get("prompts") or [], "decide_prompt": decide_prompt,
            "steps": steps, "decision": decision, "outcome": _o.of(decision, steps),  # what they did (b2a/outcome.py)
            "fallbacks": sess.get("fallbacks", 0), "fallback_reason": sess.get("fallback_reason", ""),
            "posts": [x for x in social.get("posts", []) if x.get("author") == pid],
            "changes": [c for c in view.get("persona_changes") or [] if c.get("persona_id") == pid],
            "lens": [x for x in lens.get("shots", []) if x.get("persona_id") == pid],
            "sim": {"id": view["id"], "url": i["url"], "name": i.get("name"), "status": view["status"]}}


@app.get("/api/memory")
def long_term_memory():
    """What each type of customer has learned across every business tested."""
    from b2a import memory
    return memory.everything()


# ---------- Gemini: UX lens on the customers' screenshots, and a researched world (b2a/gemini.py) ----------

@app.post("/api/sims/{sim_id}/lens")
def sim_lens(sim_id: str):
    """Gemini boxes the spots on each page that confused or lost customers, then groups them into hotspots."""
    from b2a import gemini
    d = sim.get(sim_id)
    if not d:
        raise HTTPException(404, "no such simulation")
    if d.get("status") != "done":
        raise HTTPException(409, "Run the lens after the simulation is done.")
    try:
        return gemini.run_lens(sim_id, d).model_dump()
    except RuntimeError as e:
        raise HTTPException(503, str(e))


@app.get("/api/sims/{sim_id}/lens")
def sim_lens_get(sim_id: str):
    from b2a import gemini
    d = gemini.saved_lens(sim_id)
    if d is None:
        raise HTTPException(404, "no lens yet: POST to this route to run it")
    return d


class WorldIn(BaseModel):
    world: str = Field(min_length=3, max_length=300)
    product: str = Field("", max_length=300)


@app.post("/api/world")
def world(body: WorldIn):
    """Gemini + Google Search: what the chosen world was really like, with sources. Put `text` in the sim's world field."""
    from b2a import gemini
    try:
        g = gemini.ground_world(body.world, body.product or "this product")
    except RuntimeError as e:
        raise HTTPException(503, str(e))
    return {**g.model_dump(), "text": gemini.world_text(g)}


@app.get("/api/fixtures/extras")
def extras_fixture():
    """Sarah's example data for evals / persona_changes / social, so the UI can be built before the backend exists."""
    import json
    from pathlib import Path
    return json.loads((Path(__file__).parent / "fixtures" / "sim_extras_example.json").read_text())


# ---------- Serve the built web app from the same server. Must stay last. ----------
from pathlib import Path as _Path

_WEB = _Path(__file__).resolve().parent / "web" / "dist"
if _WEB.is_dir():
    app.mount("/", StaticFiles(directory=str(_WEB), html=True), name="web")
