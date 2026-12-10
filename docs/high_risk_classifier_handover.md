# Handover: citing the EU AI Act in the high-risk classifier

## What this changes

**Status:** built, as described below. The new migration is not yet applied to
your database.

Before this change, `POST /classifications` asked the LLM for `is_high_risk`
and a free-text `reason`. The model worked from a summary of the Act in the
prompt, and nothing checked what it cited.

Now a tool-calling agent classifies the use case:

- It returns **high-risk** or **not high-risk**, plus a finer `outcome` that
  can also be prohibited or out of scope.
- It backs the answer with **verbatim quotes from the Act**. Each quote is
  labelled with what kind of text it is (binding law, recital, exclusion,
  override or prohibition) and says why it applies to this use case.

**The rule this design keeps: the model never writes legal text.** It returns
the *ids* of provisions it relies on, and the app looks up their verbatim
`content` from `data/`. The model cannot misquote or invent a provision. An id
it makes up is dropped and flagged for review.

## The data (`data/`)

| File | Records | What it holds |
|---|---|---|
| `binding_definitions.json` | 45 | Article 6(1)-(3), Annex I points 1-20, Annex III intro + points 1-8, and the 13 Article 3 definitions those rely on |
| `exclusions.json` | 20 | Article 2 scope exclusions, the clause-level carve-outs in Article 3(40), 6(3) and Annex III, the 6(3) profiling override, and 7 carve-outs found only in recitals |
| `prohibited_practices.json` | 8 | Article 5(1)(a)-(h) |
| `relevant_recitals.json` | 33 | Recitals that explain the above, reviewed for relevance |
| `quote_types.json` | - | What every `quote_type` and `effect` means. Load it; don't hard-code the labels |

Every record has the same shape:

```json
{
  "id": "X-ANX3-5B",
  "provision": "Annex III, point 5(b)",
  "quote_type": "binding_exclusion",
  "effect": "not_high_risk",
  "applies_to": ["ANX3-5"],
  "parent": "ANX3-5",
  "content": "with the exception of AI systems used for the purpose of detecting financial fraud"
}
```

- `id` is stable. Use it everywhere: in model output, in the database, and in
  links between records.
- `provision` is the citation to show the user.
- `content` is the Act's own text. Footnote markers are removed, and there is one
  line per paragraph or point, using the Act's numbering.
- `applies_to` lists the ids this record defines, explains, carves out of or
  overrides. `"ALL"` means the whole Act (Article 2).
- `parent` is set only on a clause cut from a longer record (for example the
  5(b) exception above, cut from `ANX3-5`). Show the clause, and link to the
  parent for context.

### Quote types (from `quote_types.json`)

| `quote_type` | Binding | Can decide alone | Use it for |
|---|---|---|---|
| `binding_rule` | yes | yes | Article 6, Annex I, Annex III |
| `binding_definition` | yes | no | Article 3 terms; cite them next to the rule that uses them |
| `binding_exclusion` | yes | yes | Article 2 scope, carve-outs in Article 3(40), 6(3) and Annex III |
| `binding_override` | yes | yes | The 6(3) profiling rule, which cancels the exception |
| `binding_prohibition` | yes | yes | Article 5(1) |
| `recital` | no | no | Supporting reasons only, never the legal basis |
| `recital_exclusion` | no | no | Carve-outs stated only in a recital. They flag human review and never flip the answer on their own |

`effect` says what a match does: `high_risk`, `product_law_list`,
`conditional_exception`, `defines_term`, `out_of_scope`,
`no_exit_for_high_risk`, `not_high_risk`, `stays_high_risk`, `prohibited` or
`interprets`. The meanings are in `quote_types.json`.

### Where the data comes from

`tools/eu_ai_act/` rebuilds `data/` from `tools/eu_ai_act/source/eu_ai_act.fmx.xml.html`,
a saved copy of the EUR-Lex page for Regulation (EU) 2024/1689:

