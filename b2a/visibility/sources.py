"""Source notes are sent with the report so an export stays interpretable."""

SOURCES = {
    "bots": {
        "title": "Overview of OpenAI crawlers",
        "publisher": "OpenAI",
        "url": "https://developers.openai.com/api/docs/bots",
        "note": "OAI-SearchBot governs ChatGPT search crawling. GPTBot concerns model training. A user-triggered visit has a separate identity. Only search permissions affect the access check.",
    },
    "search": {
        "title": "AI features and your website",
        "publisher": "Google Search Central",
        "url": "https://developers.google.com/search/docs/appearance/ai-features",
        "note": "Google may issue related searches to answer a question. It needs an indexed page eligible for snippets. Only the site owner can confirm indexing and AI feature settings in Search Console. The questions here are examples. There is no special AI markup requirement.",
    },
    "js": {
        "title": "JavaScript SEO basics",
        "publisher": "Google Search Central",
        "url": "https://developers.google.com/search/docs/crawling-indexing/javascript/javascript-seo-basics",
        "note": "A crawler can discover different links and facts before and after rendering. A noindex instruction in the first response can prevent rendering. A browser comparison can reveal a dependency on JavaScript, but cannot reproduce Google’s index.",
    },
    "shopping": {
        "title": "Shopping with ChatGPT Search",
        "publisher": "OpenAI",
        "url": "https://help.openai.com/en/articles/11128490-shopping-with-chatgpt-search",
        "note": "A shopper’s constraints change which product details matter. Seller choice, stock, reviews, price, shipping and returns can all be relevant. A displayed price can differ from the final total.",
    },
    "helpful": {
        "title": "Creating helpful, reliable content",
        "publisher": "Google Search Central",
        "url": "https://developers.google.com/search/docs/fundamentals/creating-helpful-content",
        "note": "Show what you learned firsthand, explain how you tested it and help a reader decide. We look for comparisons and evidence a person can inspect. We never assign an expertise or trust rating.",
    },
    "geo": {
        "title": "GEO: Generative Engine Optimization",
        "publisher": "Aggarwal et al. · KDD 2024",
        "url": "https://arxiv.org/html/2311.09735v3",
        "note": "The experiments measured how much space a supplied source received in an answer. Results varied by topic. Quotes, citations and measured facts can help readers verify a claim. This study cannot predict whether search will retrieve your page.",
    },
    "earned": {
        "title": "How to Dominate AI Search",
        "publisher": "Chen et al. · Preprint, 2025",
        "url": "https://arxiv.org/html/2509.08919v1",
        "note": "Review and editorial sources appeared often in the authors’ comparison prompts. The mix varied by intent, market, language and engine. An external link alone cannot establish that a source is independent or supports your claim.",
    },
    "bias": {
        "title": "The Popular Get More Popular",
        "publisher": "Monaco, Lenti & Pierri · Preprint, 2026",
        "url": "https://arxiv.org/abs/2611.07614",
        "note": "The Italian-market audit separated brand mentions from official-site citations. Buyer context sometimes changed the mix. In a controlled ranking task, rewriting the same facts had little effect. Compare a broad prompt with a specific use case and inspect the answers.",
    },
    "feed": {
        "title": "Product feed schema",
        "publisher": "OpenAI · Stable file upload",
        "url": "https://developers.openai.com/commerce/specs/file-upload/products",
        "note": "A discovery feed distinguishes the item, brand and seller. It needs current stock, price with currency, an image and market data per purchasable variant. The fields here help prepare a file. Checkout and ads have separate requirements.",
    },
}
