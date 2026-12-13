# How the research shaped Shortlist

Shortlist asks three different questions. Can a search system read this page? Does the page give a particular buyer enough information to decide? When an assistant answers that buyer, what does it actually say and cite?

The first two questions lend themselves to repeatable page checks. The third requires an observed answer. A shopper simulation adds another perspective once someone has already reached the page. Mixing these measurements into one prediction would hide the difference between being retrieved, being mentioned and being chosen.

The [GEO workflow](geo.md) connects the three questions. It keeps source ownership reviews, saved passage evidence, before-and-after counts and explicitly labeled experiments separate from the page score.

## The nine sources

### 1. Which crawlers have access?

[OpenAI’s crawler overview](https://developers.openai.com/api/docs/bots) separates search discovery, training and user-initiated page visits. A site owner can allow search crawling while keeping a different training preference. An interactive visit may work even when a search crawler cannot visit.

**In Shortlist** the access check evaluates the final URL path against robots.txt separately for OAI-SearchBot and Googlebot. GPTBot is shown for context and never affects the result. The [standalone checker](http://127.0.0.1:4620/#robots) also evaluates [PerplexityBot](https://docs.perplexity.ai/docs/resources/perplexity-crawlers) separately. It uses the same parser to compare proposed changes and show the selected group, winning path directive and line when traceable. The [Robots Exclusion Protocol](https://www.rfc-editor.org/rfc/rfc9309.html) and [Google’s implementation guide](https://developers.google.com/crawling/docs/robots-txt/robots-txt-spec) explain matching and crawler-specific differences. A missing file and an unreadable file have different meanings. Shortlist cannot see firewall rules, verified crawler visits, or a provider’s index. The full reader first checks its own permissions at every page hop. It skips a destination when its rules cannot be read or exclude ShortlistAudit. Check server logs if the rules appear to allow access but requests still fail. A request for the rules file alone cannot prove a page was read. The ad-checking agent and interactive user visits serve separate purposes.

### 2. Can a page answer related searches?

[Google’s guide to AI features](https://developers.google.com/search/docs/appearance/ai-features) describes how a question may lead to related searches across topics. See also the [current optimization guide](https://developers.google.com/search/docs/fundamentals/ai-optimization-guide). Eligibility depends on the usual search foundations, including indexing and snippet availability. A special AI file or a page for each permutation of a question is unnecessary.

**In Shortlist** the indexing check inspects HTTP status, robots directives, snippet controls and canonical URLs. Buyer fit asks a short set of related questions appropriate for a product, software, service or general website. For instance, a buyer evaluating a subscription needs to know both the advertised price and what happens at renewal. A separate research scan reads the initial HTML of selected linked pages, prioritizing help, testing, comparison and policy information on the same origin. It checks the reader’s crawl permissions before visiting those pages. A statement on a linked policy only suggests where to verify a claim. These are suggested questions. Actual search queries and eligibility require separate evidence, including the site owner’s Search Console data.

### 3. Which facts depend on JavaScript?

[Google’s JavaScript SEO guide](https://developers.google.com/search/docs/crawling-indexing/javascript/javascript-seo-basics) distinguishes crawling, rendering and indexing. The first response matters even when the final page looks complete. An initial noindex directive may stop rendering before client code can remove it. Links also need destinations a crawler can follow.

**In Shortlist** a bounded Chromium pass compares visible text, main heading, navigation, price, purchase cues and selected metadata against the initial HTML. The reader checks observed resource paths, open shadow links and changes in offer values, titles and descriptions. Both versions contribute indexing directives. Preferred URL comparisons retain subdomains and variant queries while discounting common campaign parameters. A `data-nosnippet` section is reported separately from a page-wide limit. A reader that cannot run the page leaves the comparison unassessed. Consent dialogs, third-party scripts, timing and personalization can change the result. Verify important differences with the site’s own rendering tools and URL Inspection.

### 4. Does this exact offer fit the buyer?

[OpenAI’s shopping guide](https://help.openai.com/en/articles/11128490-shopping-with-chatgpt-search) explains why the same product can be a good match for one request and a poor match for another. A product may be available from several merchants. The selected variant, availability, shipping and final price can change which offer a person would choose.

**In Shortlist** an optional buyer prompt drives the requirements check. A strict budget of “under $100” excludes a $100 item. An inclusive limit of “up to $100” permits it. Conflicting amounts, multiple offers and negated matches call for review. A smaller stated laptop limit can conflict with the requested size. Direct material descriptions can contradict an exclusion such as “without leather.” For a delivered budget, one unambiguous shipping charge can establish a pre-tax subtotal. Uncertain taxes, currency and conditional rates still need review. Stock checks compare the offer metadata and visible wording. An explicit request for immediate availability conflicts with sold-out or preorder stock. A benefit available only on a different plan or variant calls for review. The optional model review tests contextual fit using the stored excerpts. Its findings must cite verbatim passages and direct claims about the offer need primary evidence. A quote check can catch an invented passage while still missing an incorrect inference. The shopper test carries the question forward. Word matches cannot establish suitability. The displayed subtotal cannot establish a final checkout total.

### 5. Why choose this over an alternative?

[Google’s people-first content guidance](https://developers.google.com/search/docs/fundamentals/creating-helpful-content) asks authors to show original work, who produced it, how it was made and why it helps readers. An honest comparison explains where an alternative performs better.

**In Shortlist** the comparison check looks for both a trade-off and concrete product detail. Full evidence credit looks for a test, quantity and possible outcome. A duration alone gets partial credit. An apparent outcome still needs verification. A useful revision might identify the two products tested, load, duration and observed result. Compare public offers against the same buyer request under Research. A competing product’s claim cannot fill a gap on the audited page. The revision brief brings unanswered questions, citations, differences and follow-up tests into one document. Add only verifiable details. The tool cannot establish authorship, expertise, accuracy or trustworthiness from wording.

### 6. What did the original GEO experiment measure?

[Aggarwal et al., *GEO: Generative Engine Optimization*](https://arxiv.org/html/2311.09735v3) built a benchmark of roughly ten thousand queries. In the main experiment, the generator received a set of retrieved sources. The authors measured the contribution of a source to the generated response, including citation position and attributed text. They also tested a smaller sample with Perplexity. The effects of edits such as adding supporting statistics, quotations or citations varied across topics and metrics.

**In Shortlist** the proof check asks for support that a reader can follow. Draft comparison shows what evidence the revision added or removed. Changing a supplied passage in an experiment does not demonstrate that an open search system will find a newly edited page. No uplift estimate from the paper is built into the score.

An answer with an identifiable inline site link shows an estimate of how much text is associated with that site. Shortlist approximates sentence boundaries from punctuation and line breaks. It splits each sentence’s words evenly across distinct linked URLs and totals the site’s portion over all response words. The second estimate multiplies each contribution by `exp(-i / n)` before summing, where `i` starts at zero and `n` is the sentence count. Position labels start at one for readers. For example, one of two equally long sentences contributes 50% when it alone cites the site. If it is the second sentence, its position-adjusted share is about 30.3%. The app excludes recognized trailing English reference lists. Standalone pasted URLs without an anchor in prose yield no position estimate. A citation may support only part of a sentence.

### 7. Where does independent evidence enter the answer?

[Chen et al., *How to Dominate AI Search*](https://arxiv.org/html/2509.08919v1) compared the sources surfaced by different search and answer systems. Earned coverage appeared frequently in some comparison tasks. The source mix changed with the engine, language, market and intent. Categorizing sources as editorial, brand-owned or social also involves judgment. The study captures a particular period and set of prompts.

**In Shortlist** the primary audit accepts one review or test article. A Research scan can investigate five more. Shortlist checks the registrable domain and shows an exact brand mention in context. It flags potential criticism, a lack of testing and commercial disclosures separately from firsthand test language. A bare mention gets limited credit. A branded research prompt can surface leads for the scan without adding to unprompted discovery counts. Separately, the Answers view lists links found in a real response. Another domain can still be owned by the same company, carry sponsored material or criticize the product. Inspect the author, incentives, date and actual claim before relying on it.

For up to twelve matched pairs, Answers shows how many distinct URLs or registrable domains the replies share over the number seen in either reply. This is Jaccard overlap. The latest answer from each model must match on the exact question, intent, segment, collection method and tracked names. A missing list or uncertain link status skips that comparison. These are observed citations. They do not describe the entire pool of retrieved sources.

### 8. Does more specific context change the result?

[Monaco, Lenti and Pierri, *The Popular Get More Popular*](https://arxiv.org/abs/2611.07614) distinguish brand mentions from references to the brand’s own site. Their [full paper and appendices](https://arxiv.org/html/2611.07614v1) include an Italian-market audit using 80 prompts, with broad and persona-specific requests, and a controlled comparison of five supplied pages. Adding buyer context sometimes changed the set of brands. Rewording the same underlying facts produced limited ranking gains in the controlled task.

**In Shortlist** specify a real audience, then compare a broad question and a more constrained one. For a fair comparison, use the same engine, collection method and tracked brand. Prompts that supply the brand are flagged and excluded from the unprompted comparison. Review the actual answer to distinguish an endorsement, a passing mention and advice against buying. A few runs cannot measure market share or establish causation.

### 9. Are the item, brand and merchant unambiguous?

[OpenAI’s stable product file schema](https://developers.openai.com/commerce/specs/file-upload/products) defines discovery data for a particular purchasable item. Brand and seller may differ. A set of variants needs stable item identifiers, a grouping identifier and attributes that distinguish each version. The merchant must keep price, availability and market information current.

**In Shortlist** the product identity check reads selected page metadata and warns about ambiguity. The feed editor prepares a US direct-merchant discovery row with a USD regular price, stock status, image and destination. It checks optional GTIN digits and variant fields. The [file checker](merchant-data.md) reads up to 500 rows and 2 MB of JSONL, CSV or TSV. It checks distinct IDs, shared group attributes and duplicate variant selections, flags repeated identifiers or changed offer facts, and separates local validation from integration setup. Checks against the page use only rows with the same URL or item ID. Other catalog URLs are never fetched. Verify ownership, identifiers, the precise version, public images and inventory before using an export. The editor cannot inspect a private catalog, enroll a merchant, certify the full provider schema, submit anything, or certify eligibility for checkout or ads.

## Reading a result

The [ten checks](../b2a/visibility/checks.py) and their thresholds are Shortlist’s own heuristics. Each pass contributes one point, a partial result contributes half, and a gap contributes zero. Unassessed checks are excluded. The displayed percentage is rounded to a whole number only when at least four checks were assessed. Method 3 keeps the existing holds for scored crawler blocks, indexing or snippet gaps, direct buyer conflicts and criticism in the primary outside source. It adds holds for unverified public crawl rules, ambiguous stock and an unavailable offer for a buyer. A missing browser comparison or outside source remains unassessed, so always inspect the denominator. The underlying observations remain visible. Comparisons across methods omit a score delta. The fictional backpack example earns 6.5 points over ten checks, or 65.

Read access restrictions first. Check the denominator and individual evidence changes before comparing percentages. A draft has fewer available checks than a public URL. Resolving a task, saving a feed row or collecting another answer leaves the original page observations intact. Recheck the public URL after publishing. Repeated answers are paired by exact question, intent, segment, tracked names, provider, model and collection method for the same page. Each pair shows the latest observation from each audit. Timing, location and personalization may still differ.

The [source registry](../b2a/visibility/sources.py) powers the in-app reading list and report citations. Live answer integrations use [OpenAI web search](https://developers.openai.com/api/docs/guides/tools-web-search/) and the [Perplexity Agent API](https://docs.perplexity.ai/docs/agent-api/migrate-from-sonar/overview). Results can differ from the consumer interfaces. The optional [structured review](https://developers.openai.com/api/docs/guides/structured-outputs/) uses saved excerpts and does not run an answer test.

## Counting an answer

Choose a category, save up to twelve questions and track the same names across rounds. Ask a broad question and one carrying concrete constraints. Keep the market, language, model and timing as comparable as practical. With a provider key, select one to three repetitions and review the request count before running. Without a key, paste replies or fill the JSONL template. Each line takes a question, tracked names, assistant label, answer text and source URLs. Imports are atomic. Identical rows count as separate observations.

- Discovery excludes questions that name a tracked brand, the audited domain, or use **Other**. Branded outside research stays available for inspection.
- Mention counts use the response prose. Multiple appearances of one name in a reply count once. If three replies mention your brand twice and another brand once, the corresponding share is two of three tracked mentions. The denominator can differ from the number of replies. There is no percentage when no tracked brand appears.
- Site-link counts require a known audited domain. Missing links on pasted replies and unresolved references can leave the result unknown. A provider’s retrieval list alone does not establish a citation. The site list counts a domain at most once per reply.
- Recommendations use manually reviewed replies. A negative mention still counts as a mention. The metric describes this particular sample. It cannot estimate market share or the effect of an edit on a model’s behavior.
