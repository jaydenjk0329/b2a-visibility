# Measuring and improving AI answers

Open [GEO projects](http://127.0.0.1:4620/#geo) to create a project or pick any saved audit. The [walkthrough](http://127.0.0.1:4620/#audit=geo-example&tab=geo) contains fictional replies from two illustrative models, two rounds and one proposed edit. Those records are read-only and never enter your history.

The [daily monitor](monitoring.md) adds provider schedules, a competitor chart, URL history, in-app alerts and order imports. Open the [fictional week](http://127.0.0.1:4620/#audit=monitor-example&tab=monitor) to follow a lost recommendation back to the two replies.

## Collect a baseline

1. Choose the page you want an assistant to cite, your exact brand, a generic category and up to five competitors. A draft works for brand research. It has no official domain, so it can’t measure site citations.
2. Edit the generated question set. Include a broad category question, an actual buyer request and a comparison. Put market, language, budget and buyer constraints in the question where appropriate. Segment labels are for analysis only.
3. Copy a question into a fresh assistant conversation. Record the exact model, search setting and relevant test context. Paste the answer, including inline links and any citations that didn’t copy. Remove personal information. Keep the same labels for future repeats.
4. Review the original reply. A brand name can appear in a warning, a comparison or a recommendation. Assign the verdict yourself. If the reply explicitly ranks the recommended options, record the brand’s **Shortlist position**. Leave unordered lists blank. Review omissions as well as positive replies to avoid selecting only favorable cases.

You can also run explicitly approved paid tests. OpenAI, Perplexity and Claude use web search. Gemini runs with search off and supplies no verified citations. An API search and a consumer assistant session are different collection methods. Creating a question set, importing answers and reviewing them never starts a paid request.

**Run question set** preselects only discovery questions. Check the reason beside any unchecked question. If a buyer names your brand, an alias, a competing brand or an official site, the reply can still help you study that comparison. You can select it or an **Other** question deliberately. The confirmation counts the extra paid requests, including repeats across providers. These replies stay available under **Answers** and do not enter discovery rates.

### Check the page before collecting answers

In **What can your page answer?**, select a planned buyer question. Read the price, size, material and policy checks beside the matched passages. A match shows where to look. Check the exact product, region and conditions before using a passage as support. A review or a competitor’s claim cannot establish what your page promises.

For a limit such as “no more than 4 inches in diameter,” inspect the size table for the correct variant, measured part and unit. A width or an opening measurement alone cannot establish fit. Shortlist flags the comparison for review. For a budget question, check price and availability together. A discount on a sold-out variant may be irrelevant to the buyer.

**Reported searches** uses only queries supplied with replies in the selected group and round. Paste the searches shown by the assistant with the original answer, one per line. A provider can omit searches. Check each query against its replies. The view shows up to 20 distinct searches ordered by reply count. Never enter a guess here. Put a question you want to test in the plan.

Use **Page evidence** to check who is responsible for the content, what was measured, who was quoted and where a reader can verify it. For a URL, review titles, dates, repeated text and media cues when available. A narrow resize can expose layout problems. Verify the result on a real phone. These are English-language cues and do not change the page score. **Export evidence** saves all three views as text for the person editing the page.

### Import an existing sample

Download the template under **Import answers**. Enter one JSON object per line or a JSON array of up to 40 replies. A file may contain up to 2 MB. Review the data before importing. Each submission creates new observations, even for identical text.

```json
{"intent":"specific","prompt":"Which commuter bags fit a 16-inch laptop under $120?","brand":"Fieldwork","competitors":["Bridge","Junction"],"segment":"Laptop fit","engine":"Example A","search_setting":"on","context":"US · English","text":"The Fieldwork Drift has a padded sleeve. https://fieldwork.example/products/drift-22","sources":["https://carryguide.example/drift"],"queries":["commuter bag 16 inch sleeve under $120"]}
```

Use `"on"`, `"off"` or `"unknown"` for `search_setting`. Optional `queries` accepts up to 20 strings of at most 600 characters each. Older imports have an unknown setting and empty context. The recording timestamp reflects when Shortlist received the answer. Include the original collection window in your notes when working with historical data. A missing source list in a pasted reply cannot establish the absence of a citation.

## Choose brand spellings and official sites

Use **Brand settings** to review alternate spellings and other sites you control. Enter up to ten names for one tracked brand and five extra registered domains for the audited property. The main domain already includes its subdomains. A separately hosted store on a recognized private suffix counts as its own site. The tool rejects some common shared platforms. It cannot verify domain ownership or recognize every marketplace.

Use precise names. A short word shared with another company can introduce false positives. Names use case-insensitive word boundaries. A recognized bibliography or a bare domain alone does not count as a name in prose. If a prompt includes the brand, one of the chosen spellings or one of the official sites, it stays out of discovery.

**Preview changes** reports net changes across all replies, including branded questions. Review the examples before applying them. Additional names apply when that brand is the subject. Sites apply to all replies in the project. If an outside site already has a saved classification or note, review and clear it before adding the site. A draft supports names only.

Matching recalculates across saved rounds. Original text, annotations and manual verdicts stay in place. Clear the extra names and sites and preview the reset to restore original matching. A direct recheck with the same final URL carries settings forward. Cross-audit comparisons exclude different matching settings.

## Read the result

Each group has one model, collection method, provider, search setting, context and set of tracked names. The discovery measures exclude prompts containing the tracked brand, its known site or a tracked rival. Questions of type `other` remain available for separate research.

| Measure | Numerator | Denominator |
| --- | --- | --- |
| Brand mentions | Replies that name the brand in prose | Eligible replies |
| Site citations | Replies with at least one official link | Replies with known citation status |
| Audited page links | Replies that link to the final audited URL | Replies with known page link status |
| Recommended | Replies a reviewer marked recommended | Reviewed replies, including unclear verdicts |
| Competitor only | Replies that mention a tracked competitor and omit the brand | Eligible replies |
| Share of mentions | Replies that name this brand | All brand and reply pairs with a mention across tracked names |

Any one brand counts at most once per reply. A neutral mention and a negative mention both count. Market share, rankings, conversions and consumer sentiment require different evidence.

Open **Audited page links** to trace replies that linked to this page, other official pages only, or no official site. A returns policy can be a good answer to a returns question. Inspect it before deciding to edit the product page. Each reply counts once. An observed direct link establishes a hit. An incomplete citation list can confirm a site link while leaving the exact page unknown. Drafts have no audited URL.

The comparison ignores fragments, `utm_*` parameters, `gclid`, `fbclid` and `msclkid`. It preserves the scheme, host, case of the path, trailing slash and order of other parameters, including product variants. No cited URL is opened for this comparison. Check possible redirects or equivalent variants yourself. **Answers CSV** includes the audited URL, the result and the original matching links.

For an inline link, Shortlist divides words in its sentence among distinct linked URLs. The position adjustment multiplies each contribution by `exp(−i / N)` where `i` starts at zero and `N` is the number of sentences. The dashboard reports the arithmetic mean for replies with a positionable official link. A separate source list supplies no position. These estimates adapt the [original GEO study](https://arxiv.org/html/2311.09735v3#S2.SS2.SSS1). They cannot verify which source supports a claim or how a system retrieved it.

## Compare broad and specific buyer needs

Open **Brand presence → Buyer context and demand** on a set of eligible answers. Start with the broad and specific cards and read the actual replies. Try a realistic buyer constraint such as carry-on dimensions. Vary one condition at a time in the question. A segment label alone does not change what a model sees.

Each exact question carries equal weight here. Shortlist first calculates the fraction of replies mentioning a name for that question. It averages those fractions across questions. One exact text tagged both broad and specific stays in the overall calculation and out of both intent groups. The main dashboard still reports the fraction of replies. The two rates can differ when some questions get more repeats.

**Add search demand** accepts average monthly branded keyword volumes for a single category, source, market and time window. Use a comparable source independent of these replies. An unknown volume stays blank. Zero records a measured zero. The reference is shared across rounds and models with the same tracked names and collection context within this audit. Changing a reference recalculates the comparison for these groups. It never changes the underlying observations or score. A reference applies only to the names you supplied. Check names with unrelated meanings before using the figures.

- A brand’s index is 100 times its question-weighted rate divided by the mean rate across these names. An index of 100 is average among tracked brands in this view. With no mentions the index is unavailable.
- Where at least three names have a complete reference with distinct volumes and there are mentions, the method details show a descriptive line. The slope uses ordinary least squares on brand mention rates in percentage points versus `log10(1 + monthly searches)`. A tenfold increase in one plus volume is one unit on this scale. A second calculation retains only brands mentioned in at least five replies in the selected view, if enough remain.
- For 10 to 1,000 unique questions the app resamples whole questions 1,000 times, preserving all brands and all replies for each sampled question. The middle 95% shows sensitivity to this particular question mix. The display thresholds are local choices. Neither resampling nor a fitted line makes a small watchlist representative of an industry.

Use **Export comparison** for a separate file with the selected model, round, labels, rates and source. It includes the supplied volumes. The overall GEO text report omits the reference. Keep commercial data private. Check any pattern on new questions before acting on it. These figures cannot isolate the effect of a brand name, estimate market share or prove that editing a page caused an increase.

## Investigate one miss

- Open a buyer question and read the full reply. Check the cited URLs, named competitors and any search queries actually reported by the provider. Look for mismatches between a brand mention and the buyer’s real constraints.
- Expand a domain and inspect the particular link. Classify ownership and commercial relationships manually. A different domain may belong to a rival, a retailer or an affiliate. A label applies to that URL across this project.
- Open **Citations by source type** to see the sources used in all replies or just in replies naming a rival and omitting your brand. Select a type to read the matching replies. Only replies with URLs enter the denominator. Multiple links of the same type count once per reply. Several types can appear in a single reply. Community platforms may be recognized automatically. Check ownership and commercial disclosures before labeling a page independent.
- Use **Inspect as source** or **Inspect as competitor** to read the selected public pages. Review the selection first. A new research scan replaces earlier scan results and clears its optional model review.
- To compare search with generation, paste up to ten ordered organic Google URLs from the same question and record market, language and date. Shortlist compares exact normalized URLs, ranks and unique domains. No query goes to Google. Different parameters can hide a URL match. Shared results cannot establish the assistant’s retrieval path.
- Choose **Plan a page change**. Select the exact supporting passages and write one proposed edit. Retain units, qualifications and a source. Numeric and quotation checks detect some discrepancies. Human review is still necessary. The editor stores a snapshot of the selected passages with this reply. Deleting the answer also deletes its proposed change, organic comparison and fixed source tests.

## Compare two versions with identical sources

Open a reply, save a proposed change, then choose **Test with fixed sources**. This is a controlled copy exercise. The assistant sees your passage in both chats. It can show how an answer handles a change once supplied with it. Visibility in live search requires its own retest.

1. Choose the original page passage to replace. Add one to four outside excerpts. Pick saved research linked to the reply or paste a public URL and a short passage you have permission to use. Pasted material is labeled and left unverified. Check availability, factual support and any missing conditions.
2. **Prepare prompts** saves the comparison locally. The text sent to the clipboard includes the question, instructions, document titles and excerpts. Confirm that nothing sensitive appears there. No service is called by this action.
3. Use the same model and two fresh chats with search disabled. Paste one full prompt into each. Copy each answer back with its bracketed source numbers. Keep the model and test conditions consistent across repeats. The app cannot enforce model settings or confirm an assistant followed its instructions.
4. Optionally compare the two responses by hand. The seven questions cover relevance, reliance on the source, distinctive facts, prominence, contribution, follow-up interest and variety of details. Skip any judgment you cannot support. These are reviewer impressions. They have no effect on counts or page readiness.
5. Choose **Compare replies**. Inspect each citation and the passages that were provided. **Add a pair** swaps which prompt shows the revision. **Export test** retains the documents, exact answers, measures and notes.

Only the proposed passage changes within a pair. The source number and ordering remain fixed. An inline reference to only a competing document can establish zero target credit. Missing, unsupported or out-of-range references leave the answer unmeasured. Averages exclude pairs where either answer lacks a usable reading. The citation weights use the same approximation as the main report.

A saved test retains the proposal it used even after you edit or remove the current proposal. Find it under **Fixed source tests** or **Review excluded replies**. Removing a recorded answer removes its saved tests. Export any work you want to retain before deleting it.

## Separate the name from the wording

Open a saved source test. Choose **Compare name and wording**, or **View name and wording test** if one already exists. Use comparable offers that respond to the same neutral question. An editorial article or a policy excerpt may be useful evidence for a citation test and still make a poor alternative in a product ranking.

1. Choose the exact model, context and a fictional stand-in for the brand. Optional product names are replaced in each version. Preserve relevant features, quantities, price and availability. Review any warnings about the length or numbers. Ask someone else to check that both passages convey equivalent facts.
2. Choose **Prepare ranking test**. Four prompts cross the real and invented labels with the original and revised copy. The other offers and their order stay fixed for those four prompts. Review them before sharing. Shortlist removes common links and masks known spellings, but distinctive language, addresses or product details can still reveal the brand. A fictional name may also have associations.
3. In four fresh, independent chats on the same model with search off, use one prompt per chat. Save each ranking as an array of option numbers, best first. For example, `[2, 1, 3]` puts option 2 first. Every option must appear once. If the reply is unusable, keep that limitation in your study notes and repeat the prescribed order. Do not invent a ranking.
4. Repeat for the next order. Shortlist shuffles the starting order, then rotates the offers through every position. It varies the order of the four prompts. With two offers this requires eight rankings. With five it requires twenty. You can leave after saving an order and resume later. **Undo last order** removes the latest set of four and hides the summary until the rotation is complete.
5. Inspect the raw rankings and **Export test**. Each version’s position is averaged over orders. A positive revision gain means it ranked higher with the new wording. A positive name gain means it ranked higher under the real name. The difference between revision gains shows whether that particular edit behaved differently under the two labels.

This is a manual preference task on supplied excerpts. It cannot verify that a respondent used the requested model or settings, establish brand bias across buyers or show that the public page can be found. Changing an experiment does not rewrite saved tests. Deleting the source test also removes its ranking records.

## Retest after a change

**Test as draft** creates a separate page audit. Supply enough context to make that comparison useful. Neither a draft nor a higher readiness score changes what a public engine can access.

After publishing through your own process, rerun the original URL to check the public version. Start a **New round** to repeat the same questions on an existing project, or open GEO on the refreshed audit to repeat from the previous audit of the same URL. Record the change and date. Select the correct baseline, keep collection conditions fixed and review both favorable and unfavorable replies.

The headline rates give every reply equal weight. A matched comparison first calculates a rate within each exact question, intent and segment. It then gives those questions equal weight, using only pairs with eligible data for the measure in both rounds. If one question is repeated more often than another, the two summaries can differ. Inspect raw counts, changes in cited domains and market context. A change in a small sample cannot establish cause.

**Export GEO** saves the selected group with evidence and matched counts as plain text. **Print / PDF** uses the selected view. **Answers CSV** includes raw observations across rounds. **JSON** includes the answer history and site outcomes. The separate **Export revenue** action covers AI referral order totals. Exports can contain private data. Keep the workspace and files private.

## Compare search and referral outcomes

Open **Site outcomes** on a project with a public URL. The [fictional walkthrough](http://127.0.0.1:4620/#audit=geo-example&tab=geo) has two 28-day periods per example. To record your own observations, choose a report, enter inclusive dates and describe the filters, market and time zone. Reuse the same wording when you add the next period.

| Report | What to measure | Example columns for CSV or TSV |
| --- | --- | --- |
| Google Search · AI features | One page in the [Generative AI performance report](https://support.google.com/webmasters/answer/16984139). The report covers supported Google Search AI experiences together. | `Page,Clicks,Impressions` |
| Google Search · Web report | The page in Web search performance. Keep this series separate because the two reports can overlap. | `Top pages,Clicks,Impressions` |
| Referral sessions | Sessions landing on the audited page from one named referral source. Enter a conversion goal if you report how many of those sessions met it. Count each qualifying session once. | `Page,Source,Sessions,Converted sessions` |
| Search Console · Query group | A group in [Search Console Insights](https://support.google.com/webmasters/answer/16308503) for the domain property. Keep a reported share interval such as `20–40%` intact. | `Query group,Impressions,Impression share` |

Use **Enter totals** or **CSV or TSV**. For a file, use an English header row, UTF-8, a single reporting period, up to 1,000 records and 2 MB. Use the full final page URL including any variant query. The importer selects a single matching row and discards the rest. It also matches the source for referrals, or the group label for property data. Aggregate any breakdowns in your reporting tool first. Leave unavailable converted sessions blank. Query groups need at least an impression count or a share interval. Review preliminary dates and check exported zeros in Search Console before saving.

**Preview period** recalculates rates from counts. Verify the report type, dates, filters, target and totals, then save. **Compare periods** offers earlier, non-overlapping periods of equal duration for the same target, report and labels. A previous audit of the same URL can supply the baseline. A dash indicates an unavailable value. A rate change uses percentage points. A topic can suggest a buyer question for an evidence check, but the group does not reveal the original search phrase or which page was cited.

Only submit aggregate data you have permission to use. The local API reads the submitted file for preview and validation. It stores the selected totals, scope, dates and labels. Avoid uploading raw event logs or personal information. **Export periods** saves this audit’s records as CSV. GEO text and print omit them unless you check **Include all saved periods**. Report JSON includes these site outcome periods. [Imported order revenue](monitoring.md#attribute-revenue-to-recorded-ai-referrals) is exported separately.

These are owner-reported observations. Shortlist does not connect to a Google account, install tracking or verify a purchase. An increase in referred sessions after an edit can have many causes, including a new promotion, changed tracking or seasonal demand. Check the original analytics before drawing conclusions.