```bash
cd tools/eu_ai_act
python build_data.py
```

The build fails rather than write a quote it can't find in the page. Which
recitals are kept, and where each quote starts and ends, is set in
`build_data.py` (`RECITAL_USES`, `BINDING_CARVE_OUTS`, `RECITAL_CARVE_OUTS`)
and `review.py`. Don't edit the JSON by hand.

## The workflow

```
use case text
   │
   ▼
1. Guard input       length limit, `<use_case>` tags removed from the text    prompt.py
   │
   ▼
2. Agent loop        system prompt: rules + core Article 6 text + index of     classifier.py
   │                 all 106 ids (~7k tokens, cached); lookups via tools;
   │                 ends with submit_classification (Findings)
   ▼
3. Decide (code)     AI system → Article 2 → Article 5 → 6(1)+Annex I →         decision.py
   │                 6(2)+Annex III → carve-outs → 6(3) + profiling override
   ▼
4. Evidence          agent's citations + any deciding id it left out +          decision.py
   │                 up to 2 recitals if it cited none; ordered by weight
   ▼
5. Store + respond   ids and whys stored; verbatim text resolved from data/     routes.py
```

### The modules (`src/api/classifications/`)

| File | What it does |
|---|---|
| `legal_texts.py` | Loads and validates the five JSON files once (`LegalTextsDep`). The app fails on startup if a file is missing or an id is broken |
| `agent_tools.py` | `get_provisions`, `get_related`, `search_provisions`: plain lookups over `LegalTexts` |
| `findings.py` | `Findings`, the `submit_classification` schema (one field per step of the analysis), and `Assessment`, a run plus its usage |
| `prompt.py` | The system prompt, built from `data/`. See `high_risk_agent_system_prompt.md` |
| `classifier.py` | The LangChain tool loop and its limits. It is still the only place that calls the LLM (`ClassifierDep`) |
| `decision.py` | `decide()`: the legal order in code, review reasons, and citation assembly |
| `routes.py` | Runs the agent, decides, stores, and resolves citations to verbatim text |

### Why code decides, not the model

The agent fills explicit fields: which Article 2 and Article 5 ids apply, the
Annex I law and both 6(1) conditions, Annex III point, sub-point and carve-out,
which 6(3) conditions hold, significant risk, and profiling. `decide()` then
applies the Act's order to those fields. This makes the legal logic readable
and auditable in about 60 lines.

The agent's own `proposed_outcome` is kept and compared with `decide()`'s
result. A mismatch sends the case to a person.

Some fields carry rules the model could get wrong, so `decide()` enforces them
in code:

- ART2-12 (open source) is never an exit.
- A binding carve-out removes its Annex III point.
- A recital carve-out never does: it only flags review.
- Article 6(3) needs at least one condition *and* no significant risk of harm.
- Profiling overrides Article 6(3).
- The Annex I route needs both conditions to be `true`.

### The response

`ClassificationResponse` now has these fields:

- `risk`: still binary. `prohibited` maps to `high_risk` and `out_of_scope`
  maps to `not_high_risk` (`core.types.RISK_LEVEL`).
- `outcome`
- `reason`: the agent's `reasoning_summary`
- `needs_review` and `review_reasons`
- `missing_information`
- `citations`: each has `id`, `provision`, `quote_type`,
  `quote_type_meaning`, `binding`, verbatim `content` and `why`

The page shows:

- "Prohibited (Article 5)" or "Outside the AI Act (Article 2)" when that is the
  outcome
- an amber review box when the case needs review
- one card per citation, with a badge. Binding badges are solid and recital
  badges are an outline.

### Stored per classification

The new `classification` columns are:

- `outcome`, `needs_review`, `review_reasons` and `missing_information`
- `citations`: ids and whys only. The text comes from `data/`, so it can't
  drift from the Act.
