import DOMPurify from "dompurify";
import { marked } from "marked";
import { pretty } from "./pretty";

// Reports may quote text from arbitrary websites. Allow only the prose and table elements we render.
export function safeReport(value: string) {
  return DOMPurify.sanitize(marked.parse(pretty(value), { async: false }), {
    ALLOWED_TAGS: [
      "h1",
      "h2",
      "h3",
      "h4",
      "blockquote",
      "p",
      "br",
      "hr",
      "em",
      "strong",
      "s",
      "ul",
      "ol",
      "li",
      "table",
      "thead",
      "tbody",
      "tr",
      "td",
      "th",
      "pre",
      "code",
      "a",
    ],
    ALLOWED_ATTR: ["href", "title"],
    ALLOWED_URI_REGEXP: /^https?:\/\//i,
  });
}
