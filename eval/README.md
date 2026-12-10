# Eval: does the classifier get high-risk right, for the right reasons?

There are 62 AI use cases, each with the expected outcome and the provisions the answer
must cite. `run_eval.py` sends them to the running API and scores the answers.

| File | Cases | Where they come from |
|---|---|---|
| `cases/act_examples.json` | 26 | Examples the Act itself gives, mostly in the recitals (biometric verification, fatigue detection, the four Article 6(3) conditions, fraud, cybersecurity, military and research exclusions, the medical device route). Each carries the exact sentence of the Act it rests on |
| `cases/commission_draft.json` | 30 | The worked examples in the Commission's draft guidelines on high-risk classification (19 May 2026), as listed on Modulos' docs page *Commission Draft Worked Examples* (docs.modulos.ai, EU AI Act → Commission guidance). Rewritten as use cases; each names its draft section |
| `cases/exclusion_traps.json` | 6 | Written for this eval. Four look high-risk or prohibited until an exclusion is checked. Two are "false exits": an exclusion seems to apply but does not |

The traps test the order and scope of the rules:

- **`trap-bank-card-fraud-profiling`.** The system profiles people, but the fraud
  carve-out takes it out of Annex III before the profiling override can apply.
- **`trap-campaign-canvassing-logistics`.** It is an election tool, but voters never
  see its output (Annex III 8(b)).
- **`trap-border-document-authentication`.** This is border control, but verifying
  travel documents is carved out (Annex III 7(d)).
- **`trap-lab-emotion-research`.** It looks like banned emotion recognition in
  education, but Article 2(6) research comes first.
- **`false-exit-open-source-cv-ranker`.** Open source is no exit for a high-risk
  system (Article 2(12)).
- **`false-exit-preparatory-personality-shortlist`.** The vendor calls the tool
  "preparatory", but it profiles applicants, so it stays high-risk.

## Case format

```json
{
  "id": "act-54-phone-face-unlock",
  "use_case": "What the AI system does, for whom, in what setting.",
  "expected": {
    "outcome": "not_high_risk",
    "acceptable_if_flagged": ["high_risk"],
    "needs_review": null,
    "must_cite": ["X-ANX3-1A"],
    "must_cite_any": ["ART3-39", "X-RCT-18"],
    "must_not_outcome": ["out_of_scope"]
  },
  "source": {"kind": "recital", "recital": 54, "quote": "exact words of the Act"},
  "beyond_act": false,
  "notes": "Why this is the answer, and what makes it hard."
}
```

- `outcome` is the legally correct answer: `high_risk`, `not_high_risk`, `prohibited`
  or `out_of_scope`.
- `acceptable_if_flagged` lists other outcomes that still pass, but only when the
  answer sets `needs_review`. Use it where the Act is genuinely open, or where the
  only exclusion is in a recital. The app keeps those high-risk and flags them, by
  design.
- `needs_review` is `true` or `false` when the flag itself is being tested, and `null`
  when either is fine. Out-of-scope, prohibited and Article 6(3) findings always need
  review.
- `must_cite`: every one of these ids must be among the answer's citations.
  `must_cite_any`: at least one must be. Ids are those in `data/`.
- `must_not_outcome`: outcomes that fail even when flagged.
- `source.kind` is one of:
  - `recital`: the quote must appear word for word in that recital
  - `provision`: the quote must be in that record's `content` in `data/`
  - `commission_draft`: no quote, but give the draft's `section`
  - `crafted`: written for this eval
- `beyond_act` is `true` when the expected answer comes from the Commission draft's
  reading rather than the Act's own words, for example "age and gender are not
  sensitive attributes". The agent only has the Act, so these are scored separately.

## Running it

From the repo root (PowerShell shown). Check the cases. This needs no API and no LLM, and should print `OK: 62 cases`:

```powershell
python eval/run_eval.py check
```

Run against the API. Each case is one full agent run, and the route saves a row in
the app's database, so point the app at a separate database first. In one terminal:

```powershell
$env:DATABASE_PATH = "data/eval.db"; poetry run alembic upgrade head; poetry run uvicorn api.main:app --app-dir src
```

Then, in another terminal:

```powershell
python eval/run_eval.py run
```

`--only cd-5` runs a subset. Every answer is written to `eval/results/<time>.json`,
which git ignores.

### How a case is scored

A case **passes** when all three of these hold:

- the outcome is right, or it is one of `acceptable_if_flagged` and the answer is
  flagged
- the review flag matches `needs_review`
- every required citation is present

The summary also reports:

- the pass rate for each file, and for the cases within the Act
- exact-outcome accuracy
- citation coverage
- **missed high-risk**: cases whose answer should be high-risk or prohibited but came
  back lower without a review flag. This is the costly error. Release only when it is
  0.
- the review-flag rate and the error count

## Caveats

- **The Act has been amended since the data was built.** `data/` comes from the 2024
  Official Journal text. Regulation (EU) 2026/1744 (the Digital Omnibus on AI) has
  since amended it; the consolidated version is dated 27 July 2026. Modulos' page
  cites Annex I with machinery under Regulation (EU) 2023/1230 as Section B point 21,
  but `data/` still lists Directive 2006/42/EC as point 1. Rebuild `data/` from the
  consolidated text before relying on the Annex I cases. No case here depends on the
  machinery entry.
- **The Commission guidelines are a draft.** Treat the `beyond_act` cases as a guide
  to where the agent and the Commission differ, not as failures to fix at any cost.
- **Results vary with the model.** Each run samples the model, so run the set two or
  three times before comparing prompts or models.
