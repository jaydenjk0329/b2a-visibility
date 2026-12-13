import { ArrowUpRight, BookOpen, CheckCheck, FileSearch, MessagesSquare } from "lucide-react";
import { type Settings, reportLink } from "./model";
import { StatusPill } from "./UI";

export function Method({ settings }: { settings: Settings }) {
  return (
    <div className="sl-width sl-page sl-stack method-page">
      <header>
        <div className="kicker">
          <BookOpen size={18} />
          Methodology
        </div>
        <h1>How Shortlist works</h1>
        <p className="sl-sub">Three ways to investigate AI visibility. Each answers a different question.</p>
      </header>
      <div className="sl-grid3">
        <div className="sl-card sl-stack">
          <FileSearch size={23} />
          <h2 className="compact-title">What’s on the page?</h2>
          <p>
            Ten checks look for crawl restrictions, visible facts, buyer requirements and supporting evidence.
            These run locally with no model key.
          </p>
        </div>
        <div className="sl-card sl-stack">
          <MessagesSquare size={23} />
          <h2 className="compact-title">What did an assistant say?</h2>
          <p>
            Paste real answers or request a web search. Track brand mentions and official links separately. A
            mention can be negative.
          </p>
        </div>
        <div className="sl-card sl-stack">
          <CheckCheck size={23} />
          <h2 className="compact-title">Can a buyer act on it?</h2>
          <p>
            With a model key, send simulated shoppers to the page. Review their steps, questions and
            decisions. They cannot measure actual conversion.
          </p>
        </div>
      </div>
      <section className="sl-card sl-stack">
        <h2>Start a GEO test</h2>
        <p>
          Generative engine optimization (GEO) starts with a real buyer question. Choose the brand, category
          and competing names you want to measure. Ask the same question in fresh chats, record the search
          setting and include all the cited links.
        </p>
        <p>
          Open a missed question and check which sites appeared. Inspect a source before calling it
          independent. Select passages to support one change, check the draft and record what you actually
          published in a new round.
        </p>
        <p>
          The headline rates count each reply. A matched retest gives each exact question equal weight and
          uses only questions with observations on both sides. Keep the model, method, segment, context and
          tracked names fixed. More mentions can still mean more criticism.
        </p>
        <div className="sl-actions">
          <a href="#geo" className="sl-btn primary">
            Track a brand
          </a>
          <a className="sl-link" href={reportLink("geo-example", "geo")}>
            Explore a fictional GEO report
          </a>
        </div>
      </section>
      <section className="sl-card sl-stack scoring-guide">
        <h2>Reading a readiness score</h2>
        <p>
          The score summarizes on-page observations and the outside source you provide. Every assessed check
          has equal weight. We divide the points earned by the number assessed and express the result as a
          percentage, rounded to the nearest whole number. Fewer than four observations leave the page
          unscored. Restrictions, unreadable crawl rules, price or stock conflicts, ambiguous offers with a
          budget, buyer conflicts and potential criticism in a supplied source can also pause a score. Check
          the evidence behind each flag.
        </p>
        <div className="scoring-pills">
          {(["pass", "partial", "gap", "unknown"] as const).map((status, i) => (
            <div key={status}>
              <StatusPill status={status} />
              <strong>{["1 point", "½ point", "0 points", "Excluded"][i]}</strong>
            </div>
          ))}
        </div>
        <p>
          The <a href={reportLink("example")}>example page</a> earns four passes and five partials across ten
          checks, for 65/100. Completing a task or recording an answer never changes the score. Run the audit
          again after editing the page.
        </p>
        <p>
          Use the evidence to make decisions. The score cannot predict inclusion, rank, a recommendation or a
          sale. A single access block can matter more than several passing checks.
        </p>
        <details>
          <summary>What can the reader miss?</summary>
          <p>
            Shortlist checks robots.txt before reading a page, outside article or redirected destination. A
            short browser pass allows a limited set of same-origin resources and reports restrictions on
            observed requests. Consent prompts, personalization, location, delayed JavaScript and third-party
            scripts can change what visitors see. A browser snapshot cannot confirm indexing or simulate a
            provider’s entire crawl.
          </p>
          <p>
            Copy checks use English phrases, numbers, links and selected metadata. They can miss synonyms,
            negation, discounts and qualifiers. Verify excerpts, availability and final price yourself. Draft
            checks can’t inspect a live page or a merchant feed.
          </p>
        </details>
        <details>
          <summary>How can I check crawler rules?</summary>
          <p>
            Open the <a href="#robots">robots.txt checker</a> to test an exact URL or preview unpublished
            rules for a path. OAI-SearchBot and Googlebot affect the page check. PerplexityBot and GPTBot are
            shown separately. A training restriction alone does not lower readiness.
          </p>
        </details>
        <details>
          <summary>What do the answer counts mean?</summary>
          <p>
            Save buyer questions and change one condition at a time. Discovery excludes questions that name a
            tracked brand or the site, and those classified as Other. Each model and list of tracked names
            gets its own results. A brand counts once per answer, even if it appears several times.
          </p>
          <p>
            Share divides that brand’s count by all tracked brand mentions in the group. Site links exclude
            unknowns. Recommendations use your own reviews. An unreviewed mention could be negative. Check the
            exact answer and cited passage. An inline site link can also show how much text appears in the
            linked sentences. Sentence detection is approximate. Unanchored reference lists can’t establish a
            position. Matched model replies can show shared URLs and domains. Neither calculation changes page
            readiness.
          </p>
        </details>
        <details>
          <summary>How does the daily monitor compare results?</summary>
          <p>
            Use <a href={reportLink("monitor-example", "monitor")}>the fictional daily monitor</a> to compare
            up to 30 matched rounds. Each buyer question has equal weight. Manual tests, scheduled tests,
            different question sets and different models have their own charts. A missing source list or an
            ungraded answer can leave a gap in a rate.
          </p>
          <p>
            Review both replies behind an alert. A change in answers alone can’t show what caused it. AI
            referral revenue comes from your order export, using the recorded session source and landing page.
            It’s independent of mentions, citations and model filters.
          </p>
        </details>
        <details>
          <summary>What gets stored or shared?</summary>
          <p>
            This single-user workspace saves reports, draft copy, URLs, answers, labels, edits and manually
            recorded Google results on the server. Only audit public pages. Keep private URLs, secrets and
            customer data out of the inputs. You can remove an audit and its answers from History.
          </p>
          <p>
            A page audit contacts the sites you enter. An optional Research scan reads linked pages and
            selected competitors or reviews. A live answer test sends the chosen question to the selected API.
            OpenAI, Perplexity and Claude use web search. Gemini runs without search. A daily schedule can
            keep sending questions while this tab is closed, up to your approved limit. Pause it under
            Monitor. Order imports are processed locally on this server. Only daily source totals, period
            details and order fingerprints are saved. An AI review sends your buyer context and selected
            excerpts, including draft text, to OpenAI. Standalone rules and catalog previews are excluded from
            saved history. Shopper tests can send copy, instructions, screenshots and site content to model
            providers and store their own logs. Configure provider keys on the server. Usage may incur
            charges.
          </p>
        </details>
      </section>
      <section className="sl-stack reading">
        <div>
          <h2>Research and documentation</h2>
          <p className="sl-sub">
            The nine sources behind the checks. The scoring and language rules are Shortlist’s own.
          </p>
        </div>
        <ol className="sl-card">
          {Object.entries(settings.sources).map(([key, source], index) => (
            <li key={key}>
              <span className="sl-mono">{String(index + 1).padStart(2, "0")}</span>
              <div>
                <span className="sl-small">{source.publisher}</span>
                <h3>
                  <a target="_blank" rel="noopener noreferrer" href={source.url}>
                    {source.title}
                    <ArrowUpRight size={17} />
                  </a>
                </h3>
                <p>{source.note}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}