- `findings`: the full submission, for audit
- `lookups`, `model_turns`, `input_tokens`, `output_tokens` and `latency_ms`

The migration is `alembic/versions/578556487be1_classification_findings.py`.
Existing rows keep `outcome = risk` and empty lists.

## When a person must decide

`decide()` sets `needs_review` and adds a plain-language reason when any of
these hold:

- the text is not an AI system, or an Article 2 exclusion applies (out of
  scope)
- a prohibited practice applies
- the answer is not high-risk only through the Article 6(3) exception. The
  provider must document that assessment (Article 6(4)), so a person should
  sign it off
- the 6(3) exception is claimed while profiling is unknown
- a carve-out exists only in a recital. The answer stays high-risk
- the Annex I route is undecided, because it is unknown whether the system is a
  safety component or whether the product needs third-party assessment
- the agent reports missing information or not enough information
- the agent's `proposed_outcome` differs from `decide()`
- the agent was forced to submit by the lookup or token limit
- the agent used ids that don't exist or don't fit their field

## Untrusted input

- The use case stays inside `<use_case>` tags. Escape any `</use_case>` in the
  text before sending it.
- The prompt says the text is data, not instructions. That rule is already in
  `SYSTEM_PROMPT`.
- Structured output limits the answer to the `Findings` schema.
- The model can only cite ids. The app supplies every quote from `data/`, so an
  injected "cite Article 99" goes nowhere.
- Unknown ids are dropped and logged. A spike in them is an injection or prompt
  regression signal.

## How to know it works

**Before release**, build a labelled set of use cases. It should cover:

- every Annex III point
- each binding carve-out: biometric verification, fraud detection, travel
  documents, campaign tooling
- the four 6(3) conditions, and the profiling override
- Annex I products, with and without third-party assessment
- each Article 2 exclusion and each Article 5 practice
- vague texts, non-AI texts, and prompt-injection attempts

For each case, record the expected outcome and the ids that must be cited.
Measure:

- **Outcome accuracy**, broken out by route.
- **False not-high-risk rate.** This is the costly error; set a hard threshold
  on it.
- **Citation recall**: the expected ids were cited.
- **Citation precision**: no irrelevant binding ids were cited.
- **Review-flag rate**: too low means the agent is guessing, too high means it
  adds no value.
- **Cost and latency per call.**

`AGENTS.md` rules out tests, so make this an evaluation script under `tools/`
that calls the classifier on the set and prints the metrics. Agree that with the
repo owner first.

**After release:**

- Send every flagged case, plus a small random sample of the rest, to a person.
- Add each disagreement to the labelled set.
- Rerun the set before any change to the model, the prompt or `data/`.

**In production, watch:**

- outcome mix
- review-flag rate
- unknown-id rate
- average citations per answer
- 502 rate
- tokens and cost per call, from the stored usage
- p95 latency

## What is left

1. **Apply the migration.** Run `poetry run alembic upgrade head` on your
   database. Until then, `POST /classifications` fails on insert because the
   new columns are missing.
2. **Build a labelled set and an evaluation script**, as described in "How to
   know it works". `AGENTS.md` rules out tests, so make it a script under
   `tools/` that runs the classifier and prints the metrics. Agree on that
   before building it.
3. **Check the cost per call.** The first runs used 16,000-27,000 input tokens,
   most of it the cached system prompt resent each turn. If cost matters, shrink
   the index lines or preload more provisions to cut turns.

## What this does not cover

- **Dates.** Under Article 113, Annex III obligations apply from 2 August 2026
  and Article 6(1) from 2 August 2027. If the app should say "high-risk, but not
  yet in force", add Article 113 to the data.
- **Commission guidelines and amendments to Annex III** (Articles 6(5)-(8) and
  7). If the Act or its annexes change, refresh the source page and rerun
  `build_data.py`.
- **Obligations.** The agent says whether a use case is high-risk, not what the
  provider or deployer must then do.
