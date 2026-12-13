# Shortlist

**See which brands AI assistants recommend, which sources they cite and where buyers pass you over.** Shortlist is a private workspace for generative engine optimization (GEO). Start with a public URL or draft, record real answers, check competing sources, test a supported change and repeat the same buyer questions.

[![Fictional daily visibility monitor for a commuter backpack, showing competitor trends, a lost recommendation and AI referral orders](docs/media/monitor.png)](docs/monitoring.md)

## Try it locally

With Docker and a current Docker Compose plugin, run the following from the repository root.

```sh
docker compose up --build
```

Open [GEO projects](http://127.0.0.1:4620/#geo), the [seven-day monitor](http://127.0.0.1:4620/#audit=monitor-example&tab=monitor), the [fictional GEO walkthrough](http://127.0.0.1:4620/#audit=geo-example&tab=geo), the [page audit example](http://127.0.0.1:4620/#audit=example) or the [robots.txt checker](http://127.0.0.1:4620/#robots). The first build downloads Chromium. Page audits, research scans, rule previews, drafts, answer imports, comparisons and feed validation all work without a model key.

**Keep this workspace private.** It has a single shared history and no sign-in. The supplied Compose configuration binds to loopback. [Running and backing up Shortlist](docs/DEPLOY.md) covers private access, data retention and optional providers.

## Monitor AI visibility

Open **Monitor** in a saved project. Compare matched questions over time, see which competitors gained mentions and trace each citation to the original reply. In-app alerts flag losses, lower reviewed shortlist positions and objections. **Page fixes** prioritizes lost recommendations and shows relevant evidence from the saved page. You can build manual trends without any model keys.

The [daily monitoring guide](docs/monitoring.md) explains optional scheduled API runs, request limits, pause and recovery. **Revenue** accepts a reviewed CSV or TSV of paid orders with an AI session source and matching landing page. It subtracts refunds and keeps currencies separate. The fictional walkthrough uses 84 replies and two weeks of sample orders.

## Measure real answers

[The GEO guide](docs/geo.md) walks through checking evidence for planned questions and reported searches, free imports, optional provider runs, reviewing recommendations, identifying outside sources, comparing Google organic results, testing an edit and measuring matched retests. A mention, a citation and a recommendation each have their own denominator. Page readiness stays separate from all three.

The [buyer context comparison](docs/geo.md#compare-broad-and-specific-buyer-needs) gives each question equal weight. Compare broad questions with specific needs, then add independent branded-search volumes if available. A separate [name and wording test](docs/geo.md#separate-the-name-from-the-wording) rotates supplied offers through every position and keeps its rankings out of discovery rates.

In **Site outcomes**, add Search Console pages, query groups or referral sessions by hand or from a CSV or TSV. [Compare matching periods](docs/geo.md#compare-search-and-referral-outcomes) and turn a reported topic into a new buyer question. These optional totals stay separate from model answers.

## Investigate a page

1. **Try a buyer’s question.** Enter a product page, then expand Buyer context. Try a request like “Find a commuter backpack under $120 that fits a 16-inch laptop and has free returns.” Use the exact brand and a general category. Add an independent review URL if you have one.
2. **Inspect the report.** Expand a check to see what the reader found, where the rule came from and what to verify. Start with access restrictions. Buyer fit shows the actual supporting words, conflicts and missing details.
3. **Check the surrounding evidence.** In Research, select up to 12 linked pages, three competing offers and five review articles. Compare the same buyer requirements across pages. Inspect the quoted evidence and eligibility conditions. A new scan replaces the previous scan and its AI review on that audit.
4. **Measure actual replies.** In Answers, build a set of buyer questions and choose the names to track. Paste one answer, import JSONL, or explicitly run paid searches. Record whether the assistant recommended the product. Compare unprompted mentions, site links and reviewed recommendations by model and buyer segment. Open **Audited page links** to see which replies link to the exact page and which cite another official page. Inspect inline citation placement and the overlap of sources cited in matched replies. Test a branded question in Research to find possible reviews.
5. **Prepare a revision.** Download a brief from the action plan. Test new copy with the evidence open, then choose **Compare live page** after publishing. Reuse the earlier question set with the same models and capture fresh results. Export the report as PDF or JSON and the replies as CSV.
6. **Review the offer.** Save a US product row or check a UTF-8 JSONL, CSV or TSV file of up to 500 items and 2 MB. Check variant identifiers, effective sale price, shipping, stock and return terms. Download validated JSONL. The [field guide](docs/merchant-data.md) lists supported formats and setup requirements. Nothing is submitted. With provider keys, you can also run a separate simulated shopper test against the page or a local mock store.

The [example and revised report](http://127.0.0.1:4620/#audit=example-revised) use fictional products, sources and answers. The [research guide](docs/research.md) connects all nine references to the implementation, including what each study can and cannot tell you.

## Check a robots.txt file

Open [robots.txt](http://127.0.0.1:4620/#robots). Supply a page URL to test its path and query. A domain or a direct file URL tests the homepage unless you specify another path. The live check requests the rules file and follows public redirects. It never requests the page being tested.

Choose **Try edits** to compare proposed rules with the live decisions for that path, or **Paste rules** to paste text or load a local UTF-8 file without a domain. The checker shows the matching group, line and rule when available. It reports OAI-SearchBot and Googlebot for scoring, plus PerplexityBot and GPTBot for context. Training permissions are independent. A missing file (404 or 410) applies no restrictions in this check. Other unsuccessful responses, unreadable content and files over 500 KiB leave access unknown. Check actual visits, caching and access controls separately.

The full audit checks the reader’s own `ShortlistAudit` permissions before contacting the page, the optional outside review, each redirected destination and same-origin browser resources. Unreadable rules or an explicit block stop the affected read. A resource that the reader may fetch can still be restricted for search crawlers. The report flags those differences.

## What the score means

| Area | Checks |
| --- | --- |
| Discovery | Search crawler permissions, indexing and snippet controls, initial HTML versus rendered content |
| Relevance | Related questions, buyer requirements, trade-offs, intended audience |
| Trust | Evidence for claims, a supplied outside source, product and seller identity |

A pass earns one point, a partial earns half, and a gap earns zero. The score is the percentage of available points earned. Unchecked items are excluded. Fewer than four assessed checks leave a report unscored. The score also pauses for blocked search crawlers, unverified public crawl rules, indexing or snippet restrictions, buyer conflicts, inconsistent prices, ambiguous offers with a budget, conflicting stock signals, an unavailable offer for a buyer or apparent criticism in a supplied article. Review the evidence and rerun to verify changes. Older reports retain their original scoring method.

**The score measures evidence coverage.** It cannot establish indexing, ranking, recommendations or conversion. English copy checks use rules that can miss nuance. A partial browser replay can miss late or third-party content. Inspect the excerpts and compare like-for-like inputs. A blocked page or missing price may matter more than several passing checks.

## Optional services

Create a local `.env` from [the example](.env.example) only if needed. Restart the server or recreate the Compose service after changing it.

| Setting | Enables |
| --- | --- |
| `OPENAI_API_KEY` | Paid [web searches](https://developers.openai.com/api/docs/guides/tools-web-search/) and optional [structured reviews](https://developers.openai.com/api/docs/guides/structured-outputs/). Choose a search model with `VISIBILITY_MODEL` and optionally override the review model with `VISIBILITY_REVIEW_MODEL`. |
| `PERPLEXITY_API_KEY` | Paid searches using the [Perplexity Agent API](https://docs.perplexity.ai/docs/agent-api/migrate-from-sonar/overview) with fast effort. |
| `ANTHROPIC_API_KEY` | [Claude web search](https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool) with optional `VISIBILITY_CLAUDE_MODEL`. Also enables shopper casting, browsing and analysis. |
| `GOOGLE_API_KEY` | Gemini API answers with search off. Override the model with `VISIBILITY_GEMINI_MODEL`. No Gemini citation tracking. |
| `SHORTLIST_MONITOR_DAILY_LIMIT` | Maximum scheduled API requests across all projects per UTC date, default 96. Set `SHORTLIST_MONITOR_DISABLED=1` and restart to disable daily collection. |
| `GOOGLE_API_KEY` or `OPENAI_API_KEY` with Anthropic | Additional model families during shopper tests. A single test can make many billable calls. |
| `MONGODB_URI` | Optional external storage for the simulation engine. Audit history stays in local SQLite. |

The answer providers receive only the question text as user content. A manual set allows up to 24 paid requests per confirmation. A daily schedule needs its own explicit approval for up to 24 requests per day for 1 to 30 days. Keep the server running for daily monitoring. Each request may use multiple searches. A stopped or failed run retains earlier answers. The optional AI review sends selected excerpts, titles, brand, category and the buyer request. It can include unpublished copy. Check the quoted text and interpretation yourself.

Public audits and research scans contact the selected sites. A draft audit and answer import need no external service. Keep secrets, private URLs and personal data out of inputs. Order files should contain only the template columns with opaque order keys. Shopper tests can send site text, screenshots, drafts and instructions to the configured providers. They cannot place a real order. A simulated decision is a lead for user research.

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

With Playwright WebKit installed, run `SHORTLIST_TEST_BROWSER=webkit .venv/bin/python -m pytest -q tests/test_workspace.py` to check the same workflows in WebKit. Both engines check print layout. Chromium also verifies PDF output.

### Code map

- [Visibility engine](b2a/visibility/) handles constrained public fetching, extraction, checks, answer observations, merchant rows, [owner-supplied outcome reports](b2a/visibility/outcomes.py) and SQLite history.
- [FastAPI server](server.py) joins audits to [shopper simulations](b2a/sim.py). The [shopper browser](b2a/shop_browser.py) limits live browsing and handles mock checkout locally.
- [React workspace](web/src/workspace/) presents reports, actions, answer tests, history, merchant rows and shopper setup.
- [Tests](tests/) cover parsing, network boundaries, storage, provider contracts and the end-to-end UI.

## Origins

This fork builds on [Will Agents Buy?](https://github.com/slxng1758/hackptonf26/tree/33116a2c909d064d1f806c0c1d7ff7bec80e8ca7), created at HackPrinceton Fall 2026 by Candy Xie, Sarah Ling and Jayden. It retains the original shopper engine, persona editing, replay, evaluation and memory features. See the [original project notes and credits](https://github.com/slxng1758/hackptonf26/blob/33116a2c909d064d1f806c0c1d7ff7bec80e8ca7/README.md).
