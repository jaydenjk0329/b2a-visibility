# Daily visibility monitor

Open the [seven-day walkthrough](http://127.0.0.1:4620/#audit=monitor-example&tab=monitor) after [starting Shortlist](../README.md#try-it-locally). Its two models, six questions, 84 replies, citations, reviews and orders are fictional. It makes no provider requests and saves nothing to your history.

![A fictional week of visibility for Fieldwork and two competitors](media/monitor.png)

## Try a decision in the walkthrough

1. In **Example A**, select the last day and switch from **Mentions** to **Recommendations**. The brand is still named in several replies. Only one of the six recommends it.
2. Under **Page fixes**, open the laptop question. Compare **Previous reply** with **Review reply**. The current answer mentions a competitor whose 15-inch sleeve misses the buyer’s 16-inch requirement. A rival mention alone says little about suitability.
3. Check the suggested edit against the saved product excerpt. On a real project use **Plan a page change** inside the reply. Save supporting copy and a proposed revision. Try a [fixed-source test](geo.md#compare-two-versions-with-identical-sources) before publishing through your own process. Recheck the live URL and keep the original question set for a comparable retest.
4. In **Positions**, check the ranking for the everyday cycling question. Fieldwork stays recommended on the last two days but drops from first to second. Select either position to read the explicit ranking.
5. In **Citations**, select a count to see the replies that linked to a page. Switch to **Example B** and filter to **Lost**. Compare exactly which source disappeared.
6. In **Revenue**, compare the two weeks. In the second week, 13 orders at $98 less one full refund give $1,176. The example illustrates recorded referrals. It cannot tell you what any individual assistant caused a buyer to do.

## Set up a real project

Start in [GEO projects](http://127.0.0.1:4620/#geo). Supply the exact page to track, the brand, category, rivals and a buyer question. A draft can measure mentions and human verdicts. Site citations, page links and revenue require a published page.

Use **GEO → Questions & imports** to check the saved wording. Put any market or language requirement in the question. The monitor sends the question text to the selected providers. The segment label, watchlist and site are for analysis. Exclude personal information, credentials and private details. Questions naming the tracked brand, alias, official site or competitor, and questions tagged **Other**, are ineligible for daily collection.

For a free baseline, paste answers or import JSONL. Open a new manual round and repeat the same questions to build a trend. You can review answers, plan edits and import order data without provider keys.

### Optional paid providers

Copy [the example settings](../.env.example) into a private `.env` only if you need API access. Configure just the providers you plan to use and restart the server. With Compose, recreate the service after changing the environment. A key’s presence makes the option available. Check model access and set spending controls at the provider before running.

| Choice | Server key | What the monitor records |
| --- | --- | --- |
| OpenAI | `OPENAI_API_KEY` | [Responses API with web search](https://developers.openai.com/api/docs/guides/tools-web-search/). The default is `gpt-5.4-mini`. Override with `VISIBILITY_MODEL`. |
| Perplexity | `PERPLEXITY_API_KEY` | [Agent API](https://docs.perplexity.ai/docs/agent-api/quickstart) using fast effort. Only citations attached to the reply count. |
| Claude | `ANTHROPIC_API_KEY` | [Messages with web search](https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool). The default is `claude-haiku-5-5`. Override with `VISIBILITY_CLAUDE_MODEL`. |
| Gemini | `GOOGLE_API_KEY` | [Direct generation](https://aistudio.google.com/api-reference/generate-content) with `gemini-3.5-flash-lite` by default. Override with `VISIBILITY_GEMINI_MODEL`. Search is off. Only mentions and manual verdicts are measured. |

These are API observations. ChatGPT and other consumer apps may use different models, personalization or retrieval settings. Shortlist leaves Google Search grounding off because [Google’s grounding terms](https://aistudio.google.com/docs/terms#grounding-with-google-search) restrict automated collection and monitoring. Generated URLs from this Gemini adapter stay in the reply text and never become citation evidence.

### Approve and stop a schedule

1. Open **Monitor → Schedule daily**. Select providers and questions. Choose a local time, IANA time zone such as `America/Chicago`, first run and duration of 1 to 30 days.
2. **Preview schedule** is free. Verify the exact prompts, selected models, first and last dates, and maximum requests. Each selected provider gets each question once per run. Four providers × three questions × seven days allows up to 84 requests. One provider request may generate multiple billable searches and tokens. An unsuccessful request can still cost money.
3. Confirm the spend acknowledgment and choose **Start daily monitoring**. The preview expires after 15 minutes or when the local date changes. There is no automatic renewal. **On approval** makes the first run due immediately. The second run uses the chosen time on the next local date.
4. Keep the Shortlist server and its SQLite storage available. The browser can be closed. The server checks for due work about every 15 seconds, with one local worker per API process. A busy worker may start later. An overdue slot can run on its local date. Past dates are skipped. A repeated clock time runs once at its first occurrence. A spring clock gap shifts the slot forward by the gap.
5. **Pause monitoring** stops further requests. A call already reserved may finish and be billed. **Run history** distinguishes attempted calls from saved replies. If a provider fails, remaining questions for that provider are skipped, the other providers can finish, and the schedule pauses. After a crash, an unfinished run is marked interrupted once its last update is ten minutes old. Shortlist never automatically retries an uncertain call. Inspect the saved data and use **New schedule** to approve any further collection.

A project allows up to 24 requests per run. `SHORTLIST_MONITOR_DAILY_LIMIT` defaults to 96 scheduled attempts across the workspace per UTC date. The counter survives restarts and project deletion. Manual tests, AI reviews and shopper simulations are separate. Set `SHORTLIST_MONITOR_DISABLED=1` or the limit to zero and restart to disable daily monitoring. Changing the saved questions, brand rules or configured models pauses affected schedules. Rerunning an audit creates another report. The original keeps its own schedule until paused, finished or deleted.

## Read trends and alerts

- **Model and questions** separates the provider, model label, collection method, search setting, recorded context, tracked names and exact set of unbranded questions. A different prompt, intent or segment can create a separate series. Manual and scheduled results never share a line. Percentage-point changes use the unrounded rates. Comparisons use up to the latest 30 matched rounds per series. Spacing represents rounds rather than elapsed time.
- **Visibility over time** averages repeat answers for each question, then gives every question one equal vote. The regular GEO tab summarizes individual replies. On the monitor, one missing result leaves the corresponding round rate unknown. On a chart point, use the arrow keys, Home or End. Select a competitor’s name to hide or show its line.
- **Mentions** counts each tracked name at most once per answer. Several brands can appear. **Competitor only** counts replies with at least one rival and no tracked brand. **Site citations** includes any official page. **Page citations** checks the audited document and keeps product variants distinct. **Recommendations** requires a human verdict for each reply. Review omissions and objections alongside favorable answers.
- **Page fixes** ranks the latest issues on the selected series, starting with losses of verified recommendations. A suggested change may reference the original audit snapshot. Check it against the current page. It is a proposed test, and Shortlist never edits a live website.
- **Positions** is for explicit rankings in observed answers. Open a cell, choose **Review answer → Recommended** and optionally record the brand’s position from 1 to 100. Leave the field blank for unordered picks. A repeated question shows its mean position only when every reply has one. A move to a larger number is a drop. An absent position stays unknown. **Export positions** includes the questions and ranks for this series. The name and wording experiment remains separate.
- **Alerts** shows changes per matched question, initially across all models. A loss of recommendations, explicit positions, links or mentions can trigger one. New objections and competitor gains can also trigger alerts. Compare the adjacent rounds, including their cited links. **Mark read** is reversible. Adjusting a verdict, changing brand rules or deleting replies recomputes the comparison. Removing a monitored reply permanently excludes that run from trends. Incomplete runs are still inspectable in **Run history**. Alerts are in-app only.
- **Citations** counts the distinct questions citing each URL in each round. Select a count to inspect the replies. A zero is a known absence. A dash is missing evidence. New and lost refer to changes between the latest two matched rounds. The seven-column window can move back through older rounds. Fragments, `utm_*`, `gclid`, `fbclid` and `msclkid` are ignored for document comparison.

Treat small changes as leads for review. An assistant can produce different answers even with the same wording. A short time series cannot establish the causal effect of a change or estimate a brand’s market share.

## Attribute revenue to recorded AI referrals

Use **Monitor → Revenue → Import orders** on a website project. Download its template or use the header below. Bring a CSV or TSV from your own order and analytics records. Match the recorded session source and original landing page to each paid order before import. Use the same reporting time zone and definition of gross sales across periods.

```csv
order_id,date,landing_page,session_source,gross,refunds,currency
demo-001,2026-06-10,https://fieldwork.example/products/drift-22,chatgpt.com,98.00,0.00,USD
demo-002,2026-06-11,https://fieldwork.example/products/drift-22,Claude,98.00,20.00,USD
```

The example rows are fictional. Use only the seven template columns. Remove names, email addresses, payment details, private URL parameters and chat paths. Use an opaque, stable transaction key. Keep the original order date and report cumulative refunds on the same row. Enter nonnegative decimal amounts without symbols or thousands separators. The limit is 5,000 rows and 2 MB per import. Choose one supported two-decimal currency and an inclusive window of up to 366 days.

1. **Preview orders** checks the audited URL and variant, selected dates, currency and session source. It accepts ChatGPT, Perplexity, Claude or Gemini as explicit labels, or the hosts `chatgpt.com`, `chat.openai.com`, `perplexity.ai`, `claude.ai` and `gemini.google.com`. A campaign tag alone, a Google search session, a referral count or a mention cannot create revenue.
2. Check the totals and exclusions. Identical order keys with matching details count once. Conflicting rows and previously counted orders in other saved periods are rejected. No matches leaves revenue unknown. Net revenue equals gross amounts less refunds, including fully refunded orders in the order count.
3. **Save revenue** keeps daily totals per source, period metadata and audit-specific fingerprints of order keys. The API processes the raw file for preview and save and discards the input. Keep the database private. Currency totals stay separate. A comparison requires the immediately preceding period of equal length in the same currency.
4. To correct refunds, import all rows for the exact same dates and currency, review the prior total and choose **Replace period**. Other overlapping periods in that currency are blocked. **Delete period** removes the saved totals and fingerprints. Deduplication is scoped to this audit, so avoid adding results from repeated audits of the same orders.

**Export revenue** saves only aggregate source and date totals for the selected period. General report JSON, print, trend CSV and citation CSV omit this order revenue. Other exports can still include site analytics and answer data. Keep exports and [backups](DEPLOY.md#data-and-backup) private. Revenue always covers the selected order period across providers. A source identifies an attributed session and cannot prove which answer generated a sale. For visits and conversion counts, see [Site outcomes](geo.md#compare-search-and-referral-outcomes).
