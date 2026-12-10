# modulos_task

An agent that decides whether an **AI use case** is **high-risk under the EU AI Act**,
and backs its answer with verbatim quotes from the Act.

Describe what an AI system does, for whom and where. The app answers one of
**high-risk**, **not high-risk**, **prohibited** or **outside the Act**. Each cited
quote is labelled with how much weight it carries (binding rule, exclusion, recital).
Cases a person should confirm are flagged.

## How it works

1. **Data.** `data/` holds the provisions that decide high-risk: Articles 2, 3, 5
   and 6, Annexes I and III, and the relevant recitals. Each is checked word for
   word against the Official Journal text.
2. **Agent.** An LLM looks up provisions through tools, with a capped number of
   calls, and reports which ones apply. It cites ids only and never writes legal
   text.
3. **Decision.** Plain code applies the Act's order (scope, then prohibitions,
   then Annex I, then Annex III with its exceptions) and attaches the verbatim
   quotes.

FastAPI, LangChain (OpenAI), SQLite. `POST /classifications`, plus a one-page
frontend at `/`.

## Run it

```bash
cp .env.example .env        # then set LLM_API_KEY
poetry install
poetry run alembic upgrade head
poetry run uvicorn api.main:app --app-dir src --reload
```

Open http://localhost:8000. To run the checks: `poetry run ruff check` and
`poetry run pyright`.

## Where things are

| Folder | What it holds |
|---|---|
| `src/` | The app: API, agent, decision code, frontend |
| `data/` | The EU AI Act quotes the agent cites (JSON) |
| `tools/eu_ai_act/` | Rebuilds `data/` from the saved Act |
| `eval/` | 62 test cases and the script that scores the agent |
| `documentation/` | Eval results |
| `docs/` | Developer handover and the agent's system prompt |
