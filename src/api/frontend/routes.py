"""The one-page frontend, returned as HTML by the API itself."""

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter(tags=["frontend"])

PAGE = """\
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Risk classifier</title>
  <style>
    body {
      margin: 0;
      font: 16px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif;
      color: #1b1b1f;
      background: #fafafa;
    }
    main { max-width: 720px; margin: 64px auto; padding: 0 20px; }
    h1 { font-size: 1.5rem; margin: 0 0 16px; }
    h2 { font-size: 1.1rem; margin: 28px 0 12px; }
    label { display: block; font-weight: 600; margin-bottom: 6px; }
    textarea {
      box-sizing: border-box;
      width: 100%;
      min-height: 140px;
      padding: 12px;
      font: inherit;
      border: 1px solid #d9d9de;
      border-radius: 8px;
      resize: vertical;
    }
    button {
      margin-top: 12px;
      padding: 10px 18px;
      font: inherit;
      font-weight: 600;
      color: #fff;
      background: #1b1b1f;
      border: 0;
      border-radius: 8px;
      cursor: pointer;
    }
    button:disabled { opacity: 0.5; cursor: wait; }
    .status { margin: 20px 0 4px; font-size: 1.25rem; font-weight: 700; }
    .status.high, .status.error { color: #b42318; }
    .status.low { color: #067647; }
    .status.neutral { color: #3f4047; }
    .reason { margin: 0; color: #5f6068; }
    .review {
      margin-top: 16px;
      padding: 12px 16px;
      background: #fffaeb;
      border: 1px solid #fedf89;
      border-radius: 8px;
      color: #4e3a06;
    }
    .review h3 { margin: 0 0 4px; font-size: 1rem; }
    .review h3 + ul { margin-top: 0; }
    .review ul { margin: 0 0 8px; padding-left: 20px; }
    .review ul:last-child { margin-bottom: 0; }
    .card {
      margin-bottom: 12px;
      padding: 14px 16px;
      background: #fff;
      border: 1px solid #e4e4e8;
      border-radius: 8px;
    }
    .card-head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
    .badge {
      padding: 1px 8px;
      font-size: 0.75rem;
      font-weight: 600;
      border-radius: 999px;
      border: 1px solid transparent;
      cursor: help;
    }
    .badge.binding { color: #fff; background: #1b1b1f; }
    .badge.recital { color: #6b6c75; background: transparent; border-color: #c4c4cc; }
    .quote {
      margin: 10px 0 0;
      padding: 10px 12px;
      background: #f3f3f5;
      border-left: 3px solid #d0d0d6;
      border-radius: 4px;
      font-size: 0.9rem;
      line-height: 1.5;
      white-space: pre-wrap;
      overflow-wrap: anywhere;
    }
    .quote.clamped { max-height: 9em; overflow: hidden; }
    .toggle {
      margin: 4px 0 0;
      padding: 0;
      font-size: 0.875rem;
      font-weight: 600;
      color: #1b1b1f;
      background: none;
      text-decoration: underline;
    }
    .why { margin: 10px 0 0; color: #3f4047; }
  </style>
</head>
<body>
  <main>
    <h1>Risk classifier</h1>
    <form id="form">
      <label for="text">AI use case</label>
      <textarea
        id="text"
        maxlength="10000"
        required
        placeholder="e.g. A model that ranks job applicants' CVs for recruiters."
      ></textarea>
      <button id="send" type="submit">Send</button>
    </form>
    <div id="result" aria-live="polite"></div>
  </main>
  <script>
    const form = document.getElementById("form");
    const text = document.getElementById("text");
    const send = document.getElementById("send");
    const result = document.getElementById("result");

    const OUTCOMES = {
      high_risk: ["high", "High Risk"],
      not_high_risk: ["low", "Not High Risk"],
      prohibited: ["high", "Prohibited (Article 5)"],
      out_of_scope: ["neutral", "Outside the AI Act (Article 2)"],
    };

    const QUOTE_TYPES = {
      binding_rule: "Rule",
      binding_definition: "Definition",
      binding_exclusion: "Exclusion",
      binding_override: "Override",
      binding_prohibition: "Prohibition",
      recital: "Recital",
      recital_exclusion: "Recital exclusion",
    };

    // Every piece of response data goes in via `textContent`, never `innerHTML`.
    function el(tag, className, content) {
      const node = document.createElement(tag);
      if (className) node.className = className;
      if (content !== undefined) node.textContent = content;
      return node;
    }

    function list(items) {
      const ul = el("ul");
      for (const item of items) ul.append(el("li", "", item));
      return ul;
    }

    function showStatus(kind, title, detail) {
      result.replaceChildren(el("p", `status ${kind}`, title));
      if (detail) result.append(el("p", "reason", detail));
    }

    function renderReview(data) {
      const missing = data.missing_information || [];
      if (!data.needs_review && missing.length === 0) return;
      const box = el("div", "review");
      if (data.needs_review) {
        box.append(el("h3", "", "Needs human review"));
        box.append(list(data.review_reasons || []));
      }
      if (missing.length > 0) {
        box.append(el("h3", "", "Missing information"));
        box.append(list(missing));
      }
      result.append(box);
    }

    function renderCitation(citation) {
      const card = el("article", "card");

      const head = el("div", "card-head");
      const label = QUOTE_TYPES[citation.quote_type] || citation.quote_type;
      const strength = citation.binding ? "binding" : "recital";
      const badge = el("span", `badge ${strength}`, label);
      badge.title = citation.quote_type_meaning;
      head.append(badge, el("strong", "", citation.provision));
      card.append(head);

      const quote = el("blockquote", "quote clamped", citation.content);
      card.append(quote);
      result.append(card);

      // Only offer the toggle when the clamp actually hides text.
      if (quote.scrollHeight > quote.clientHeight + 1) {
        const toggle = el("button", "toggle", "Show full text");
        toggle.type = "button";
        toggle.setAttribute("aria-expanded", "false");
        toggle.addEventListener("click", () => {
          const open = quote.classList.toggle("clamped") === false;
          toggle.textContent = open ? "Show less" : "Show full text";
          toggle.setAttribute("aria-expanded", String(open));
        });
        card.append(toggle);
      } else {
        quote.classList.remove("clamped");
      }

      if (citation.why) card.append(el("p", "why", citation.why));
    }

    function render(data) {
      const [kind, title] = OUTCOMES[data.outcome] || ["neutral", data.outcome];
      showStatus(kind, title, data.reason);
      renderReview(data);
      const citations = data.citations || [];
      if (citations.length > 0) {
        result.append(el("h2", "", "Citations"));
        for (const citation of citations) renderCitation(citation);
      }
    }

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      send.disabled = true;
      showStatus("", "Classifying…", "");
      try {
        const response = await fetch("classifications", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: text.value }),
        });
        if (!response.ok) {
          showStatus("error", `Failed (${response.status})`, "");
          return;
        }
        render(await response.json());
      } catch {
        showStatus("error", "Failed", "The API could not be reached.");
      } finally {
        send.disabled = false;
      }
    });
  </script>
</body>
</html>
"""


@router.get("/", include_in_schema=False)
async def index() -> HTMLResponse:
    return HTMLResponse(PAGE)
