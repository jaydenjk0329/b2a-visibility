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
      <section className="sl-card sl-stack scoring-guide">
        <h2>Reading a readiness score</h2>
        <p>
          The score summarizes on-page observations and the outside source you provide. Every assessed check
          has equal weight. We divide the points earned by the number assessed and express the result as a
          percentage, rounded to the nearest whole number. Fewer than four observations leave the page
          unscored.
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
            Shortlist fetches one public URL and robots.txt. A short browser pass allows limited same-origin
            resources. Consent prompts, personalization, location, delayed JavaScript and third-party scripts
            can change what visitors see. A browser snapshot cannot confirm indexing or simulate a provider’s
            entire crawl.
          </p>
          <p>
            Copy checks use English phrases, numbers, links and selected metadata. They can miss synonyms,
            negation, discounts and qualifiers. Verify excerpts, availability and final price yourself. Draft
            checks can’t inspect a live page or a merchant feed.
          </p>
        </details>
        <details>
          <summary>What gets stored or shared?</summary>
          <p>
            This single-user workspace saves reports, draft copy, URLs and answers on the server. Only audit
            public pages. Keep private URLs, secrets and customer data out of the inputs. You can remove an
            audit and its answers from History.
          </p>
          <p>
            A page audit contacts the sites you enter. A live answer test sends your question to OpenAI.
            Shopper tests can send copy, instructions, screenshots and site content to model providers and
            store their own logs. Configure provider keys on the server. Usage may incur charges.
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
