# Shortlist

**Find out what a search crawler can read, which buyer questions your page answers and what to fix first.** Start with a public URL or an unpublished draft. Get evidence for ten checks and compare revisions. Collect real assistant answers to see whether your brand appears and whether your site gets cited.

[![Shortlist start screen with a URL field, a draft option and the fictional Fieldwork backpack example](docs/media/shortlist.png)](docs/media/shortlist-report.png)

## Try it locally

With Docker and a current Docker Compose plugin, run the following from the repository root.

```sh
docker compose up --build
```

Open [Shortlist](http://127.0.0.1:4620/) or jump to the [example report](http://127.0.0.1:4620/#audit=example). The first build downloads Chromium. All ten checks, history, draft comparison, pasted answers and feed preparation work without an account or model key.

**Keep this workspace private.** It has a single shared history and no sign-in. The supplied Compose configuration binds to loopback. [Running and backing up Shortlist](docs/DEPLOY.md) covers private access, data retention and optional providers.

## One useful first session

1. **Try a buyer’s question.** Enter a product page, then expand Buyer context. Try a request like “Find a commuter backpack under $120 that fits a 16-inch laptop and has free returns.” Use the exact brand and a general category. Add an independent review URL if you have one.
2. **Inspect the report.** Expand a check to see what the reader found, where the rule came from and what to verify. Start with access restrictions. Buyer fit shows the actual supporting words, conflicts and missing details.
3. **Make one change.** Use the action plan to track work. Test revised copy, then choose **Compare live page** after publishing. Compare the new page with the proposed draft or the last audit of that URL. History preserves the original observations. Print the report to PDF or export JSON.
4. **Measure an answer.** Ask the same assistant a broad question and one with specific constraints. Paste each reply with links into Answers. Compare mentions, official-site citations and other brands. Record whether the assistant recommended the product. On a later audit, **Repeat question** sets up a fresh observation using the same wording and tracked names.
5. **Check the offer.** For products, review the prefilled merchant fields and export one US direct-seller discovery row as JSONL. Nothing is submitted. With provider keys, run a shopper test from the same audit to watch simulated shoppers explore the page or a local mock store.

The [example and revised report](http://127.0.0.1:4620/#audit=example-revised) use fictional products, sources and answers. The [research guide](docs/research.md) connects all nine references to the implementation, including what each study can and cannot tell you.

## What the score means

| Area | Checks |
| --- | --- |
| Discovery | Search crawler permissions, indexing and snippet controls, initial HTML versus rendered content |
| Relevance | Related questions, buyer requirements, trade-offs, intended audience |
| Trust | Evidence for claims, a supplied outside source, product and seller identity |

A pass earns one point, a partial earns half, and a gap earns zero. The score is the percentage of available points earned. Unchecked items are excluded. Fewer than four assessed checks leave a report unscored.

**The score measures evidence coverage.** It cannot establish indexing, ranking, recommendations or conversion. English copy checks use rules that can miss nuance. A partial browser replay can miss late or third-party content. Inspect the excerpts and compare like-for-like inputs. A blocked page or missing price may matter more than several passing checks.

## Optional services

Create a local `.env` from [the example](.env.example) only if needed. Restart the server or recreate the Compose service after changing it.

| Setting | Enables |
| --- | --- |
| `OPENAI_API_KEY` | Explicit, paid web searches from Answers. The question is sent without automatically adding the page or tracked names. `VISIBILITY_MODEL` selects the model. |
| `ANTHROPIC_API_KEY` | Shopper casting, browsing and analysis, including the existing panel, replay and retest workflow. |
| `GOOGLE_API_KEY` or `OPENAI_API_KEY` with Anthropic | Additional model families during shopper tests. A single test can make many billable calls. |
| `MONGODB_URI` | Optional external storage for the simulation engine. Audit history stays in local SQLite. |

Public URL audits contact the sites you supply. Draft audits and answer imports run locally. Keep secrets, private URLs and personal data out of inputs. Shopper tests can send site text, screenshots, drafts and instructions to the configured providers. They cannot place a real order. A simulated decision is a lead for user research.

## Run from source

Use Python 3.12, [uv](https://docs.astral.sh/uv/) and Node.js 24. Build the frontend before starting the API so it can serve the bundle.

```sh
uv venv --python 3.12 .venv
uv pip install -r requirements.txt -r requirements-dev.txt
.venv/bin/playwright install chromium
(cd web && npm ci && npm run build)
.venv/bin/uvicorn server:app --host 127.0.0.1 --port 4620
```

For live frontend development, keep the API running and run `npm run dev` from `web/` in a second terminal. Open [the development UI](http://localhost:4621/). The Vite proxy forwards `/api` to port 4620. See the [local API explorer](http://127.0.0.1:4620/docs) for request schemas.

### Verify a change

```sh
(cd web && npm run build && npm audit)
.venv/bin/python -m pytest -q
```

The default tests use local fixtures and mocked model responses. Browser tests exercise the production bundle and skip if it has not been built. The separate `evals/` suite can use paid providers and is excluded from the default run.

### Code map

- [Visibility engine](b2a/visibility/) handles constrained public fetching, extraction, checks, answer observations, merchant rows and SQLite history.
- [FastAPI server](server.py) joins audits to [shopper simulations](b2a/sim.py). The [shopper browser](b2a/shop_browser.py) limits live browsing and handles mock checkout locally.
- [React workspace](web/src/workspace/) presents reports, actions, answer tests, history, merchant rows and shopper setup.
- [Tests](tests/) cover parsing, network boundaries, storage, provider contracts and the end-to-end UI.

## Origins

This fork builds on [Will Agents Buy?](https://github.com/slxng1758/hackptonf26/tree/33116a2c909d064d1f806c0c1d7ff7bec80e8ca7), created at HackPrinceton Fall 2026 by Candy Xie, Sarah Ling and Jayden. It retains the original shopper engine, persona editing, replay, evaluation and memory features. See the [original project notes and credits](https://github.com/slxng1758/hackptonf26/blob/33116a2c909d064d1f806c0c1d7ff7bec80e8ca7/README.md).
